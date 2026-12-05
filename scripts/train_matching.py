"""Train and select three-class CV -> JD classifiers using existing train/validation labels."""

import csv
import json
import warnings
from collections import defaultdict
from statistics import mean

import joblib
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from matching_baselines import DATA, MODEL_REV, PROTOCOLS, REVISION, metrics, write_csv

TEXT = ("bm25", "embedding")
FEATURE_SETS = {
    "text": TEXT,
    "combined": (*TEXT, "skill_mention_coverage", "required_skill_coverage", "preferred_skill_coverage",
                 "title_mention_coverage", "comparable_experience_scopes", "min_stated_years_difference"),
}


def pair(row):
    return row["cv_id"], row["jd_id"]


def read_split(features, protocol, split):
    selected = {pair(r): r for r in features if r[protocol] == split}
    filename = f"{protocol}_train_scores.csv" if split == "train" else f"{protocol}_scores.csv"
    with (DATA / "baselines" / filename).open(encoding="utf8", newline="") as f:
        scores = list(csv.DictReader(f))
    if len(scores) != len(selected) or {pair(s) for s in scores} != selected.keys():
        raise ValueError(f"Score pairs differ from feature split: {filename}")
    rows = []
    for s in scores:
        r = selected[pair(s)]
        if s["label"] != r["label"] or r["label"] not in {"Good Fit", "Potential Fit", "No Fit"}:
            raise ValueError("Inconsistent source labels")
        rows.append(dict(r, bm25=float(s["bm25"]), embedding=float(s["embedding"])))
    return rows


def pools(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["cv_id"]].append(r)
    return groups


def hard_negatives(train):
    selected = []
    for pool in pools(train).values():
        positives = [r for r in pool if r["label"] == "Good Fit"]
        negatives = [r for r in pool if r["label"] == "No Fit"]
        if not positives or not negatives:
            continue
        # At most one negative per method and CV. A tie with the positive is insufficient.
        for method in TEXT:
            best = max(positives, key=lambda r: (r[method], r["jd_id"]))
            hard = max(negatives, key=lambda r: (r[method], r["jd_id"]))
            if hard[method] > best[method]:
                selected.append(dict(cv_id=hard["cv_id"], jd_id=hard["jd_id"], label=hard["label"], method=method,
                                     score=hard[method], good_jd_id=best["jd_id"], good_score=best[method]))
    return selected


def matrix(rows, columns):
    return np.array([[np.nan if r[c] in ("", None) else float(r[c]) for c in columns] for r in rows])


def evaluate(rows, scores):
    groups = pools([dict(r, lr=float(score)) for r, score in zip(rows, scores, strict=True)])
    per_cv = []
    for cv, group in groups.items():
        labels = {r["label"] for r in group}
        if len(group) > 5 and "Good Fit" in labels and len(labels) > 1:
            recall, ndcg = metrics(group, "lr")
            per_cv.append(dict(cv_id=cv, recall_at_5=recall, ndcg_at_5=ndcg))
    return per_cv, {m: mean(r[m] for r in per_cv) for m in ("ndcg_at_5", "recall_at_5")}


def selection_key(result):
    # Stable ties favor fewer inputs, no reweighting, then stronger regularization.
    return (result["ndcg_at_5"], result["recall_at_5"], result["features"] == "text",
            -result["negative_weight"], -result["C"])


def train_protocol(features, protocol, out):
    train = read_split(features, protocol, "train")
    validation = read_split(features, protocol, "validation")
    group = "cv_id" if protocol == "new_cv" else "jd_id"
    if {r[group] for r in train} & {r[group] for r in validation}:
        raise ValueError(f"Train/validation overlap: {protocol}")
    mined = hard_negatives(train)
    hard = {pair(r) for r in mined}
    write_csv(out / f"{protocol}_hard_negatives.csv", mined,
              ["cv_id", "jd_id", "label", "method", "score", "good_jd_id", "good_score"])
    y = [r["label"] for r in train]
    grid = []
    best_result = None
    for name, columns in FEATURE_SETS.items():
        x = matrix(train, columns)
        v = matrix(validation, columns)
        for weight in (1, 2):
            weights = np.array([weight if pair(r) in hard else 1 for r in train])
            for c in (0.1, 1.0, 10.0):
                model = make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                                      StandardScaler(), LogisticRegression(C=c, max_iter=1000, solver="lbfgs"))
                model.fit(x, y, logisticregression__sample_weight=weights)
                scores = model.predict_proba(v)[:, list(model.classes_).index("Good Fit")]
                per_cv, averages = evaluate(validation, scores)
                result = dict(features=name, C=c, negative_weight=weight, **averages)
                grid.append(result)
                if best_result is None or selection_key(result) > selection_key(best_result):
                    best_result = result
                    best_model, best_scores, best_per_cv = model, scores, per_cv
    joblib.dump(dict(pipeline=best_model, columns=FEATURE_SETS[best_result["features"]], config=best_result,
                     positive_class="Good Fit", protocol=protocol, dataset_revision=REVISION, encoder_revision=MODEL_REV),
                out / f"{protocol}.joblib")
    predictions = [dict(cv_id=r["cv_id"], jd_id=r["jd_id"], label=r["label"], p_good_fit=float(s))
                   for r, s in zip(validation, best_scores, strict=True)]
    for suffix, table in (("predictions", predictions), ("metrics_by_cv", best_per_cv), ("grid", grid)):
        write_csv(out / f"{protocol}_{suffix}.csv", table, list(table[0]))
    return dict(train_pairs=len(train), validation_pairs=len(validation), eligible_cvs=len(best_per_cv),
                hard_negatives=len(hard), selected=best_result,
                variants=[max((r for r in grid if r["features"] == name and r["negative_weight"] == weight),
                              key=selection_key) for name in FEATURE_SETS for weight in (1, 2)])


def main():
    with (DATA / "features/pairs.csv").open(encoding="utf8", newline="") as f:
        features = list(csv.DictReader(f))
    if len({pair(r) for r in features}) != len(features):
        raise ValueError("Duplicate feature pairs")
    out = DATA / "lr"
    out.mkdir(parents=True, exist_ok=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        report = {p: train_protocol(features, p, out) for p in PROTOCOLS}
    result = json.dumps(report, indent=2)
    (out / "validation.json").write_text(result + "\n", encoding="utf8")
    print(result)


if __name__ == "__main__":
    main()
