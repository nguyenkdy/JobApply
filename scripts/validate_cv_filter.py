"""Paired validation-only comparison of full and filtered CV text with frozen rankers."""

import csv
import hashlib
import json

import joblib
import numpy as np

from matching_baselines import DATA, PROTOCOLS, encode, model_dir, write_csv
from matching_features import profile
from matching_inputs import JobCatalog, scoring_text
from prepare_matching import CHECKSUMS, content_id, source_file
from train_matching import evaluate, matrix, pools


def load_validation():
    with (DATA / "prepared/pairs.csv").open(encoding="utf8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if any(r[p] == "validation" for p in PROTOCOLS)]
    required = {(r["source"], int(r["record"])): r for r in rows}
    cvs, jobs = {}, {}
    for src in CHECKSUMS:
        with source_file(src, False).open(encoding="utf-8-sig", newline="") as f:
            for i, raw in enumerate(csv.DictReader(f), 1):
                r = required.get((src, i))
                if r is None:
                    continue
                cv, jd = raw["resume_text"], raw["job_description_text"]
                if (content_id(cv), content_id(jd), raw["label"]) != (r["cv_id"], r["jd_id"], r["label"]):
                    raise ValueError("Mismatch with source validation record")
                cvs.setdefault(r["cv_id"], cv)
                jobs.setdefault(r["jd_id"], " ".join(jd.split()))
    return rows, cvs, jobs


def qualifications(text):
    p = profile(text, "cv")
    return {(kind, f["term"], f["status"]) for kind in ("skills", "titles") for f in p[kind]} | {
        ("experience", f["scope"], f["years"], f["upper"], f["status"]) for f in p["experience"]}


def main():
    rows, cvs, jobs = load_validation()
    views = {cv: {"before": scoring_text(raw, raw_control=True), "after": scoring_text(raw)} for cv, raw in cvs.items()}
    coverage = []
    cv_texts = {}
    for cv, v in views.items():
        changed = content_id(v["before"]) != content_id(v["after"])
        before, after = qualifications(v["before"]), qualifications(v["after"])
        coverage.append(dict(cv_id=cv, changed=changed, removed_terms=len(before - after), added_terms=len(after - before)))
        for text in v.values():
            cv_texts[content_id(text)] = " ".join(text.split())
    root = model_dir(False)
    # Identical CV text has one vector in both arms. Isolate the filter from int8 batch effects.
    vectors = encode(cv_texts, root, batch_size=1)
    jd_vectors = encode(jobs, root)
    jd_profiles = json.loads((DATA / "features/profiles.json").read_text(encoding="utf8"))["jd"]
    frozen = json.loads((DATA / "test/summary.json").read_text(encoding="utf8"))
    out = DATA / "mitigation/validation"
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "cv_coverage.csv", coverage, list(coverage[0]))
    report = dict(unique_cvs=len(cvs), changed_cvs=sum(r["changed"] for r in coverage),
                  lost_qualifications=sum(r["removed_terms"] > 0 for r in coverage),
                  gained_qualifications=sum(r["added_terms"] > 0 for r in coverage))
    for p in PROTOCOLS:
        path = DATA / "lr" / f"{p}.joblib"
        if hashlib.sha256(path.read_bytes()).hexdigest() != frozen[p]["model_sha256"]:
            raise ValueError("Model changed since quality test")
        bundle = joblib.load(path)
        model = bundle["pipeline"]
        groups = pools([r for r in rows if r[p] == "validation"])
        ids = {r["jd_id"] for rs in groups.values() for r in rs}
        catalog = JobCatalog({j: jobs[j] for j in ids}, jd_vectors, jd_profiles)
        result = dict(cvs=len(groups), changed_cvs=sum(r["changed"] for r in coverage if r["cv_id"] in groups))
        table = []
        for cv, pool in groups.items():
            entries = [dict(cv_id=cv, jd_id=r["jd_id"], label=r["label"]) for r in pool]
            for arm, text in views[cv].items():
                items = catalog.features(text, vectors[content_id(text)], [r["jd_id"] for r in pool])
                scores = model.predict_proba(matrix(items, bundle["columns"]))[:, list(model.classes_).index("Good Fit")]
                for entry, inputs, score in zip(entries, items, scores, strict=True):
                    entry.update({f"{arm}_bm25": inputs["bm25"], f"{arm}_embedding": inputs["embedding"],
                                  f"{arm}_lr": float(score)})
            table.extend(entries)
        details = []
        for arm in ("before", "after"):
            result[arm] = {}
            for method in ("bm25", "embedding", "lr"):
                scores = [r[f"{arm}_{method}"] for r in table]
                if not np.isfinite(scores).all():
                    raise ValueError("Invalid score")
                by_cv, result[arm][method] = evaluate(table, scores)
                details.extend(dict(r, arm=arm, method=method) for r in by_cv)
        eligible = {r["cv_id"] for r in details}
        result.update(pairs=len(table), eligible_cvs=len(eligible),
                      eligible_changed_cvs=sum(r["changed"] for r in coverage if r["cv_id"] in eligible))
        report[p] = result
        for name, data in (("scores", table), ("by_cv", details)):
            write_csv(out / f"{p}_{name}.csv", data, list(data[0]))
    output = json.dumps(report, indent=2)
    (out / "summary.json").write_text(output + "\n", encoding="utf8")
    print(output)


if __name__ == "__main__":
    main()
