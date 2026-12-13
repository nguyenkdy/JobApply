"""Replay the two changed validation scores with the frozen new-CV model."""

import csv
import json
from collections import Counter

import joblib
import numpy as np

from matching_features import clean, compare, experience
from prepare_matching import DATA, content_id, source_file
from train_matching import matrix, read_split


def main():
    out = DATA / "jd-experience"
    changed = json.loads((out / "validation.json").read_text())["new_cv"]["changed_pairs"]
    with (DATA / "features/pairs.csv").open(encoding="utf8", newline="") as f:
        features = list(csv.DictReader(f))
    rows = {(r["cv_id"], r["jd_id"]): r for r in read_split(features, "new_cv", "validation")}
    profiles = json.loads((DATA / "features/profiles.json").read_text(encoding="utf8"))
    bundle = joblib.load(DATA / "lr/new_cv.joblib")
    model, columns = bundle["pipeline"], bundle["columns"]
    count, gap = "comparable_experience_scopes", "min_stated_years_difference"
    median = float(model.steps[0][1].statistics_[columns.index(gap)])
    good = list(model.classes_).index("Good Fit")
    training = [r for r in features if r["new_cv"] == "train"]
    known = [r for r in training if r[gap] != ""]
    report = {"training_pairs": len(training), "known_gaps": len(known),
              "known_gap_labels": dict(Counter(r["label"] for r in known)),
              "training_gap_median": median, "pairs": []}
    for item in changed:
        cv_id, jd_id = item["cv_id"], item["jd_id"]
        row = rows[cv_id, jd_id]
        with source_file(row["source"], False).open(encoding="utf-8-sig", newline="") as f:
            raw = next(r for i, r in enumerate(csv.DictReader(f), 1) if i == int(row["record"]))
        assert (content_id(raw["resume_text"]), content_id(raw["job_description_text"]), raw["label"]) == (
            cv_id, jd_id, item["label"])
        cv = profiles["cv"][cv_id]
        jd = dict(profiles["jd"][jd_id], experience=experience(clean(raw["job_description_text"]), "jd"))
        new = row | compare(cv, jd)
        old_x, new_x = matrix([row, new], columns)
        different = ~np.isclose(old_x, new_x, equal_nan=True)
        assert {c for c, diff in zip(columns, different, strict=True) if diff} == {count, gap}
        scenarios = {
            "original": row,
            "count_only": row | {count: new[count]},
            "count_and_observed_median": new | {gap: median},
            "actual": new,
            "gap_minus_five": new | {gap: -5},
            "gap_plus_one": new | {gap: 1},
        }
        scores = dict(zip(scenarios, model.predict_proba(matrix(scenarios.values(), columns))[:, good], strict=True))
        np.testing.assert_allclose([scores["original"], scores["actual"]], [item["before"], item["after"]], atol=1e-12, rtol=0)
        scope = "software development"
        report["pairs"].append({
            "cv_id": cv_id, "jd_id": jd_id, "source": row["source"], "record": int(row["record"]),
            "label": item["label"], "scope": scope,
            "cv_years": [f["years"] for f in cv["experience"] if f["scope"] == scope],
            "jd_years": [f["years"] for f in jd["experience"] if f["scope"] == scope],
            "count_before": int(row[count]), "count_after": new[count],
            "gap_before": row[gap] or None, "gap_after": new[gap], "scores": scores,
        })
    (out / "score-diagnosis.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
