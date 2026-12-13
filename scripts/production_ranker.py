"""Serve the validated ordinal multi-view ranker with startup SHA-256 verification."""

from functools import lru_cache
import hashlib

import joblib
import numpy as np

from matching_baselines import BM25, DATA, WORD, encode, load_encoder, model_dir
from matching_features import profile, values
from ordinal_multiview_ranker import (
    batch_encode_short,
    compute_semantic_summary,
    extract_cv_views,
    extract_jd_views,
)
from professional_cv import professional_text

MODEL_ARTIFACT = "ranking-order/ordinal-multiview.joblib"
MODEL_SHA256 = "b4331bdab886cc384a2acfd266b778175f0da4b3370bb819094cfc37d8879cab"


def verified_bundle(filename, digest):
    path = DATA / filename
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected model checksum: {filename}")
    return joblib.load(path)


class ProductionRanker:
    def __init__(self):
        payload = verified_bundle(MODEL_ARTIFACT, MODEL_SHA256)
        self.model = payload["model"]
        self.root = model_dir(False)
        self.runtime = load_encoder(self.root)

    @lru_cache(maxsize=1)
    def prepare_catalog(self, documents):
        jobs = dict(documents)
        ids = sorted(jobs)
        jd_full = encode(jobs, self.root, runtime=self.runtime)
        short_inputs = {}
        chunk_counts = {}
        for key, text in documents:
            jh, jr, chunks = extract_jd_views(text)
            short_inputs[f"jh:{key}"] = jh
            short_inputs[f"jr:{key}"] = jr
            chunk_counts[key] = len(chunks)
            for idx, ch in enumerate(chunks):
                short_inputs[f"jc:{key}:{idx}"] = ch
        svecs = batch_encode_short(short_inputs, self.runtime)
        jd_head = {k: svecs[f"jh:{k}"] for k in ids}
        jd_reqs = {k: svecs[f"jr:{k}"] for k in ids}
        jd_chunks = {k: np.stack([svecs[f"jc:{k}:{i}"] for i in range(chunk_counts[k])]) for k in ids}
        jd_profiles = {k: profile(jobs[k], "jd") for k in ids}
        bm25 = BM25(jobs)
        return ids, jobs, jd_full, jd_head, jd_reqs, jd_chunks, jd_profiles, bm25

    def rank(self, text, postings):
        if not postings:
            return []
        cv_clean = professional_text(text)
        if not cv_clean.strip():
            raise ValueError("CV contains no scorable text after filtering")
        entries = {p.get("id") or p["title"]: p for p in postings}
        if len(entries) != len(postings):
            raise ValueError("Duplicate posting IDs")
        documents = tuple(
            sorted((key, "\n".join([p["title"], p["description"], p["requirements"]])) for key, p in entries.items())
        )
        ids, jobs, jd_full, jd_head, jd_reqs, jd_chunks, jd_profiles, bm25 = self.prepare_catalog(documents)

        cv_full_vec = encode({"cv": cv_clean}, self.root, batch_size=1, runtime=self.runtime)["cv"]
        ch_text, c_chunks = extract_cv_views(cv_clean)
        cv_short = {"ch:cv": ch_text, **{f"cc:{i}": c for i, c in enumerate(c_chunks)}}
        c_vecs = batch_encode_short(cv_short, self.runtime)
        cv_h_vec = c_vecs["ch:cv"]
        cv_ch_mat = np.stack([c_vecs[f"cc:{i}"] for i in range(len(c_chunks))])

        sem_lookup = {
            f"cv|{k}": compute_semantic_summary(cv_h_vec, cv_ch_mat, jd_head[k], jd_reqs[k], jd_chunks[k])
            for k in ids
        }
        query = sorted(set(WORD.findall(cv_clean.casefold())))
        rows = [
            {"cv_id": "cv", "jd_id": k, "bm25": bm25.score(query, k), "embedding": float(cv_full_vec @ jd_full[k])}
            for k in ids
        ]
        cv_prof = {"cv": profile(cv_clean, "cv")}
        scores, pgf, ppf, pnf = self.model.predict(
            rows,
            {"cv": cv_clean},
            jobs,
            cv_prof,
            jd_profiles,
            sem_lookup,
            {"cv": cv_full_vec},
            jd_full,
            {"cv": cv_h_vec},
            jd_head,
            jd_reqs,
        )
        skills = values(cv_prof["cv"]["skills"])
        result = []
        for key, row, sc, g, p, n in zip(ids, rows, scores, pgf, ppf, pnf, strict=True):
            required = values(jd_profiles[key]["skills"], "required")
            result.append(
                dict(
                    title=entries[key]["title"],
                    job_id=entries[key].get("id"),
                    good_fit_score=float(sc),
                    p_good_fit=float(g),
                    p_potential_fit=float(p),
                    p_no_fit=float(n),
                    bm25=row["bm25"],
                    minilm_cosine=row["embedding"],
                    required_matched=sorted(required & skills),
                    required_missing=sorted(required - skills),
                )
            )
        return sorted(result, key=lambda r: (-r["good_fit_score"], r["job_id"] or r["title"]))
