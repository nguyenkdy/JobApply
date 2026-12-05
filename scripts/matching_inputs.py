"""CV scoring inputs shared by offline validation, the audit and future inference."""

import numpy as np

from matching_baselines import BM25, WORD
from matching_features import compare, profile
from professional_cv import professional_text


def scoring_text(raw, *, candidate_name=None, raw_control=False):
    text = raw if raw_control else professional_text(raw, candidate_name=candidate_name)
    if not text.strip():
        raise ValueError("CV contains no scorable text after filtering")
    return text


class JobCatalog:
    def __init__(self, docs, vectors, profiles):
        self.ids = sorted(docs)
        self.index = {jd: i for i, jd in enumerate(self.ids)}
        self.vectors = np.stack([vectors[j] for j in self.ids])
        self.profiles = profiles
        self.postings = BM25(docs)

    def features(self, cv_text, cv_vector, jobs):
        qualifications = profile(cv_text, "cv")
        query = sorted(set(WORD.findall(cv_text.casefold())))
        similarities = self.vectors @ cv_vector
        return [dict(compare(qualifications, self.profiles[j]), bm25=self.postings.score(query, j),
                     embedding=float(similarities[self.index[j]])) for j in jobs]
