"""Rank the English demo vacancies for CV text on stdin using the frozen new-CV model."""

import hashlib
import json
import sys
from pathlib import Path

import joblib

from matching_baselines import DATA, encode, model_dir
from matching_features import profile, values
from matching_inputs import JobCatalog, scoring_text
from train_matching import matrix


def main():
    text = scoring_text(sys.stdin.read())
    source = Path(__file__).resolve().parents[1] / "examples/matching/english-jobs.json"
    postings = json.loads(source.read_text(encoding="utf8"))
    jobs = {p["title"]: "\n".join([p["title"], p["description"], p["requirements"]]) for p in postings}
    profiles = {title: profile(jd, "jd") for title, jd in jobs.items()}
    path = DATA / "lr/new_cv.joblib"
    frozen = json.loads((DATA / "test/summary.json").read_text(encoding="utf8"))
    if hashlib.sha256(path.read_bytes()).hexdigest() != frozen["new_cv"]["model_sha256"]:
        raise ValueError("The new-CV model differs from the frozen evaluation model")
    bundle = joblib.load(path)
    encoder = model_dir(False)
    vector = encode({"cv": text}, encoder, batch_size=1)["cv"]
    catalog = JobCatalog(jobs, encode(jobs, encoder), profiles)
    rows = catalog.features(text, vector, catalog.ids)
    model = bundle["pipeline"]
    scores = model.predict_proba(matrix(rows, bundle["columns"]))[:, list(model.classes_).index("Good Fit")]
    skills = values(profile(text, "cv")["skills"])
    result = []
    for title, row, score in zip(catalog.ids, rows, scores, strict=True):
        required = values(profiles[title]["skills"], "required")
        result.append(dict(title=title, good_fit_score=float(score), bm25=row["bm25"],
                           minilm_cosine=row["embedding"], required_matched=sorted(required & skills),
                           required_missing=sorted(required - skills)))
    print(json.dumps(sorted(result, key=lambda r: (-r["good_fit_score"], r["title"])), indent=2))


if __name__ == "__main__":
    main()
