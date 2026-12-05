"""Held-out CV -> JD ranking evaluation using the saved validation-selected pipelines."""

import csv
import hashlib
import json

import joblib

from matching_baselines import DATA, MODEL_REV, PROTOCOLS, REVISION, encode, load_texts, model_dir, score_pairs, write_csv
from train_matching import FEATURE_SETS, evaluate, matrix, pair


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    manifest = read(DATA / "prepared/pairs.csv")
    features = {pair(r): r for r in read(DATA / "features/pairs.csv")}
    held = [r for r in manifest if any(r[p] == "test" for p in PROTOCOLS)]
    texts = load_texts(held)
    vectors = encode(texts, model_dir(False))
    out = DATA / "test"
    out.mkdir(parents=True, exist_ok=True)
    validation = json.loads((DATA / "lr/validation.json").read_text(encoding="utf8"))
    report = dict(dataset_revision=REVISION, encoder_revision=MODEL_REV, split="test")
    for protocol in PROTOCOLS:
        test = [r for r in manifest if r[protocol] == "test"]
        group = "cv_id" if protocol == "new_cv" else "jd_id"
        seen = {r[group] for r in manifest if r[protocol] != "test"}
        if any(r[group] in seen or any(r[k] != features[pair(r)][k] for k in r) for r in test):
            raise ValueError(f"Invalid test manifest: {protocol}")
        model_path = DATA / "lr" / f"{protocol}.joblib"
        bundle = joblib.load(model_path)
        config = validation[protocol]["selected"]
        if (bundle["config"] != config or bundle["protocol"] != protocol or bundle["dataset_revision"] != REVISION
                or bundle["encoder_revision"] != MODEL_REV or bundle["columns"] != FEATURE_SETS[config["features"]]):
            raise ValueError(f"Model incompatible with frozen experiment: {protocol}")
        predictions = score_pairs(test, texts, vectors)
        inputs = [features[pair(r)] | r for r in predictions]
        model = bundle["pipeline"]
        lr = model.predict_proba(matrix(inputs, bundle["columns"]))[:, list(model.classes_).index("Good Fit")]
        for row, score in zip(predictions, lr, strict=True):
            row["lr"] = float(score)
        result = dict(pairs=len(test), cvs=len({r["cv_id"] for r in test}), jds=len({r["jd_id"] for r in test}),
                      model_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(), methods={})
        per_cv = []
        for method in ("bm25", "embedding", "lr"):
            details, result["methods"][method] = evaluate(predictions, [r[method] for r in predictions])
            per_cv.extend(dict(row, method=method) for row in details)
        result["eligible_cvs"] = len(details)
        report[protocol] = result
        for suffix, rows in (("scores", predictions), ("metrics_by_cv", per_cv)):
            write_csv(out / f"{protocol}_{suffix}.csv", rows, list(rows[0]))
    output = json.dumps(report, indent=2)
    (out / "summary.json").write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
