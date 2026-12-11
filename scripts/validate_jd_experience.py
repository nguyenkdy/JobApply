"""Compare cached and current JD experience on labelled validation pairs with frozen LR models."""

import csv
import json

import joblib
import numpy as np

from matching_baselines import PROTOCOLS
from matching_features import clean, compare, experience
from prepare_matching import DATA, content_id, source_file
from train_matching import evaluate, read_split, matrix


def validation_experience(features):
    needed = {(r["source"], int(r["record"])): r["jd_id"] for r in features
              if any(r[p] == "validation" for p in PROTOCOLS)}
    result = {}
    for source in sorted({s for s, _ in needed}):
        with source_file(source, False).open(encoding="utf-8-sig", newline="") as f:
            for record, row in enumerate(csv.DictReader(f), 1):
                key = needed.get((source, record))
                if key is None or key in result:
                    continue
                text = row["job_description_text"]
                if content_id(text) != key:
                    raise ValueError(f"JD differs from manifest at {source} record {record}")
                result[key] = experience(clean(text), "jd")
    return result


def main():
    with (DATA / "features/pairs.csv").open(encoding="utf8", newline="") as f:
        features = list(csv.DictReader(f))
    cached = json.loads((DATA / "features/profiles.json").read_text(encoding="utf8"))
    current = validation_experience(features)
    report = {}
    for protocol in PROTOCOLS:
        old = read_split(features, protocol, "validation")
        new = []
        for row in old:
            key = row["jd_id"]
            jd = dict(cached["jd"][key], experience=current[key])
            new.append(row | compare(cached["cv"][row["cv_id"]], jd))
        bundle = joblib.load(DATA / "lr" / f"{protocol}.joblib")
        model = bundle["pipeline"]
        good = list(model.classes_).index("Good Fit")
        keys = {r["jd_id"] for r in old}
        result = {"pairs": len(old), "distinct_jds": len(keys)}
        scores = {}
        for name, rows in (("before", old), ("after", new)):
            scores[name] = model.predict_proba(matrix(rows, bundle["columns"]))[:, good]
            per_cv, metrics = evaluate(rows, scores[name])
            result[name] = dict(metrics, eligible_cvs=len(per_cv),
                                jds_with_years=sum(bool(cached["jd"][k]["experience"] if name == "before"
                                                        else current[k]) for k in keys),
                                comparable_pairs=sum(int(r["comparable_experience_scopes"]) > 0 for r in rows))
        changed = np.flatnonzero(np.abs(scores["after"] - scores["before"]) > 1e-12)
        result["changed_pairs"] = [dict(cv_id=old[i]["cv_id"], jd_id=old[i]["jd_id"], label=old[i]["label"],
                                        before=scores["before"][i], after=scores["after"][i]) for i in changed]
        report[protocol] = result
    out = DATA / "jd-experience"
    out.mkdir(exist_ok=True)
    (out / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
