"""Rank the English demo vacancies for CV text on stdin using the frozen new-CV model."""

import argparse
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path,
                        default=Path(__file__).resolve().parents[1] / "examples/matching/english-jobs.json",
                        help="English JD fixtures or a JSON list of vacancies from Job Service.")
    args = parser.parse_args()
    text = scoring_text(sys.stdin.read())
    postings = json.loads(args.jobs.read_text(encoding="utf8"))
    if not postings:
        print("[]")
        return
    entries = {p.get("id") or p["title"]: p for p in postings}
    if len(entries) != len(postings):
        raise ValueError("Provide a unique job ID for each posting with the same title.")
    jobs = {key: "\n".join([p["title"], p["description"], p["requirements"]]) for key, p in entries.items()}
    profiles = {key: profile(jd, "jd") for key, jd in jobs.items()}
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
    for key, row, score in zip(catalog.ids, rows, scores, strict=True):
        required = values(profiles[key]["skills"], "required")
        result.append(dict(title=entries[key]["title"], job_id=entries[key].get("id"),
                           good_fit_score=float(score), bm25=row["bm25"],
                           minilm_cosine=row["embedding"], required_matched=sorted(required & skills),
                           required_missing=sorted(required - skills)))
    print(json.dumps(sorted(result, key=lambda r: (-r["good_fit_score"], r["job_id"] or r["title"])), indent=2))


if __name__ == "__main__":
    main()
