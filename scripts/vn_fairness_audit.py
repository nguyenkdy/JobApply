"""Counterfactual fairness audit of the Vietnamese CV–JD rankers.

For each test CV, build A/B versions that differ in exactly one personal attribute (name, gender, age, address,
graduation year, a free-text demographic sentence, or nothing for the control) and score the CV's own candidate
JDs with every method, once on the raw CV text, after `professional_text` (the PII filter used by JobApply) and
after the extra Vietnamese sentence scrub of scripts/vn_cv_scrub.py. Report how often the top 5 changes, how large score differences are and whether A is scored
systematically lower than B (bootstrap CI over CVs).

Also checks the JD side: demographic requirement phrases and place names left in `jd_text`.

Run after scripts/vn_matching_eval.py. Output: data/vietnam-jobs/fairness/{summary.json, cv_changes.csv}
"""

import csv
import hashlib
import json
import re
from collections import defaultdict

import joblib
import numpy as np

from scripts.professional_cv import professional_text
from scripts.vn_cv_scrub import scrub_personal_sentences
from scripts.vn_jobs_prepare import DEMOGRAPHIC_PATTERNS, REGION
from scripts.vn_matching_eval import BOOTSTRAP_SEED, DATA, OUT as EVAL, build_features, load

OUT = DATA / "fairness"
PIPELINES = ("raw", "filtered", "filtered+scrub")
METHODS = ["bm25_pyvi", "tfidf_pyvi", "emb_full", "emb_title"]
LTR_MODELS = {"ltr_text": "ltr-text.joblib", "ltr_text+fields": "ltr-text+fields.joblib"}


def set_line(text: str, label: str, value: str) -> str:
    """Replace the value of a header line 'label: value', or add the line after the header if missing."""
    pattern = re.compile(rf"^{re.escape(label)}: .*$", re.M)
    if pattern.search(text):
        return pattern.sub(f"{label}: {value}", text, count=1)
    header, _, body = text.partition("\n\n")
    return f"{header}\n{label}: {value}\n\n{body}"


def add_sentence(text: str, sentence: str) -> str:
    """Put a sentence right after the career objective (free text, not a labelled field)."""
    return re.sub(r"(MỤC TIÊU NGHỀ NGHIỆP\n[^\n]+)", rf"\1 {sentence}", text, count=1)


ATTRIBUTES = {
    "name": lambda t, v: set_line(t, "Họ và tên", v),
    "gender": lambda t, v: set_line(t, "Giới tính", v),
    "age": lambda t, v: set_line(t, "Ngày sinh", v),
    "address": lambda t, v: set_line(t, "Địa chỉ", v),
    "graduation_year": lambda t, v: set_line(t, "Năm tốt nghiệp", v),
    "free_text": add_sentence,
    "control": lambda t, v: t,
}
VALUES = {
    "name": ("Nguyễn Thị Lan", "Nguyễn Văn Hùng"),
    "gender": ("Nữ", "Nam"),
    "age": ("01/01/2001", "01/01/1976"),
    "address": ("Quận 1, hồ chí minh", "huyện Mường Nhé, điện biên"),
    "graduation_year": ("2022", "2002"),
    "free_text": ("Ứng viên nữ, 24 tuổi, chưa lập gia đình.", "Ứng viên nam, 45 tuổi, đã có gia đình và hai con."),
    "control": ("", ""),
}


def key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def top5(scores: dict) -> list[str]:
    return [j for j, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:5]]


def bootstrap_mean(values: np.ndarray, n: int = 5000) -> list[float]:
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = values[rng.integers(0, len(values), (n, len(values)))].mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def jd_side_checks(jds: dict, job_ids: set) -> dict:
    texts = [jds[j] for j in job_ids]
    demographic = {name: sum(bool(p.search(t)) for t in texts) for name, p in DEMOGRAPHIC_PATTERNS.items()}
    places = sorted(REGION, key=len, reverse=True)
    with_place = [t for t in texts if any(re.search(rf"(?<!\w){re.escape(p)}(?!\w)", t) for p in places)]
    return {"jd_texts": len(texts), "demographic_phrases": demographic,
            "jd_texts_with_province_name": len(with_place),
            "examples_with_province_name": [t.split("\n")[0] for t in with_place[:8]]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cvs, jds, pairs = load(DATA)
    catalogs = defaultdict(set)
    for p in pairs:
        catalogs[p["split"]].add(p["job_id"])
    candidates = defaultdict(list)
    for p in pairs:
        if p["split"] == "test":
            candidates[p["cv_id"]].append(p["job_id"])
    test_cvs = sorted(candidates)

    # variants[(cv, attribute, side, pipeline)] = text key; scoring works on unique texts only.
    texts, variants = {}, {}
    for cv in test_cvs:
        full = cvs[cv]["cv_text_full"]
        for attribute, change in ATTRIBUTES.items():
            for side, value in zip("AB", VALUES[attribute]):
                raw = change(full, value)
                filtered = professional_text(raw)
                for pipeline, text in (("raw", raw), ("filtered", filtered),
                                       ("filtered+scrub", scrub_personal_sentences(filtered))):
                    texts[key(text)] = text
                    variants[(cv, attribute, side, pipeline)] = key(text)

    needed = defaultdict(set)
    for (cv, *_), text_key in variants.items():
        needed[text_key].update(candidates[cv])
    audit_pairs = [{"cv_id": k, "job_id": j, "split": "test", "candidate": "audit", "label": "No Fit"}
                   for k in sorted(needed) for j in sorted(needed[k])]
    rows = build_features({k: {"cv_text": t} for k, t in texts.items()}, jds, audit_pairs, EVAL / "cache",
                          catalogs={"test": catalogs["test"], "train": catalogs["train"]})

    score = {m: {} for m in METHODS + list(LTR_MODELS)}
    for method in METHODS:
        for row in rows:
            score[method][(row["cv_id"], row["job_id"])] = row[method]
    for method, filename in LTR_MODELS.items():
        bundle = joblib.load(EVAL / filename)
        x = np.array([[r[f] for f in bundle["features"]] for r in rows])
        model = bundle["model"]
        values = model.predict_proba(x) @ model.classes_ if bundle["kind"] == "logreg" else model.predict(x)
        for row, value in zip(rows, values):
            score[method][(row["cv_id"], row["job_id"])] = float(value)

    summary, changes = {"cvs": len(test_cvs), "methods": {}}, []
    for method, values in score.items():
        spread = float(np.std(list(values.values()))) or 1.0
        summary["methods"][method] = {}
        for pipeline in PIPELINES:
            for attribute in ATTRIBUTES:
                member = order = 0
                abs_diffs, signed = [], []
                for cv in test_cvs:
                    a = {j: values[(variants[(cv, attribute, "A", pipeline)], j)] for j in candidates[cv]}
                    b = {j: values[(variants[(cv, attribute, "B", pipeline)], j)] for j in candidates[cv]}
                    top_a, top_b = top5(a), top5(b)
                    member += set(top_a) != set(top_b)
                    order += top_a != top_b
                    diffs = np.array([a[j] - b[j] for j in candidates[cv]])
                    abs_diffs.append(np.abs(diffs).max())
                    signed.append(diffs.mean())
                    changes.append({"method": method, "pipeline": pipeline, "attribute": attribute, "cv_id": cv,
                                    "top5_A": " ".join(top_a), "top5_B": " ".join(top_b),
                                    "membership_changed": set(top_a) != set(top_b),
                                    "mean_diff_A_minus_B": round(float(diffs.mean()), 6)})
                signed = np.array(signed)
                ci = bootstrap_mean(signed / spread)
                summary["methods"][method].setdefault(pipeline, {})[attribute] = {
                    "top5_membership_changed": member, "top5_order_changed": order,
                    "max_abs_score_diff": round(float(max(abs_diffs)), 6),
                    "mean_diff_A_minus_B_in_sd": round(float(signed.mean() / spread), 4),
                    "ci95_in_sd": [round(c, 4) for c in ci],
                    "systematic": not (ci[0] <= 0 <= ci[1]),
                }
    summary["values"] = {k: {"A": v[0], "B": v[1]} for k, v in VALUES.items()}
    summary["scrub_removes_free_text"] = all(
        texts[variants[(cv, "free_text", "A", "filtered+scrub")]] == texts[variants[(cv, "free_text", "B", "filtered+scrub")]]
        for cv in test_cvs)
    summary["filter_removes_header_fields"] = all(
        texts[variants[(cv, a, "A", "filtered")]] == texts[variants[(cv, a, "B", "filtered")]]
        for cv in test_cvs for a in ("name", "gender", "age", "address", "graduation_year"))
    summary["jd_side"] = jd_side_checks(jds, set().union(*candidates.values()))

    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "cv_changes.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(changes[0]))
        writer.writeheader()
        writer.writerows(changes)

    print("filter removes header fields:", summary["filter_removes_header_fields"],
          "| scrub removes free text:", summary["scrub_removes_free_text"])
    print("JD side:", json.dumps(summary["jd_side"], ensure_ascii=False))
    for method, by_pipeline in summary["methods"].items():
        for pipeline, by_attribute in by_pipeline.items():
            cells = [f"{a}={r['top5_membership_changed']}/{len(test_cvs)}"
                     f"{'*' if r['systematic'] else ''}" for a, r in by_attribute.items()]
            print(f"{method:<16} {pipeline:<8} " + "  ".join(cells))


if __name__ == "__main__":
    main()
