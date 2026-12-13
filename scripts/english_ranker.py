"""Inference for English CVs using the frozen candidate-to-jobs pipeline."""

import hashlib
from functools import lru_cache

import joblib

from matching_baselines import DATA, encode, load_encoder, model_dir
from matching_features import profile, values
from matching_inputs import JobCatalog
from train_matching import matrix


class EnglishRanker:
    def __init__(self):
        path = DATA / "lr/new_cv.joblib"
        if hashlib.sha256(path.read_bytes()).hexdigest() != "6ec9cffdb803cb140dda8affdbbf4e98d6217115a010e326790d1b97649085d4":
            raise ValueError("Unexpected new-CV model checksum")
        self.bundle = joblib.load(path)
        self.root = model_dir(False)
        self.runtime = load_encoder(self.root)

    @lru_cache(maxsize=1)
    def catalog(self, documents):
        jobs = dict(documents)
        profiles = {key: profile(jd, "jd") for key, jd in documents}
        return JobCatalog(jobs, encode(jobs, self.root, runtime=self.runtime), profiles)

    def rank(self, text, postings):
        if not postings:
            return []
        entries = {p.get("id") or p["title"]: p for p in postings}
        if len(entries) != len(postings):
            raise ValueError("Duplicate posting IDs")
        documents = tuple(sorted((key, "\n".join([p["title"], p["description"], p["requirements"]]))
                                 for key, p in entries.items()))
        catalog = self.catalog(documents)
        vector = encode({"cv": text}, self.root, batch_size=1, runtime=self.runtime)["cv"]
        rows = catalog.features(text, vector, catalog.ids)
        scores = self.scores(rows, text, documents, catalog)
        skills = values(profile(text, "cv")["skills"])
        result = []
        for key, row, score in zip(catalog.ids, rows, scores, strict=True):
            required = values(catalog.profiles[key]["skills"], "required")
            result.append(dict(title=entries[key]["title"], job_id=entries[key].get("id"),
                               good_fit_score=float(score), bm25=row["bm25"], minilm_cosine=row["embedding"],
                               required_matched=sorted(required & skills), required_missing=sorted(required - skills)))
        return sorted(result, key=lambda r: (-r["good_fit_score"], r["job_id"] or r["title"]))

    def scores(self, rows, text, documents, catalog):
        model = self.bundle["pipeline"]
        return model.predict_proba(matrix(rows, self.bundle["columns"]))[:, list(model.classes_).index("Good Fit")]
