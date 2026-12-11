"""Explain the Good Fit probability gap between two labelled web results. Read CV text from stdin."""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from english_ranker import EnglishRanker
from matching_baselines import WORD, encode
from matching_features import profile, values
from matching_inputs import scoring_text
from train_matching import matrix


def probability_contributions(pipeline, first, second, good):
    """Average each raw feature's effect over all orders of replacing second by first."""
    n = len(first)
    masks = np.arange(1 << n)
    bits = 1 << np.arange(n)
    hybrids = np.where((masks[:, None] & bits) != 0, first, second)
    scores = pipeline.predict_proba(hybrids)[:, good]
    effects = []
    for bit in bits:
        effects.append(sum((scores[mask | bit] - scores[mask]) / (n * math.comb(n - 1, int(mask).bit_count()))
                           for mask in masks if not (mask & bit)))
    np.testing.assert_allclose(sum(effects), scores[-1] - scores[0], atol=1e-12)
    return effects


def explain(text, jobs, web, ranks):
    ranker = EnglishRanker()
    documents = tuple(sorted((j["id"], "\n".join(j[c] for c in ("title", "description", "requirements"))) for j in jobs))
    catalog = ranker.catalog(documents)
    vector = encode({"cv": text}, ranker.root, batch_size=1, runtime=ranker.runtime)["cv"]
    rows = catalog.features(text, vector, catalog.ids)
    columns = ranker.bundle["columns"]
    pipeline = ranker.bundle["pipeline"]
    x = matrix(rows, columns)
    probs = pipeline.predict_proba(x)
    good = list(pipeline.classes_).index("Good Fit")
    order = sorted(range(len(rows)), key=lambda i: (-probs[i, good], catalog.ids[i]))
    references = {j["global_rank"]: j for j in web["comparison"]["jobs"]}
    if len(order) != web["total"]:
        raise ValueError("Catalog size differs from the web result")
    for rank, job in references.items():
        i = order[rank - 1]
        if catalog.ids[i] != job["job_id"]:
            raise ValueError(f"Web job differs at rank {rank}")
        np.testing.assert_allclose(probs[i, good], job["good_fit_score"], rtol=0, atol=1e-9)
    indices = [order[r - 1] for r in ranks]
    first, second = indices
    effects = probability_contributions(pipeline, x[first], x[second], good)
    same_embedding = x[first].copy()
    embedding = columns.index("embedding")
    same_embedding[embedding] = x[second, embedding]
    matched_embedding_score = pipeline.predict_proba(same_embedding.reshape(1, -1))[0, good]
    cv = profile(text, "cv")
    detail = []
    for r, i in zip(ranks, indices, strict=True):
        ref = references[r]
        jd = catalog.profiles[ref["job_id"]]
        skills = values(jd["skills"])
        detail.append(dict(rank=r, job_id=ref["job_id"], title=ref["title"], source_label=ref["source_label"],
                           probabilities=dict(zip(pipeline.classes_, probs[i], strict=True)), raw_features=rows[i],
                           recognized_skills=sorted(skills), matched_skills=sorted(skills & values(cv["skills"])),
                           required=sorted(values(jd["skills"], "required")), preferred=sorted(values(jd["skills"], "preferred")),
                           titles=sorted(values(jd["titles"])), experience=jd["experience"]))
    bm25 = catalog.postings
    terms = sorted(set(WORD.findall(text.casefold())))
    a, b = (catalog.ids[i] for i in indices)
    diffs = {t: bm25.score([t], a) - bm25.score([t], b) for t in terms}
    np.testing.assert_allclose(sum(diffs.values()), rows[first]["bm25"] - rows[second]["bm25"], atol=1e-10)
    return dict(catalog_size=len(order), checked_labelled_web_rows=len(references), jobs=detail,
                cv_experience=cv["experience"], cv_titles=sorted(values(cv["titles"])),
                good_fit_gap_pp=float(100 * (probs[first, good] - probs[second, good])),
                first_score_with_second_embedding=float(matched_embedding_score),
                feature_contribution_pp={c:100 * v for c, v in zip(columns, effects, strict=True)},
                bm25_largest_term_advantages=dict(sorted(diffs.items(), key=lambda item: -item[1])[:10]),
                bm25_largest_term_disadvantages=dict(sorted(diffs.items(), key=lambda item: item[1])[:10]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--web-result", type=Path, required=True)
    parser.add_argument("--ranks", type=int, nargs=2, required=True)
    args = parser.parse_args()
    jobs = json.loads(args.jobs.read_text(encoding="utf8"))
    web = json.loads(args.web_result.read_text(encoding="utf8"))
    if len(set(args.ranks)) != 2 or not set(args.ranks) <= {j["global_rank"] for j in web["comparison"]["jobs"]}:
        parser.error("Choose two distinct ranks with source labels in the web result.")
    print(json.dumps(explain(scoring_text(sys.stdin.read()), jobs, web, args.ranks), indent=2, allow_nan=False))
