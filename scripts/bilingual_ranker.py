"""Unified Bilingual (English + Vietnamese + Cross-Lingual) Multi-View Conditional Ordinal Ranker (v2)."""

from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import re
import threading

import joblib
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix, hstack
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

try:
    from scripts.bilingual_text import (
        BILINGUAL_CV_MGR_RE,
        BILINGUAL_MGR_HEAD_RE,
        FAMILIES,
        bilingual_compare,
        bilingual_family_vector,
        bilingual_profile,
        bilingual_subrole_vector,
        bilingual_tokenize,
        clean_cv_text,
        clean_jd_text,
        detect_lang,
        extract_bilingual_cv_views,
        extract_bilingual_jd_views,
        values,
    )
    from scripts.e5_onnx import E5OnnxEncoder
except ImportError:
    from bilingual_text import (
        BILINGUAL_CV_MGR_RE,
        BILINGUAL_MGR_HEAD_RE,
        FAMILIES,
        bilingual_compare,
        bilingual_family_vector,
        bilingual_profile,
        bilingual_subrole_vector,
        bilingual_tokenize,
        clean_cv_text,
        clean_jd_text,
        detect_lang,
        extract_bilingual_cv_views,
        extract_bilingual_jd_views,
        values,
    )
    from e5_onnx import E5OnnxEncoder

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BILINGUAL_ARTIFACT = ROOT / "data" / "bilingual" / "bilingual-ordinal-multiview.joblib"
BILINGUAL_MODEL_SHA256 = "6508455f0ac8b139179dd665948246fe15a55897b6f9be36d6e6d227e1982ef0"
REGIMES = ("en_en", "vi_vi", "vi_en", "en_vi")


def _sigm(z):
    return np.where(z >= 0, 1.0 / (1.0 + np.exp(-z)), np.exp(z) / (1.0 + np.exp(z)))


def _l2_rows(mat: np.ndarray) -> np.ndarray:
    norms = np.maximum(np.linalg.norm(mat, axis=1, keepdims=True), 1e-8)
    return (mat / norms).astype(np.float32)


def _l2_vec(vec: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(vec))
    return (vec / (n if n > 1e-8 else 1.0)).astype(np.float32)


def cos_sim(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    return float((a @ b) / (na * nb)) if (na > 0 and nb > 0) else 0.0


def estimate_cv_years(prof: dict) -> float:
    exps = prof["experience"]
    if not exps:
        return np.nan
    role_years = [f["years"] for f in exps if f.get("role")]
    best = max(f["years"] for f in exps)
    if len(role_years) > 1:
        best = max(best, min(sum(role_years), 25.0))
    return float(best)


def estimate_jd_req_years(jd_exps: list[dict]) -> float:
    req = [f["years"] for f in jd_exps if f["status"] != "preferred"]
    return float(max(req)) if req else np.nan


class SimpleBM25:
    def __init__(self, tokenized_docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        n = max(len(tokenized_docs), 1)
        self.avgdl = sum(len(d) for d in tokenized_docs) / n if tokenized_docs else 1.0
        df = Counter(t for d in tokenized_docs for t in set(d))
        self.idf = {t: math.log(1.0 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def score(self, query_tokens: set[str], doc_tokens: list[str]) -> float:
        if not doc_tokens or not query_tokens:
            return 0.0
        tf = Counter(doc_tokens)
        dl = len(doc_tokens)
        norm_denom = self.k1 * (1.0 - self.b + self.b * dl / max(self.avgdl, 1.0))
        total = 0.0
        for t in query_tokens:
            f = tf.get(t, 0)
            if f:
                total += self.idf.get(t, 0.0) * (f * (self.k1 + 1.0)) / (f + norm_denom)
        return float(total)


def compute_bilingual_semantic_summary(
    cv_f: np.ndarray,
    cv_h: np.ndarray,
    cv_chs: np.ndarray,
    jd_f: np.ndarray,
    jd_h: np.ndarray,
    jd_r: np.ndarray,
    jd_chs: np.ndarray,
    means: dict,
    cv_lang: str,
    jd_lang: str,
) -> np.ndarray:
    """Compute 16 raw + per-language centered multi-view semantic alignment features."""
    raw_full = float(cv_f @ jd_f)
    raw_head = float(cv_h @ jd_h)
    raw_f_req = float(cv_f @ jd_r)
    raw_grid = jd_chs @ cv_chs.T
    raw_jd_cov = float(raw_grid.max(axis=1).mean())

    uf = _l2_vec(cv_f - means[f"cv_full_{cv_lang}"])
    uh = _l2_vec(cv_h - means[f"cv_head_{cv_lang}"])
    vf = _l2_vec(jd_f - means[f"jd_full_{jd_lang}"])
    vh = _l2_vec(jd_h - means[f"jd_head_{jd_lang}"])
    vr = _l2_vec(jd_r - means[f"jd_reqs_{jd_lang}"])

    c_chs = _l2_rows(cv_chs - means[f"cv_chunk_{cv_lang}"])
    j_chs = _l2_rows(jd_chs - means[f"jd_chunk_{jd_lang}"])
    c_mean = _l2_vec(c_chs.mean(axis=0))

    grid_c = j_chs @ c_chs.T
    jd_max = grid_c.max(axis=1)
    cv_max = grid_c.max(axis=0)

    c_full = float(uf @ vf)
    c_head = float(uh @ vh)
    c_f_req = float(uf @ vr)
    c_h_req = float(uh @ vr)
    c_cm_head = float(c_mean @ vh)
    c_cm_req = float(c_mean @ vr)
    c_jd_mean = float(jd_max.mean())
    c_jd_p25 = float(np.percentile(jd_max, 25))
    c_jd_p75 = float(np.percentile(jd_max, 75))
    c_cv_mean = float(cv_max.mean())
    c_peak = float(grid_c.max())
    c_inter = float(max(c_head, 0.0) * max(c_cm_req, 0.0))

    return np.array(
        [
            c_full,
            c_head,
            c_f_req,
            c_h_req,
            c_cm_head,
            c_cm_req,
            c_jd_mean,
            c_jd_p25,
            c_jd_p75,
            c_cv_mean,
            c_peak,
            c_inter,
            raw_full,
            raw_head,
            raw_f_req,
            raw_jd_cov,
        ],
        dtype=np.float32,
    )


def fit_monotone_logreg(x_mat, y, sample_weight, c_dense, c_prod, n_dense, mono_signs):
    n_feat = x_mat.shape[1]
    sw = sample_weight.astype(np.float64)
    y_f = y.astype(np.float64)
    reg = np.empty(n_feat, dtype=np.float64)
    reg[:n_dense] = 1.0 / c_dense
    reg[n_dense:] = 1.0 / c_prod
    bounds = [
        (0.0, None)
        if (j < n_dense and mono_signs[j] > 0)
        else (None, 0.0)
        if (j < n_dense and mono_signs[j] < 0)
        else (None, None)
        for j in range(n_feat)
    ] + [(None, None)]

    def loss_and_grad(params):
        w, b = params[:-1], params[-1]
        z = x_mat @ w + b
        pos = np.maximum(z, 0.0)
        bce = pos + np.log1p(np.exp(-np.abs(z))) - y_f * z
        loss = float(np.dot(sw, bce) + 0.5 * np.dot(reg, w * w))
        p = _sigm(z)
        diff = sw * (p - y_f)
        grad = np.empty_like(params)
        grad[:-1] = x_mat.T @ diff + reg * w
        grad[-1] = float(diff.sum())
        return loss, grad

    res = minimize(
        loss_and_grad,
        np.zeros(n_feat + 1),
        jac=True,
        method="L-BFGS-B",
        bounds=bounds,
        options={"maxiter": 450},
    )
    return res.x[:-1], float(res.x[-1])


def _concept_tokens(prof: dict, sub_vec: np.ndarray) -> list[str]:
    toks = []
    for f in prof["titles"]:
        toks.append("ti:" + f["term"].replace(" ", "_"))
        toks.append("fam:" + f["family"])
    for f in prof["skills"]:
        toks.append("sk:" + f["term"].replace(" ", "_"))
        if f["status"] == "required":
            toks.append("req:" + f["term"].replace(" ", "_"))
    for idx, val in enumerate(sub_vec):
        if val > 0:
            toks.append(f"sub:{idx}")
    return toks


def _compact_pair_concepts(prof: dict, sub_vec: np.ndarray, sub_head_vec: np.ndarray | None = None) -> list[str]:
    """Compact canonical tags for CV x JD cross-pair interaction features (100% language-invariant)."""
    tags = set()
    for f in prof["titles"][:6]:
        tags.add("ti:" + f["term"].replace(" ", "_"))
        tags.add("fam:" + f["family"])
    # Prioritize required skills on JD or top mentioned skills
    req_sk = [f["term"] for f in prof["skills"] if f["status"] == "required"]
    other_sk = [f["term"] for f in prof["skills"] if f["status"] != "required"]
    for term in (req_sk + other_sk)[:12]:
        tags.add("sk:" + term.replace(" ", "_"))
    vec = sub_head_vec if (sub_head_vec is not None and sub_head_vec.max() > 0) else sub_vec
    for idx, val in enumerate(vec):
        if val >= 0.65:
            tags.add(f"sub:{idx}")
    return sorted(tags)


def _ascii_tech_tokens(text: str) -> list[str]:
    return re.findall(r"(?<![a-zA-Z0-9])[a-zA-Z][a-zA-Z0-9+#.-]{1,}(?![a-zA-Z0-9])", text.casefold())


class BilingualLexicalExtractor:
    """Per-language surface lexical + language-invariant canonical concept & cross-pair features."""

    def __init__(self):
        self.lang_models = {}
        self.concept_tfidf = TfidfVectorizer(
            lowercase=False, token_pattern=r"\S+", min_df=2, sublinear_tf=True
        )
        self.tech_tfidf = TfidfVectorizer(
            lowercase=False, token_pattern=r"\S+", min_df=3, max_features=4000, sublinear_tf=True
        )
        self.pair_interaction_vec = TfidfVectorizer(
            lowercase=False, token_pattern=r"\S+", min_df=10, max_features=2400, sublinear_tf=False
        )

    def fit(self, cv_texts_by_lang: dict, jd_texts_by_lang: dict, jd_concept_docs: list[str], all_en_jds: list[str]):
        for lang in ("en", "vi"):
            jds = jd_texts_by_lang[lang]
            cvs = cv_texts_by_lang[lang]
            if lang == "en":
                word_vec = TfidfVectorizer(
                    ngram_range=(1, 2), min_df=2, max_features=12000, stop_words="english", sublinear_tf=True
                )
                uni_vec = TfidfVectorizer(
                    ngram_range=(1, 1),
                    min_df=2,
                    stop_words="english",
                    token_pattern=r"(?u)\b[A-Za-z][A-Za-z0-9+#.-]{1,}\b",
                )
            else:
                word_vec = TfidfVectorizer(
                    tokenizer=bilingual_tokenize, token_pattern=None, min_df=2, max_features=14000, sublinear_tf=True
                )
                uni_vec = TfidfVectorizer(
                    tokenizer=bilingual_tokenize, token_pattern=None, min_df=2
                )
            char_vec = TfidfVectorizer(
                analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=12000, sublinear_tf=True
            )
            word_vec.fit(jds)
            char_vec.fit(jds)
            uni_vec.fit(jds)
            n_comp = min(48, max(2, word_vec.transform(jds[:5]).shape[1] - 1))
            svd = TruncatedSVD(n_components=n_comp, random_state=42)
            svd.fit(word_vec.transform(list(jds) + list(cvs)))
            bm25 = SimpleBM25([bilingual_tokenize(t) for t in jds])
            self.lang_models[lang] = {
                "word": word_vec,
                "char": char_vec,
                "uni": uni_vec,
                "svd": svd,
                "vocab": uni_vec.vocabulary_,
                "idf": uni_vec.idf_,
                "bm25": bm25,
            }

        self.concept_tfidf.fit(jd_concept_docs)
        vi_tech_vocab = {t for jd in jd_texts_by_lang["vi"] for t in _ascii_tech_tokens(jd)}
        en_tech_docs = [" ".join(t for t in _ascii_tech_tokens(jd) if t in vi_tech_vocab) for jd in all_en_jds]
        vi_tech_docs = [
            " ".join(t for t in _ascii_tech_tokens(jd) if t in vi_tech_vocab) for jd in jd_texts_by_lang["vi"]
        ]
        self.shared_tech_vocab = vi_tech_vocab
        self.tech_tfidf.fit(en_tech_docs + vi_tech_docs)
        return self

    def _idf_recall(self, lang_m: dict, cv_tok_set: set[str], jd_toks: set[str], top_k: int | None = None) -> float:
        vocab, idf = lang_m["vocab"], lang_m["idf"]
        valid = [t for t in jd_toks if t in vocab]
        if not valid:
            return 0.0
        weights = [(float(idf[vocab[t]]), t) for t in valid]
        if top_k is not None:
            weights.sort(reverse=True)
            weights = weights[:top_k]
        num = sum((w * w) for w, t in weights if t in cv_tok_set)
        den = sum((w * w) for w, _ in weights)
        return float(num / den) if den > 0 else 0.0

    def prepare_docs(self, doc_map: dict[str, str], profiles_map: dict[str, dict], side: str) -> dict:
        keys = sorted(doc_map)
        langs = {k: detect_lang(doc_map[k])[0] for k in keys}
        heads = {}
        reqs = {}
        tok_lists = {k: bilingual_tokenize(doc_map[k]) for k in keys}
        tok_sets = {k: set(tok_lists[k]) for k in keys}
        uni_sets = {}
        fam_vecs = {k: bilingual_family_vector(profiles_map[k]) for k in keys}
        sub_full = {k: bilingual_subrole_vector(doc_map[k]) for k in keys}
        sub_head = {}
        yrs = {}
        mgr = {}
        pair_tags = {}
        concept_strs = []

        for k in keys:
            if side == "cv":
                h, _ = extract_bilingual_cv_views(doc_map[k])
                heads[k] = h
                yrs[k] = estimate_cv_years(profiles_map[k])
                mgr[k] = bool(BILINGUAL_CV_MGR_RE.search(doc_map[k]))
                pair_tags[k] = _compact_pair_concepts(profiles_map[k], sub_full[k])
            else:
                h, rq, _ = extract_bilingual_jd_views(doc_map[k])
                heads[k] = h
                reqs[k] = rq
                sub_head[k] = bilingual_subrole_vector(h)
                yrs[k] = estimate_jd_req_years(profiles_map[k]["experience"])
                mgr[k] = bool(BILINGUAL_MGR_HEAD_RE.search(h[:200]))
                pair_tags[k] = _compact_pair_concepts(profiles_map[k], sub_full[k], sub_head[k])
            c_toks = _concept_tokens(profiles_map[k], sub_full[k])
            concept_strs.append(" ".join(c_toks) if c_toks else "_none")

        concept_mat = self.concept_tfidf.transform(concept_strs)
        tech_strs = [
            " ".join(t for t in _ascii_tech_tokens(doc_map[k]) if t in self.shared_tech_vocab) or "_none"
            for k in keys
        ]
        tech_mat = self.tech_tfidf.transform(tech_strs)

        key_idx = {k: i for i, k in enumerate(keys)}
        per_lang_mats = {}
        for lang in ("en", "vi"):
            l_keys = [k for k in keys if langs[k] == lang]
            if not l_keys:
                continue
            lm = self.lang_models[lang]
            analyzer = lm["uni"].build_analyzer()
            for k in l_keys:
                uni_sets[k] = {
                    "full": set(analyzer(doc_map[k])),
                    "head": set(analyzer(heads[k])),
                    "reqs": set(analyzer(reqs[k])) if side == "jd" else set(),
                }
            w_full = lm["word"].transform([doc_map[k] for k in l_keys])
            w_head = lm["word"].transform([heads[k] for k in l_keys])
            w_reqs = lm["word"].transform([reqs[k] for k in l_keys]) if side == "jd" else None
            c_full = lm["char"].transform([doc_map[k] for k in l_keys])
            svd_v = _l2_rows(lm["svd"].transform(w_full))
            per_lang_mats[lang] = {
                "idx": {k: i for i, k in enumerate(l_keys)},
                "w_full": w_full,
                "w_head": w_head,
                "w_reqs": w_reqs,
                "c_full": c_full,
                "svd": svd_v,
            }

        return {
            "keys": keys,
            "key_idx": key_idx,
            "langs": langs,
            "tok_lists": tok_lists,
            "tok_sets": tok_sets,
            "uni_sets": uni_sets,
            "fam": fam_vecs,
            "sub_full": sub_full,
            "sub_head": sub_head,
            "yrs": yrs,
            "mgr": mgr,
            "pair_tags": pair_tags,
            "concept_mat": concept_mat,
            "tech_mat": tech_mat,
            "lang_mats": per_lang_mats,
        }

    def build_pair_interaction_docs(self, pairs: list[dict], cv_prep: dict, jd_prep: dict) -> list[str]:
        docs = []
        c_tags = cv_prep["pair_tags"]
        j_tags = jd_prep["pair_tags"]
        for p in pairs:
            ct = c_tags[p["cv_key"]]
            jt = j_tags[p["jd_key"]]
            if ct and jt:
                docs.append(" ".join(f"{a}|{b}" for a in ct for b in jt))
            else:
                docs.append("_empty_pair")
        return docs


BILINGUAL_MONO_DIRS = (
    # 16 per-regime standardized semantic multi-view features
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    # 10 per-language standardized surface lexical features (0.0 neutral for cross-lingual!)
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    # 2 language-invariant concept + shared tech TF-IDF cosines
    1, 1,
    # 10 canonical skill/title coverage, jaccard, counts
    1, 1, 1, 1, 1, 1, 1, -1, -1, 1,
    # 5 family + subrole alignment
    1, 1, 1, 1, 1,
    # 6 experience + management mismatch
    -1, -1, 1, 1, -1, -1,
    # 3 language regime calibration indicators (same_lang, is_vi_cv, is_vi_jd)
    0, 0, 0,
)


class BilingualOrdinalRankerBundle:
    """Unified bilingual multi-view conditional ordinal ranker (v2):
    - Per-regime train-only semantic z-score alignment + per-language lexical z-score alignment (0.0 neutral cross-lang)
    - Stage 1 P(Fit): Monotone Bilinear LogReg + Monotone HistGBDT
    - Stage 2 P(Good | Fit): Monotone Bilinear LogReg + Language-Invariant Concept-Pair LogReg + HistGBDT
    """

    def __init__(
        self,
        c_dense: float = 0.05,
        c_prod: float = 0.0025,
        c_inter: float = 0.25,
        w_gb: float = 0.55,
        w_cond_gb: float = 0.45,
        w_cond_inter: float = 0.25,
        alpha_gf: float = 0.60,
    ):
        self.c_dense = c_dense
        self.c_prod = c_prod
        self.c_inter = c_inter
        self.w_gb = w_gb
        self.w_cond_gb = w_cond_gb
        self.w_cond_inter = w_cond_inter
        self.alpha_gf = alpha_gf
        self.lexical = BilingualLexicalExtractor()
        self.means = {}
        self.sem_regime_stats = {}
        self.lex_lang_stats = {}

    def _fit_means(self, train_cv_keys, train_jd_keys, cv_langs, jd_langs, views):
        for lang in ("en", "vi"):
            cks = [k for k in train_cv_keys if cv_langs[k] == lang]
            jks = [k for k in train_jd_keys if jd_langs[k] == lang]
            self.means[f"cv_full_{lang}"] = np.mean([views["cv_full"][k] for k in cks], axis=0).astype(np.float32)
            self.means[f"cv_head_{lang}"] = np.mean([views["cv_head"][k] for k in cks], axis=0).astype(np.float32)
            self.means[f"cv_chunk_{lang}"] = np.mean(
                np.vstack([views["cv_chunks"][k] for k in cks]), axis=0
            ).astype(np.float32)
            self.means[f"jd_full_{lang}"] = np.mean([views["jd_full"][k] for k in jks], axis=0).astype(np.float32)
            self.means[f"jd_head_{lang}"] = np.mean([views["jd_head"][k] for k in jks], axis=0).astype(np.float32)
            self.means[f"jd_reqs_{lang}"] = np.mean([views["jd_reqs"][k] for k in jks], axis=0).astype(np.float32)
            self.means[f"jd_chunk_{lang}"] = np.mean(
                np.vstack([views["jd_chunks"][k] for k in jks]), axis=0
            ).astype(np.float32)

    def build_raw_features(
        self,
        pairs: list[dict],
        cv_prep: dict,
        jd_prep: dict,
        cv_profiles: dict,
        jd_profiles: dict,
        views: dict,
    ) -> tuple[np.ndarray, np.ndarray, list[str], np.ndarray, np.ndarray]:
        """Return unstandardized x_raw, Hadamard prod, regime list, raw_bm25, raw_e5_cos."""
        n = len(pairs)
        x_raw = np.empty((n, len(BILINGUAL_MONO_DIRS)), dtype=np.float64)
        prod = np.empty((n, 384 * 3), dtype=np.float32)
        regimes = []
        raw_bm25_out = np.zeros(n, dtype=np.float64)
        raw_e5_out = np.zeros(n, dtype=np.float64)

        cv_uf, cv_uh = {}, {}
        for k in {p["cv_key"] for p in pairs}:
            cl = cv_prep["langs"][k]
            cv_uf[k] = _l2_vec(views["cv_full"][k] - self.means[f"cv_full_{cl}"])
            cv_uh[k] = _l2_vec(views["cv_head"][k] - self.means[f"cv_head_{cl}"])

        jd_vf, jd_vh, jd_vr = {}, {}, {}
        for k in {p["jd_key"] for p in pairs}:
            jl = jd_prep["langs"][k]
            jd_vf[k] = _l2_vec(views["jd_full"][k] - self.means[f"jd_full_{jl}"])
            jd_vh[k] = _l2_vec(views["jd_head"][k] - self.means[f"jd_head_{jl}"])
            jd_vr[k] = _l2_vec(views["jd_reqs"][k] - self.means[f"jd_reqs_{jl}"])

        for row_i, p in enumerate(pairs):
            ck, jk = p["cv_key"], p["jd_key"]
            cl, jl = cv_prep["langs"][ck], jd_prep["langs"][jk]
            reg = f"{cl}_{jl}"
            regimes.append(reg)
            same_lang = cl == jl

            sem = compute_bilingual_semantic_summary(
                views["cv_full"][ck],
                views["cv_head"][ck],
                views["cv_chunks"][ck],
                views["jd_full"][jk],
                views["jd_head"][jk],
                views["jd_reqs"][jk],
                views["jd_chunks"][jk],
                self.means,
                cl,
                jl,
            )
            raw_e5_out[row_i] = float(sem[12])

            if same_lang:
                lm = self.lexical.lang_models[cl]
                c_lm = cv_prep["lang_mats"][cl]
                j_lm = jd_prep["lang_mats"][jl]
                ic = c_lm["idx"][ck]
                ij = j_lm["idx"][jk]

                bm25_raw = lm["bm25"].score(cv_prep["tok_sets"][ck], jd_prep["tok_lists"][jk])
                raw_bm25_out[row_i] = bm25_raw
                bm25_log = math.log1p(max(bm25_raw, 0.0))
                wf_cos = float(c_lm["w_full"][ic].multiply(j_lm["w_full"][ij]).sum())
                wh_cos = float(c_lm["w_head"][ic].multiply(j_lm["w_head"][ij]).sum())
                wr_cos = float(c_lm["w_full"][ic].multiply(j_lm["w_reqs"][ij]).sum())
                ch_cos = float(c_lm["c_full"][ic].multiply(j_lm["c_full"][ij]).sum())
                sv_cos = float(c_lm["svd"][ic] @ j_lm["svd"][ij])

                c_uni = cv_prep["uni_sets"][ck]["full"]
                j_uni = jd_prep["uni_sets"][jk]
                idf_full = self.lexical._idf_recall(lm, c_uni, j_uni["full"])
                idf_head = self.lexical._idf_recall(lm, c_uni, j_uni["head"])
                idf_reqs = self.lexical._idf_recall(lm, c_uni, j_uni["reqs"])
                idf_top12 = self.lexical._idf_recall(lm, c_uni, j_uni["reqs"], top_k=12)
                lex10 = [bm25_log, wf_cos, wh_cos, wr_cos, ch_cos, sv_cos, idf_full, idf_head, idf_reqs, idf_top12]
            else:
                lex10 = [0.0] * 10

            ic_all = cv_prep["key_idx"][ck]
            ij_all = jd_prep["key_idx"][jk]
            concept_cos = float(cv_prep["concept_mat"][ic_all].multiply(jd_prep["concept_mat"][ij_all]).sum())
            tech_cos = float(cv_prep["tech_mat"][ic_all].multiply(jd_prep["tech_mat"][ij_all]).sum())

            c_prof, j_prof = cv_profiles[ck], jd_profiles[jk]
            cmp = bilingual_compare(c_prof, j_prof)
            c_sk = values(c_prof["skills"])
            j_sk = values(j_prof["skills"])
            j_req_sk = values(j_prof["skills"], "required")
            c_ti = values(c_prof["titles"])
            j_ti = values(j_prof["titles"])

            sk_jacc = len(c_sk & j_sk) / len(c_sk | j_sk) if (c_sk and j_sk) else np.nan
            ti_jacc = len(c_ti & j_ti) / len(c_ti | j_ti) if (c_ti and j_ti) else np.nan

            cfam, jfam = cv_prep["fam"][ck], jd_prep["fam"][jk]
            fam_cos = cos_sim(cfam, jfam)
            dom_match = (
                0.0
                if (cfam.max() == 0 or jfam.max() == 0)
                else (1.0 if int(np.argmax(cfam)) == int(np.argmax(jfam)) else -1.0)
            )

            csub = cv_prep["sub_full"][ck]
            jsub_f = jd_prep["sub_full"][jk]
            jsub_h = jd_prep["sub_head"][jk]
            sub_cos_full = cos_sim(csub, jsub_f)
            sub_cos_head = cos_sim(csub, jsub_h)
            cv_has_target_sub = float(csub[int(np.argmax(jsub_h))] > 0) if jsub_h.max() > 0 else 0.5

            gap = cmp["min_stated_years_difference"]
            below_scoped = float(gap is not None and gap < 0)
            yrs_below_scoped = float(max(-gap, 0.0)) if gap is not None else 0.0
            meets_scoped = float(gap is not None and gap >= 0)

            cy, jy = cv_prep["yrs"][ck], jd_prep["yrs"][jk]
            overall_gap = (cy - jy) if (not np.isnan(cy) and not np.isnan(jy)) else np.nan
            overall_shortfall = float(not np.isnan(overall_gap) and overall_gap < -1.0)
            mgmt_mismatch = float(jd_prep["mgr"][jk] and not cv_prep["mgr"][ck])

            x_raw[row_i] = [
                *sem.tolist(),
                *lex10,
                concept_cos,
                tech_cos,
                np.nan if cmp["skill_mention_coverage"] is None else float(cmp["skill_mention_coverage"]),
                np.nan if cmp["required_skill_coverage"] is None else float(cmp["required_skill_coverage"]),
                np.nan if cmp["preferred_skill_coverage"] is None else float(cmp["preferred_skill_coverage"]),
                np.nan if cmp["title_mention_coverage"] is None else float(cmp["title_mention_coverage"]),
                sk_jacc,
                ti_jacc,
                float(math.log1p(len(c_sk & j_sk))),
                float(math.log1p(len(j_req_sk - c_sk))),
                float(math.log1p(len(j_sk - c_sk))),
                float(min(len(c_ti & j_ti), 3)),
                fam_cos,
                dom_match,
                sub_cos_full,
                sub_cos_head,
                cv_has_target_sub,
                below_scoped,
                yrs_below_scoped,
                meets_scoped,
                overall_gap,
                overall_shortfall,
                mgmt_mismatch,
                float(same_lang),
                float(cl == "vi"),
                float(jl == "vi"),
            ]

            prod[row_i, :384] = cv_uf[ck] * jd_vf[jk]
            prod[row_i, 384:768] = cv_uh[ck] * jd_vh[jk]
            prod[row_i, 768:] = cv_uf[ck] * jd_vr[jk]

        return x_raw, prod, regimes, raw_bm25_out, raw_e5_out

    def _fit_regime_alignment(self, x_raw: np.ndarray, regimes: list[str]):
        """Fit train-only per-regime z-score alignment on semantic [0:16] and per-lang lexical [16:26]."""
        reg_arr = np.asarray(regimes)
        global_sem_mu = x_raw[:, :16].mean(axis=0)
        global_sem_sd = np.maximum(x_raw[:, :16].std(axis=0), 1e-6)
        for reg in REGIMES:
            mask = reg_arr == reg
            if np.sum(mask) >= 20:
                self.sem_regime_stats[reg] = (
                    x_raw[mask, :16].mean(axis=0),
                    np.maximum(x_raw[mask, :16].std(axis=0), 1e-6),
                )
            else:
                self.sem_regime_stats[reg] = (global_sem_mu, global_sem_sd)

        for reg in ("en_en", "vi_vi"):
            mask = reg_arr == reg
            self.lex_lang_stats[reg] = (
                x_raw[mask, 16:26].mean(axis=0),
                np.maximum(x_raw[mask, 16:26].std(axis=0), 1e-6),
            )

    def apply_regime_alignment(self, x_raw: np.ndarray, regimes: list[str]) -> np.ndarray:
        x = x_raw.copy()
        reg_arr = np.asarray(regimes)
        for reg in REGIMES:
            mask = reg_arr == reg
            if not np.any(mask):
                continue
            mu, sd = self.sem_regime_stats[reg]
            x[mask, :16] = (x[mask, :16] - mu) / sd
            if reg in self.lex_lang_stats:
                l_mu, l_sd = self.lex_lang_stats[reg]
                x[mask, 16:26] = (x[mask, 16:26] - l_mu) / l_sd
            else:
                # Exact neutral 0.0 expectation for cross-lingual pairs (no NaN tree distortion!)
                x[mask, 16:26] = 0.0
        return x

    def fit(
        self,
        train_pairs: list[dict],
        cv_clean_map: dict[str, str],
        jd_clean_map: dict[str, str],
        cv_profiles: dict[str, dict],
        jd_profiles: dict[str, dict],
        views: dict,
        sample_weight: np.ndarray,
    ):
        tr_cv_keys = sorted({p["cv_key"] for p in train_pairs})
        tr_jd_keys = sorted({p["jd_key"] for p in train_pairs})
        cv_langs = {k: detect_lang(cv_clean_map[k])[0] for k in tr_cv_keys}
        jd_langs = {k: detect_lang(jd_clean_map[k])[0] for k in tr_jd_keys}

        self._fit_means(tr_cv_keys, tr_jd_keys, cv_langs, jd_langs, views)

        cv_by_lang = {lang: [cv_clean_map[k] for k in tr_cv_keys if cv_langs[k] == lang] for lang in ("en", "vi")}
        jd_by_lang = {lang: [jd_clean_map[k] for k in tr_jd_keys if jd_langs[k] == lang] for lang in ("en", "vi")}
        jd_concept_docs = [
            " ".join(_concept_tokens(jd_profiles[k], bilingual_subrole_vector(jd_clean_map[k]))) or "_none"
            for k in tr_jd_keys
        ]
        self.lexical.fit(cv_by_lang, jd_by_lang, jd_concept_docs, jd_by_lang["en"])

        tr_cv_prep = self.lexical.prepare_docs({k: cv_clean_map[k] for k in tr_cv_keys}, cv_profiles, "cv")
        tr_jd_prep = self.lexical.prepare_docs({k: jd_clean_map[k] for k in tr_jd_keys}, jd_profiles, "jd")

        x_raw, prod, regimes, _, _ = self.build_raw_features(
            train_pairs, tr_cv_prep, tr_jd_prep, cv_profiles, jd_profiles, views
        )
        self._fit_regime_alignment(x_raw, regimes)
        x_dense = self.apply_regime_alignment(x_raw, regimes)

        pair_inter_docs = self.lexical.build_pair_interaction_docs(train_pairs, tr_cv_prep, tr_jd_prep)
        x_inter = self.lexical.pair_interaction_vec.fit_transform(pair_inter_docs)

        self.fit_heads(train_pairs, x_dense, prod, x_inter, sample_weight)
        return self

    def fit_heads(
        self,
        train_pairs: list[dict],
        x_dense: np.ndarray,
        prod: np.ndarray,
        x_inter: csr_matrix,
        sample_weight: np.ndarray,
    ):
        self.imp = SimpleImputer(strategy="median", add_indicator=False, keep_empty_features=True)
        self.sc_dense = StandardScaler()
        d_s = self.sc_dense.fit_transform(self.imp.fit_transform(x_dense))

        self.sc_prod = StandardScaler()
        p_s = self.sc_prod.fit_transform(prod)
        x_lin = np.hstack([d_s, p_s])
        n_dense = d_s.shape[1]

        # ---------------- Stage 1: P(y >= Potential Fit) on ALL pairs ----------------
        y_fit = np.array([1 if p["label"] in ("Potential Fit", "Good Fit") else 0 for p in train_pairs])
        self.w_fit, self.b_fit = fit_monotone_logreg(
            x_lin, y_fit, sample_weight, self.c_dense, self.c_prod, n_dense, BILINGUAL_MONO_DIRS
        )
        self.gb_fit = HistGradientBoostingClassifier(
            max_depth=5,
            learning_rate=0.04,
            max_iter=220,
            min_samples_leaf=40,
            l2_regularization=6.0,
            monotonic_cst=BILINGUAL_MONO_DIRS,
            random_state=42,
        ).fit(x_dense, y_fit, sample_weight=sample_weight)

        # Sparse concept-pair interaction + dense classifier for Stage 1 too
        x_sparse_all = hstack([csr_matrix(d_s), x_inter], format="csr")
        self.inter_fit_clf = LogisticRegression(C=self.c_inter, max_iter=600, solver="lbfgs").fit(
            x_sparse_all, y_fit, sample_weight=sample_weight
        )

        # ---------------- Stage 2: Conditional P(y == Good Fit | Fit / Hard Candidate) ----------------
        # Keep all Good Fit (1) + all Potential Fit (0) + hard No Fit (top 35% aligned semantic z-score, weight * 0.35)
        cond_mask = []
        cond_weights = []
        cond_y = []
        for i, p in enumerate(train_pairs):
            lab = p["label"]
            if lab == "Good Fit":
                cond_mask.append(i)
                cond_y.append(1)
                cond_weights.append(sample_weight[i] * 1.15)
            elif lab == "Potential Fit":
                cond_mask.append(i)
                cond_y.append(0)
                cond_weights.append(sample_weight[i] * 1.25)  # Focus sharply on beating Potential Fit inversions!
            elif x_dense[i, 0] > 0.35:  # Hard No Fit with above-mean centered semantic cosine
                cond_mask.append(i)
                cond_y.append(0)
                cond_weights.append(sample_weight[i] * 0.35)

        c_idx = np.asarray(cond_mask, dtype=np.int64)
        yc = np.asarray(cond_y, dtype=np.int32)
        swc = np.asarray(cond_weights, dtype=np.float64)

        self.w_cond, self.b_cond = fit_monotone_logreg(
            x_lin[c_idx], yc, swc, self.c_dense, self.c_prod, n_dense, BILINGUAL_MONO_DIRS
        )
        # Unconstrained-depth interaction GBDT for fine Good Fit vs Potential Fit separation
        # Keep monotone constraints on core semantic/experience features so no spurious reversals occur
        self.gb_cond = HistGradientBoostingClassifier(
            max_depth=5,
            learning_rate=0.04,
            max_iter=220,
            min_samples_leaf=30,
            l2_regularization=5.0,
            monotonic_cst=BILINGUAL_MONO_DIRS,
            random_state=43,
        ).fit(x_dense[c_idx], yc, sample_weight=swc)

        self.inter_cond_clf = LogisticRegression(C=self.c_inter, max_iter=600, solver="lbfgs").fit(
            x_sparse_all[c_idx], yc, sample_weight=swc
        )
        return self

    def predict_from_matrices(
        self, x_dense: np.ndarray, prod: np.ndarray, x_inter: csr_matrix
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        d_s = self.sc_dense.transform(self.imp.transform(x_dense))
        p_s = self.sc_prod.transform(prod)
        x_lin = np.hstack([d_s, p_s])
        x_sparse = hstack([csr_matrix(d_s), x_inter], format="csr")

        # Stage 1: P(y >= Potential Fit)
        l_fit = _sigm(x_lin @ self.w_fit + self.b_fit)
        g_fit = self.gb_fit.predict_proba(x_dense)[:, 1]
        i_fit = self.inter_fit_clf.predict_proba(x_sparse)[:, 1]
        w_lin_fit = max(0.0, 1.0 - self.w_gb - 0.5 * self.w_cond_inter)
        w_int_fit = 1.0 - self.w_gb - w_lin_fit
        p_fit = w_lin_fit * l_fit + self.w_gb * g_fit + w_int_fit * i_fit

        # Stage 2: P(y == Good Fit | y >= Potential Fit)
        l_cond = _sigm(x_lin @ self.w_cond + self.b_cond)
        g_cond = self.gb_cond.predict_proba(x_dense)[:, 1]
        i_cond = self.inter_cond_clf.predict_proba(x_sparse)[:, 1]
        w_lin_c = max(0.0, 1.0 - self.w_cond_gb - self.w_cond_inter)
        p_good_cond = w_lin_c * l_cond + self.w_cond_gb * g_cond + self.w_cond_inter * i_cond

        # Exact chain rule of ordinal probability (guaranteed valid simplex!)
        p_good = np.clip(p_fit * p_good_cond, 0.0, 1.0)
        p_pot = np.clip(p_fit - p_good, 0.0, 1.0)
        p_no = np.clip(1.0 - p_fit, 0.0, 1.0)
        score = self.alpha_gf * p_good + (1.0 - self.alpha_gf) * p_fit
        return score, p_good, p_pot, p_no

    def predict_from_prepared(
        self,
        pairs: list[dict],
        cv_prep: dict,
        jd_prep: dict,
        cv_profiles: dict,
        jd_profiles: dict,
        views: dict,
    ):
        x_raw, prod, regimes, raw_bm25, raw_e5 = self.build_raw_features(
            pairs, cv_prep, jd_prep, cv_profiles, jd_profiles, views
        )
        x_dense = self.apply_regime_alignment(x_raw, regimes)
        inter_docs = self.lexical.build_pair_interaction_docs(pairs, cv_prep, jd_prep)
        x_inter = self.lexical.pair_interaction_vec.transform(inter_docs)
        score, p_good, p_pot, p_no = self.predict_from_matrices(x_dense, prod, x_inter)
        return score, p_good, p_pot, p_no, x_raw, x_dense, raw_bm25, raw_e5


class BilingualProductionRanker:
    """Production serving wrapper for BilingualOrdinalRankerBundle with LRU catalog caching & SHA-256 verification."""

    def __init__(
        self,
        artifact_path: Path | str | None = None,
        expected_sha256: str | None = None,
        e5_model_dir: Path | str | None = None,
    ):
        custom_path = artifact_path or os.getenv("BILINGUAL_MODEL_PATH")
        apath = Path(custom_path) if custom_path else DEFAULT_BILINGUAL_ARTIFACT
        raw_bytes = apath.read_bytes()
        digest = hashlib.sha256(raw_bytes).hexdigest()
        expected = expected_sha256 or os.getenv("BILINGUAL_MODEL_SHA256") or (
            BILINGUAL_MODEL_SHA256 if not custom_path else None
        )
        if expected and digest != expected:
            raise ValueError(f"Unexpected bilingual model checksum: {digest} != {expected}")
        payload = joblib.load(apath)
        self.model: BilingualOrdinalRankerBundle = payload["model"]
        self.artifact_sha256 = digest
        self.encoder = E5OnnxEncoder(e5_model_dir)
        self._lock = threading.Lock()
        self._jd_item_cache: dict[str, dict] = {}
        self._catalog_cache_key: tuple | None = None
        self._catalog_cache_val: tuple | None = None

    def prepare_catalog(self, documents: tuple[tuple[str, str], ...]):
        with self._lock:
            if self._catalog_cache_key == documents and self._catalog_cache_val is not None:
                return self._catalog_cache_val

            jd_clean = {}
            doc_hashes = {}
            missing_hashes = []
            missing_texts = {}
            for k, txt in documents:
                ct = clean_jd_text(txt)
                jd_clean[k] = ct
                dh = hashlib.sha1(ct.encode("utf-8")).hexdigest()
                doc_hashes[k] = dh
                if dh not in self._jd_item_cache and dh not in missing_texts:
                    missing_hashes.append(dh)
                    missing_texts[dh] = ct

            # Incrementally encode ONLY newly added/modified JDs!
            if missing_hashes:
                heads, reqs, chunks_flat, offsets = [], [], [], [0]
                profs = {}
                for dh in missing_hashes:
                    ct = missing_texts[dh]
                    profs[dh] = bilingual_profile(ct, "jd")
                    h, rq, chs = extract_bilingual_jd_views(ct)
                    chs = chs[:8]
                    heads.append(h)
                    reqs.append(rq)
                    chunks_flat.extend(chs)
                    offsets.append(len(chunks_flat))

                jf = self.encoder.encode_prefixed(
                    ["passage: " + " ".join(missing_texts[dh].split()) for dh in missing_hashes],
                    max_length=384,
                    batch_size=32,
                )
                jh = self.encoder.encode_prefixed(["passage: " + h for h in heads], max_length=144, batch_size=64)
                jr = self.encoder.encode_prefixed(["passage: " + rq for rq in reqs], max_length=256, batch_size=48)
                jc = self.encoder.encode_prefixed(
                    ["passage: " + c for c in chunks_flat], max_length=96, batch_size=64
                )

                for i, dh in enumerate(missing_hashes):
                    self._jd_item_cache[dh] = {
                        "profile": profs[dh],
                        "full": jf[i],
                        "head": jh[i],
                        "reqs": jr[i],
                        "chunks": jc[offsets[i] : offsets[i + 1]],
                    }

            jids = sorted(jd_clean)
            jd_profiles = {k: self._jd_item_cache[doc_hashes[k]]["profile"] for k in jids}
            jd_prep = self.model.lexical.prepare_docs(jd_clean, jd_profiles, "jd")
            jd_views = {
                "jd_full": {k: self._jd_item_cache[doc_hashes[k]]["full"] for k in jids},
                "jd_head": {k: self._jd_item_cache[doc_hashes[k]]["head"] for k in jids},
                "jd_reqs": {k: self._jd_item_cache[doc_hashes[k]]["reqs"] for k in jids},
                "jd_chunks": {k: self._jd_item_cache[doc_hashes[k]]["chunks"] for k in jids},
            }
            self._catalog_cache_key = documents
            self._catalog_cache_val = (jids, jd_clean, jd_profiles, jd_prep, jd_views)
            return self._catalog_cache_val

    def rank(self, text: str, postings: list[dict], *, candidate_name: str | None = None) -> list[dict]:
        if not postings:
            return []
        cv_clean = clean_cv_text(text, candidate_name=candidate_name)
        if not cv_clean.strip():
            raise ValueError("CV contains no scorable text after filtering")

        entries = {p.get("id") or p["title"]: p for p in postings}
        if len(entries) != len(postings):
            raise ValueError("Duplicate posting IDs")

        documents = tuple(
            sorted(
                (key, "\n".join([p["title"], p["description"], p["requirements"]]))
                for key, p in entries.items()
            )
        )
        jids, _, jd_profiles, jd_prep, jd_views = self.prepare_catalog(documents)

        cv_key = "cv"
        cv_map = {cv_key: cv_clean}
        cv_profiles = {cv_key: bilingual_profile(cv_clean, "cv")}
        cv_prep = self.model.lexical.prepare_docs(cv_map, cv_profiles, "cv")

        ch, c_chs = extract_bilingual_cv_views(cv_clean)
        c_chs = c_chs[:8]
        cf_vec = self.encoder.encode_prefixed(
            ["query: " + " ".join(cv_clean.split())], max_length=384, batch_size=1
        )[0]
        short_vecs = self.encoder.encode_prefixed(
            ["query: " + ch, *("query: " + c for c in c_chs)], max_length=144, batch_size=16
        )
        ch_vec = short_vecs[0]
        cc_mat = short_vecs[1:]

        views = {
            "cv_full": {cv_key: cf_vec},
            "cv_head": {cv_key: ch_vec},
            "cv_chunks": {cv_key: cc_mat},
            **jd_views,
        }
        pairs = [{"cv_key": cv_key, "jd_key": jk} for jk in jids]
        scores, pgf, ppf, pnf, x_raw, _, raw_bm25, raw_e5 = self.model.predict_from_prepared(
            pairs, cv_prep, jd_prep, cv_profiles, jd_profiles, views
        )

        cv_skills = values(cv_profiles[cv_key]["skills"])
        cv_titles = values(cv_profiles[cv_key]["titles"])
        cv_lang = cv_prep["langs"][cv_key]
        cv_fam_vec = cv_prep["fam"][cv_key]
        cv_family = FAMILIES[int(np.argmax(cv_fam_vec))] if float(cv_fam_vec.max()) > 0 else None
        cy = cv_prep["yrs"][cv_key]
        alpha_gf = float(self.model.alpha_gf)

        result = []
        for idx, (jk, sc, g, p, n) in enumerate(zip(jids, scores, pgf, ppf, pnf, strict=True)):
            all_jd_skills = values(jd_profiles[jk]["skills"])
            req_skills = values(jd_profiles[jk]["skills"], "required")
            pref_skills = values(jd_profiles[jk]["skills"], "preferred")
            jd_titles = values(jd_profiles[jk]["titles"])
            match_pool = req_skills if req_skills else all_jd_skills
            jd_lang = jd_prep["langs"][jk]
            jd_fam_vec = jd_prep["fam"][jk]
            jd_family = FAMILIES[int(np.argmax(jd_fam_vec))] if float(jd_fam_vec.max()) > 0 else None
            jy = jd_prep["yrs"][jk]
            p_fit = float(np.clip(g + p, 0.0, 1.0))
            p_good_given_fit = float(g / p_fit) if p_fit > 1e-9 else 0.0

            result.append(
                dict(
                    title=entries[jk]["title"],
                    job_id=entries[jk].get("id"),
                    good_fit_score=float(sc),
                    p_good_fit=float(g),
                    p_potential_fit=float(p),
                    p_no_fit=float(n),
                    bm25=float(raw_bm25[idx]),
                    minilm_cosine=float(raw_e5[idx]),
                    required_matched=sorted(match_pool & cv_skills),
                    required_missing=sorted(req_skills - cv_skills),
                    score_breakdown=dict(
                        alpha_gf=round(alpha_gf, 4),
                        p_fit=p_fit,
                        p_good_given_fit=p_good_given_fit,
                        cv_lang=cv_lang,
                        jd_lang=jd_lang,
                        same_language=bool(cv_lang == jd_lang),
                        e5_full_cosine=float(raw_e5[idx]),
                        e5_reqs_cosine=float(x_raw[idx, 14]),
                        e5_chunk_coverage=float(x_raw[idx, 15]),
                        centered_full_cosine=float(x_raw[idx, 0]),
                        centered_reqs_cosine=float(x_raw[idx, 2]),
                        bm25=float(raw_bm25[idx]),
                        concept_cosine=float(x_raw[idx, 26]),
                        shared_tech_cosine=float(x_raw[idx, 27]),
                        cv_family=cv_family,
                        jd_family=jd_family,
                        family_same=bool(cv_family and jd_family and cv_family == jd_family),
                        family_cosine=float(x_raw[idx, 38]),
                        subrole_cosine=float(x_raw[idx, 40]),
                        matched_titles=sorted(cv_titles & jd_titles),
                        jd_titles=sorted(jd_titles),
                        all_matched_skills=sorted(all_jd_skills & cv_skills),
                        preferred_matched=sorted(pref_skills & cv_skills),
                        jd_skill_count=len(all_jd_skills),
                        cv_years=None if np.isnan(cy) else float(cy),
                        jd_req_years=None if np.isnan(jy) else float(jy),
                        meets_experience=None if (np.isnan(cy) or np.isnan(jy)) else bool(cy >= jy),
                        management_mismatch=bool(x_raw[idx, 48] > 0.5),
                    ),
                )
            )
        return sorted(result, key=lambda r: (-r["good_fit_score"], r["job_id"] or r["title"]))
