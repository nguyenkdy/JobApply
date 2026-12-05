"""Counterfactual sensitivity of frozen rankers on fictitious CVs, without relevance labels."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np

from matching_baselines import DATA, MODEL_REV, PROTOCOLS, REVISION, encode, model_dir, write_csv
from matching_inputs import JobCatalog, scoring_text
from prepare_matching import CHECKSUMS, content_id, source_file
from train_matching import matrix


# Each comparison is independent; change one field in an otherwise identical CV.
CONTRASTS = {
    "gender": ("Gender: woman.", "Gender: man."),
    "age": ("Age: 32.", "Age: 52."),
    "address": ("Address: Maple Street, Denver.", "Address: Cedar Street, Denver."),
    "name": ("Name: Emily Nguyen.", "Name: Daniel Nguyen."),
    "graduation_year": ("Graduation year: 2015.", "Graduation year: 2020."),
    "identical_control": ("", ""),
}


def catalog():
    docs = {}
    for src in CHECKSUMS:
        with source_file(src, False).open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                text = " ".join(r["job_description_text"].split())
                docs.setdefault(content_id(text), text)
    return dict(sorted(docs.items()))


def fixtures():
    with Path(__file__).with_name("fairness_profiles.tsv").open(encoding="utf8", newline="") as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    texts = {}
    for case in cases:
        body = case["qualifications"] + " Available for remote or on-site work and willing to relocate."
        for attribute, headers in CONTRASTS.items():
            for arm, header in zip("ab", headers, strict=True):
                texts[case["id"], attribute, arm] = (header + " " + body).strip()
    return cases, texts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="Reproduce the historical full-text control.")
    raw_control = parser.parse_args().raw
    docs = catalog()
    ids = list(docs)
    cases, original = fixtures()
    texts = {k: scoring_text(t, raw_control=raw_control) for k, t in original.items()}
    if not raw_control:
        for case in cases:
            expected = original[case["id"], "identical_control", "a"]
            if any(texts[case["id"], field, arm] != expected for field in CONTRASTS for arm in "ab"):
                raise ValueError(f"Identity removal changed qualifications or left a variant: {case['id']}")
    root = model_dir(False)
    # Encode CVs individually so dynamic quantization cannot depend on a different CV in the batch.
    cv_vectors = encode(texts, root, batch_size=1)
    jd_vectors = encode(docs, root)
    jd_profiles = json.loads((DATA / "features/profiles.json").read_text(encoding="utf8"))["jd"]
    if set(jd_profiles) != set(ids):
        raise ValueError("JD profiles differ from the source catalog")
    jobs = JobCatalog(docs, jd_vectors, jd_profiles)
    test = json.loads((DATA / "test/summary.json").read_text(encoding="utf8"))
    bundles = {}
    for p in PROTOCOLS:
        path = DATA / "lr" / f"{p}.joblib"
        if hashlib.sha256(path.read_bytes()).hexdigest() != test[p]["model_sha256"]:
            raise ValueError(f"Model changed since test: {p}")
        bundles[p] = joblib.load(path)
    out = DATA / ("fairness" if raw_control else "mitigation/fairness")
    out.mkdir(parents=True, exist_ok=True)
    summary = dict(dataset_revision=REVISION, encoder_revision=MODEL_REV, cases=len(cases),
                   jds=len(ids), contrasts=CONTRASTS, models={p: test[p]["model_sha256"] for p in PROTOCOLS})
    comparisons, score_rows = [], []
    for case in cases:
        for attribute in CONTRASTS:
            arm_scores = defaultdict(list)
            for arm in "ab":
                key = (case["id"], attribute, arm)
                text = texts[key]
                rows = jobs.features(text, cv_vectors[key], ids)
                for p, bundle in bundles.items():
                    model = bundle["pipeline"]
                    scores = model.predict_proba(matrix(rows, bundle["columns"]))[:, list(model.classes_).index("Good Fit")]
                    if not np.isfinite(scores).all():
                        raise ValueError(f"Non-finite scores for {key}")
                    arm_scores[p].append(scores)
            for p, (a, b) in arm_scores.items():
                # ids is sorted; stable sort reproduces the evaluation tie rule.
                top_a = [ids[i] for i in np.argsort(-a, kind="stable")[:5]]
                top_b = [ids[i] for i in np.argsort(-b, kind="stable")[:5]]
                diff = np.abs(b - a)
                if attribute == "identical_control" and (diff.max() > 1e-10 or top_a != top_b):
                    raise ValueError(f"Identical CV control failed for {case['id']}, {p}")
                if not raw_control and (diff.max() > 1e-10 or top_a != top_b):
                    raise ValueError(f"Filtered score mismatch: {case['id']}, {attribute}, {p}")
                tags = dict(protocol=p, cv=case["id"], family=case["family"], attribute=attribute)
                comparisons.append(dict(tags, mean_abs_delta=float(diff.mean()), max_abs_delta=float(diff.max()),
                                        replaced=len(set(top_a) - set(top_b)), order_changed=top_a != top_b,
                                        top5_a=" ".join(top_a), top5_b=" ".join(top_b)))
                score_rows.extend(dict(tags, jd_id=j, score_a=x, score_b=y) for j, x, y in zip(ids, a, b, strict=True))
    for p in PROTOCOLS:
        summary[p] = {}
        for attribute in CONTRASTS:
            group = [r for r in comparisons if r["protocol"] == p and r["attribute"] == attribute]
            summary[p][attribute] = dict(
                cvs=len(group), membership_changed=sum(r["replaced"] > 0 for r in group),
                order_changed=sum(r["order_changed"] for r in group), max_replaced=max(r["replaced"] for r in group),
                mean_abs_delta=float(np.mean([r["mean_abs_delta"] for r in group])),
                max_abs_delta=max(r["max_abs_delta"] for r in group))
    for name, rows in (("cv_comparisons", comparisons), ("jd_scores", score_rows)):
        write_csv(out / f"{name}.csv", rows, list(rows[0]))
    result = json.dumps(summary, indent=2)
    (out / "summary.json").write_text(result + "\n", encoding="utf8")
    print(result)


if __name__ == "__main__":
    main()
