"""Generalizable multi-view semantic, lexical, domain and ordinal ranking pipeline."""

from collections import Counter
import re

import numpy as np
from scipy.optimize import minimize
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from matching_features import compare, values

FAMILIES = (
    "accounting_finance",
    "software_data",
    "engineering_trades",
    "business_operations",
    "sales_service",
    "administration",
)

REQ_CUE = re.compile(
    r"\b(?:require\w*|qualif\w*|skill\w*|experience|must|proficien\w*|years?|yrs?|"
    r"knowledge|bachelor\w*|master\w*|degree|stack|technolog\w*|responsibilit\w*|duties|essential|preferred)\b",
    re.I,
)
BOILERPLATE_CUE = re.compile(
    r"\b(?:equal opportunity|affirmative action|race, color|sexual orientation|veteran status|"
    r"disability|401\(?k\)?|dental|vision insurance|paid time off|drug-free|background check|"
    r"click apply|apply now|recruiting agency)\b",
    re.I,
)
ROLE_LINE_CUE = re.compile(r"(?:job\s*title|position|role)\s*[:\-]\s*([^\n|;]{3,100})", re.I)

SUBROLES = {
    "swe_app": re.compile(
        r"\b(?:software engineer\w*|software develop\w*|application software|applications? develop\w*|"
        r"backend|front[\s-]?end|full[\s-]?stack|web develop\w*|\.net|vb\.net|asp\.net|c#|c\+\+|"
        r"java\b|spring boot|django|node\.?js|react|typescript|sdlc)\b",
        re.I,
    ),
    "cloud_devops": re.compile(
        r"\b(?:cloud engineer\w*|devops|site reliability|\bsre\b|\baws\b|amazon web services|"
        r"\bazure\b|\bgcp\b|google cloud|kubernetes|\bk8s\b|docker|terraform|ansible|ci/cd)\b",
        re.I,
    ),
    "data_bi": re.compile(
        r"\b(?:data analyst\w*|business intelligence|\bbi analyst\w*|analytics engineer\w*|"
        r"reporting analyst\w*|power\s*bi|tableau|data model\w*|data warehous\w*|\betl\b|\bdbt\b)\b",
        re.I,
    ),
    "data_sci": re.compile(
        r"\b(?:data scientist\w*|machine learning|deep learning|artificial intelligence|"
        r"causal inference|predictive model\w*|natural language processing|\bnlp\b)\b",
        re.I,
    ),
    "crm_erp": re.compile(
        r"\b(?:salesforce|apex|visualforce|servicenow|workday|\bsap\b|sap erp|\berp\b|"
        r"\bjde\b|jd edwards|netsuite|peoplesoft|dynamics 365)\b",
        re.I,
    ),
    "hw_elec": re.compile(
        r"\b(?:electrical|electronic\w*|fpga|verilog|vhdl|\bplc\b|scada|\bhmi\b|"
        r"circuit|pcb|wiring|conveyor|preventive maintenance|nec\b|nfpa)\b",
        re.I,
    ),
    "acct_fin": re.compile(
        r"\b(?:accountant\w*|accounting|bookkeep\w*|general ledger|journal entr\w*|"
        r"bank reconciliation|month[\s-]end close|\bgaap\b|\bcpa\b|tax return\w*|auditor|auditing|controller)\b",
        re.I,
    ),
    "biz_pm": re.compile(
        r"\b(?:business analyst\w*|business systems analyst|project manager\w*|program manager\w*|"
        r"product manager\w*|project coordinator|requirements gathering|user acceptance testing|\buat\b|scrum master)\b",
        re.I,
    ),
    "sales_ops_cs": re.compile(
        r"\b(?:sales representative|sales associate|account executive|customer service|"
        r"warehouse|inventory management|demand planning|supply chain|administrative assistant|office manager)\b",
        re.I,
    ),
}

MGR_HEAD_RE = re.compile(
    r"\b(?:manager|director|vice president|\bvp\b|head of|supervisor|foreman|chief|controller)\b",
    re.I,
)
CV_MGR_EVIDENCE_RE = re.compile(
    r"\b(?:software engineering manager|engineering manager|development manager|project manager|"
    r"operations manager|accounting manager|sales manager|store manager|office manager|construction manager|"
    r"supervisor|foreman|director|led a team|managed a team|managing \d+|supervising \d+|"
    r"team of \d+|direct reports)\b",
    re.I,
)

PURE_MATCH_COLS = list(range(0, 38)) + [40, 41, 43]

MONO_DIRS = (
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    1,
    1, 1, 1, 1, 1,
    1, 1, 1, 1,
    1, 1, 1, 1,
    1, 1,
    1,
    -1, -1,
    1,
    1, 1,
    1, 1, 1,
    -1, -1,
    1,
    0,
    -1,
    -1,
    1, 1, 1,
)


def _sigm(z):
    return np.where(z >= 0, 1.0 / (1.0 + np.exp(-z)), np.exp(z) / (1.0 + np.exp(z)))


def fit_monotone_logreg(x_mat, y, sample_weight, c_dense, c_prod, n_dense, mono_signs):
    n_feat = x_mat.shape[1]
    sw = sample_weight.astype(np.float64)
    y_f = y.astype(np.float64)
    reg = np.empty(n_feat, dtype=np.float64)
    reg[:n_dense] = 1.0 / c_dense
    reg[n_dense:] = 1.0 / c_prod
    bounds = [
        (0.0, None) if (j < n_dense and mono_signs[j] > 0)
        else (None, 0.0) if (j < n_dense and mono_signs[j] < 0)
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
        loss_and_grad, np.zeros(n_feat + 1), jac=True, method="L-BFGS-B", bounds=bounds, options={"maxiter": 400}
    )
    return res.x[:-1], float(res.x[-1])


def split_clauses(text):
    text = re.sub(
        r"(Summary|Experience|Skills|Qualifications|Requirements|Responsibilities|Education)(?=[A-Z])",
        r"\1\n",
        text,
    )
    raw = re.split(r"[\n•;]+|(?<=[.!?])\s+(?=[A-Z0-9])", text)
    return [" ".join(s.split()) for s in raw if len(s.split()) >= 3]


def extract_jd_views(raw_jd):
    norm = " ".join(raw_jd.split())
    role_matches = ROLE_LINE_CUE.findall(raw_jd)
    clauses = split_clauses(raw_jd)
    clean_clauses = [c for c in clauses if not BOILERPLATE_CUE.search(c)] or clauses or [norm[:500]]
    head_parts = [" ".join(m.split()) for m in role_matches[:2]] + clean_clauses[:2]
    head = " . ".join(head_parts)[:420] or norm[:350]
    req_clauses = [c for c in clean_clauses if REQ_CUE.search(c)]
    reqs = " . ".join(req_clauses)[:1600] if req_clauses else " . ".join(clean_clauses)[:1600]
    words = " . ".join(clean_clauses).split()
    chunks = []
    for start in range(0, min(len(words), 380), 38):
        piece = " ".join(words[start : start + 50])
        if len(piece.split()) >= 5:
            chunks.append(piece)
        if start + 50 >= len(words):
            break
    return head, reqs, (chunks[:10] or [norm[:400]])


def extract_cv_views(filtered_cv):
    norm = " ".join(filtered_cv.split())
    clauses = split_clauses(filtered_cv) or [norm[:500]]
    head = " . ".join(clauses[:3])[:450] or norm[:400]
    words = " . ".join(clauses).split()
    chunks = []
    for start in range(0, min(len(words), 380), 38):
        piece = " ".join(words[start : start + 50])
        if len(piece.split()) >= 5:
            chunks.append(piece)
        if start + 50 >= len(words):
            break
    return head, (chunks[:10] or [norm[:400]])


def batch_encode_short(texts_dict, runtime, max_tokens=160, batch_size=64):
    tokenizer, session, (special_cls, special_sep, special_pad) = runtime
    items = []
    for key, value in texts_dict.items():
        ids = tokenizer.encode(value, add_special_tokens=False).ids[:max_tokens] or [special_pad]
        items.append((key, [special_cls, *ids, special_sep]))
    items.sort(key=lambda x: len(x[1]))

    vectors = {}
    input_names = [i.name for i in session.get_inputs()]
    for start in range(0, len(items), batch_size):
        batch = items[start : start + batch_size]
        max_len = len(batch[-1][1])
        tokens = np.full((len(batch), max_len), special_pad, dtype=np.int64)
        masks = np.zeros_like(tokens)
        for i, (_, ids) in enumerate(batch):
            tokens[i, : len(ids)] = ids
            masks[i, : len(ids)] = 1
        feed = {"input_ids": tokens, "attention_mask": masks, "token_type_ids": np.zeros_like(tokens)}
        hidden = session.run(None, {name: feed[name] for name in input_names})[0]
        for (key, ids), states in zip(batch, hidden, strict=True):
            vec = states[: len(ids)].mean(axis=0).astype(np.float32)
            norm = np.linalg.norm(vec)
            vectors[key] = vec / (norm if norm > 0 else 1.0)
    return vectors


def compute_semantic_summary(cv_h, cv_chs, jd_h, jd_r, jd_chs):
    cv_mean = cv_chs.mean(axis=0)
    cv_mean = cv_mean / max(float(np.linalg.norm(cv_mean)), 1e-8)
    sim_grid = jd_chs @ cv_chs.T
    jd_max = sim_grid.max(axis=1)
    cv_max = sim_grid.max(axis=0)
    return np.array(
        [
            float(cv_h @ jd_h),
            float(cv_mean @ jd_h),
            float(cv_mean @ jd_r),
            float(cv_h @ jd_r),
            float(jd_max.mean()),
            float(np.percentile(jd_max, 25)),
            float(cv_max.mean()),
            float(sim_grid.max()),
        ],
        dtype=np.float32,
    )


def subrole_vector(text):
    return np.log1p(np.array([len(rx.findall(text)) for rx in SUBROLES.values()], dtype=np.float32))


def family_vector(prof):
    counts = Counter()
    for f in prof["titles"]:
        counts[f["family"]] += 2.0
    for f in prof["skills"]:
        counts[f["family"]] += 1.0
    return np.array([counts[fam] for fam in FAMILIES], dtype=np.float32)


def cos_sim(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float((a @ b) / (na * nb)) if (na > 0 and nb > 0) else 0.0


def estimate_cv_years(prof):
    exps = prof["experience"]
    if not exps:
        return np.nan
    role_years = [f["years"] for f in exps if f.get("role")]
    best = max(f["years"] for f in exps)
    if len(role_years) > 1:
        best = max(best, min(sum(role_years), 25.0))
    return float(best)


def estimate_jd_req_years(jd_exps):
    req = [f["years"] for f in jd_exps if f["status"] != "preferred"]
    return float(max(req)) if req else np.nan


class LexicalFeatureExtractor:
    def __init__(self):
        self.word_tfidf = TfidfVectorizer(
            ngram_range=(1, 2), min_df=2, max_features=12000, stop_words="english", sublinear_tf=True
        )
        self.char_tfidf = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=12000, sublinear_tf=True
        )
        self.uni_tfidf = TfidfVectorizer(
            ngram_range=(1, 1), min_df=2, stop_words="english", token_pattern=r"(?u)\b[A-Za-z][A-Za-z0-9+#.-]{1,}\b"
        )
        self.svd = TruncatedSVD(n_components=48, random_state=42)

    def fit(self, train_cv_clean, train_jd_raw):
        self.word_tfidf.fit(train_jd_raw)
        self.char_tfidf.fit(train_jd_raw)
        self.uni_tfidf.fit(train_jd_raw)
        self.svd.fit(self.word_tfidf.transform(list(train_jd_raw) + list(train_cv_clean)))
        self.vocab = self.uni_tfidf.vocabulary_
        self.idf = self.uni_tfidf.idf_
        return self

    def idf_recall(self, analyzer, cv_tokens_set, jd_text, top_k=None):
        toks = [t for t in set(analyzer(jd_text)) if t in self.vocab]
        if not toks:
            return 0.0
        weights = [(self.idf[self.vocab[t]], t) for t in toks]
        if top_k is not None:
            weights.sort(reverse=True)
            weights = weights[:top_k]
        num = sum((w * w) for w, t in weights if t in cv_tokens_set)
        den = sum((w * w) for w, _ in weights)
        return float(num / den) if den > 0 else 0.0

    def build_pure_match(self, rows, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup):
        analyzer = self.uni_tfidf.build_analyzer()
        cv_ids = sorted({r["cv_id"] for r in rows})
        jd_ids = sorted({r["jd_id"] for r in rows})
        ci = {k: i for i, k in enumerate(cv_ids)}
        ji = {k: i for i, k in enumerate(jd_ids)}

        cv_clean = [cv_clean_map[k] for k in cv_ids]
        jd_raw = [jd_raw_map[k] for k in jd_ids]
        cv_heads = [extract_cv_views(cv_clean_map[k])[0] for k in cv_ids]
        jd_views = [extract_jd_views(jd_raw_map[k]) for k in jd_ids]
        jd_heads = [v[0] for v in jd_views]
        jd_reqs = [v[1] for v in jd_views]

        w_cv = self.word_tfidf.transform(cv_clean)
        w_jd = self.word_tfidf.transform(jd_raw)
        w_cv_h = self.word_tfidf.transform(cv_heads)
        w_jd_h = self.word_tfidf.transform(jd_heads)
        w_jd_r = self.word_tfidf.transform(jd_reqs)

        c_cv = self.char_tfidf.transform(cv_clean)
        c_jd = self.char_tfidf.transform(jd_raw)

        svd_cv = self.svd.transform(w_cv)
        svd_jd = self.svd.transform(w_jd)
        svd_cv /= np.maximum(np.linalg.norm(svd_cv, axis=1, keepdims=True), 1e-8)
        svd_jd /= np.maximum(np.linalg.norm(svd_jd, axis=1, keepdims=True), 1e-8)

        cv_tok_sets = [set(analyzer(t)) for t in cv_clean]
        cv_fam = [family_vector(cv_profiles[k]) for k in cv_ids]
        jd_fam = [family_vector(jd_profiles[k]) for k in jd_ids]
        cv_sub = [subrole_vector(t) for t in cv_clean]
        jd_sub_full = [subrole_vector(t) for t in jd_raw]
        jd_sub_head = [subrole_vector(h) for h in jd_heads]
        cv_yrs = [estimate_cv_years(cv_profiles[k]) for k in cv_ids]
        jd_yrs = [estimate_jd_req_years(jd_profiles[k]["experience"]) for k in jd_ids]
        cv_mgr = [bool(CV_MGR_EVIDENCE_RE.search(t)) for t in cv_clean]
        jd_mgr = [bool(MGR_HEAD_RE.search(h[:180])) for h in jd_heads]

        out = []
        for r in rows:
            cid, jid = r["cv_id"], r["jd_id"]
            ic, ij = ci[cid], ji[jid]
            sem = sem_lookup[f"{cid}|{jid}"]
            c_prof, j_prof = cv_profiles[cid], jd_profiles[jid]
            cmp = compare(c_prof, j_prof)

            wf_cos = float(w_cv[ic].multiply(w_jd[ij]).sum())
            wh_cos = float(w_cv_h[ic].multiply(w_jd_h[ij]).sum())
            wr_cos = float(w_cv[ic].multiply(w_jd_r[ij]).sum())
            ch_cos = float(c_cv[ic].multiply(c_jd[ij]).sum())
            sv_cos = float(svd_cv[ic] @ svd_jd[ij])

            idf_full = self.idf_recall(analyzer, cv_tok_sets[ic], jd_raw[ij])
            idf_head = self.idf_recall(analyzer, cv_tok_sets[ic], jd_heads[ij])
            idf_reqs = self.idf_recall(analyzer, cv_tok_sets[ic], jd_reqs[ij])
            idf_top12 = self.idf_recall(analyzer, cv_tok_sets[ic], jd_reqs[ij], top_k=12)

            c_sk = values(c_prof["skills"])
            j_sk = values(j_prof["skills"])
            j_req_sk = values(j_prof["skills"], "required")
            c_ti = values(c_prof["titles"])
            j_ti = values(j_prof["titles"])

            sk_jacc = len(c_sk & j_sk) / len(c_sk | j_sk) if (c_sk and j_sk) else np.nan
            ti_jacc = len(c_ti & j_ti) / len(c_ti | j_ti) if (c_ti and j_ti) else np.nan
            fam_cos = cos_sim(cv_fam[ic], jd_fam[ij])
            dom_match = (
                0.0
                if (cv_fam[ic].max() == 0 or jd_fam[ij].max() == 0)
                else (1.0 if int(np.argmax(cv_fam[ic])) == int(np.argmax(jd_fam[ij])) else -1.0)
            )
            sub_cos_full = cos_sim(cv_sub[ic], jd_sub_full[ij])
            sub_cos_head = cos_sim(cv_sub[ic], jd_sub_head[ij])
            cv_has_target_sub = (
                float(cv_sub[ic][int(np.argmax(jd_sub_head[ij]))] > 0) if jd_sub_head[ij].max() > 0 else 0.5
            )

            gap = cmp["min_stated_years_difference"]
            below_scoped = float(gap is not None and gap < 0)
            yrs_below_scoped = float(max(-gap, 0.0)) if gap is not None else 0.0
            meets_scoped = float(gap is not None and gap >= 0)

            cy, jy = cv_yrs[ic], jd_yrs[ij]
            overall_gap = (cy - jy) if (not np.isnan(cy) and not np.isnan(jy)) else np.nan
            overall_shortfall = float(not np.isnan(overall_gap) and overall_gap < -1.0)
            mgmt_mismatch = float(jd_mgr[ij] and not cv_mgr[ic])

            full_46 = [
                float(r["embedding"]),
                float(sem[0]),
                float(sem[1]),
                float(sem[2]),
                float(sem[3]),
                float(sem[4]),
                float(sem[5]),
                float(sem[6]),
                float(sem[7]),
                float(sem[0] * sem[2]),
                float(r["bm25"]),
                wf_cos,
                wh_cos,
                wr_cos,
                ch_cos,
                sv_cos,
                idf_full,
                idf_head,
                idf_reqs,
                idf_top12,
                np.nan if cmp["skill_mention_coverage"] is None else float(cmp["skill_mention_coverage"]),
                np.nan if cmp["required_skill_coverage"] is None else float(cmp["required_skill_coverage"]),
                np.nan if cmp["preferred_skill_coverage"] is None else float(cmp["preferred_skill_coverage"]),
                np.nan if cmp["title_mention_coverage"] is None else float(cmp["title_mention_coverage"]),
                sk_jacc,
                ti_jacc,
                float(np.log1p(len(c_sk & j_sk))),
                float(np.log1p(len(j_req_sk - c_sk))),
                float(np.log1p(len(j_sk - c_sk))),
                float(min(len(c_ti & j_ti), 3)),
                fam_cos,
                dom_match,
                sub_cos_full,
                sub_cos_head,
                cv_has_target_sub,
                below_scoped,
                yrs_below_scoped,
                meets_scoped,
                cy,
                jy,
                overall_gap,
                overall_shortfall,
                0.0,
                mgmt_mismatch,
                0.0,
                0.0,
            ]
            out.append([full_46[idx] for idx in PURE_MATCH_COLS])
        return np.asarray(out, dtype=np.float64)


class OrdinalMultiViewBundle:
    """Monotonic 44 pure-match + centered multi-view bilinear ordinal ranker (c_dense=0.04, c_prod=0.003, w_gb=0.45)."""

    def __init__(self, c_dense=0.04, c_prod=0.003, w_gb=0.45, alpha_gf=0.55):
        self.c_dense = c_dense
        self.c_prod = c_prod
        self.w_gb = w_gb
        self.alpha_gf = alpha_gf
        self.lexical = LexicalFeatureExtractor()

    def _centered_blocks(self, rows, x41, cv_full, jd_full, cv_head, jd_head, jd_reqs):
        uf = np.stack([cv_full[r["cv_id"]] - self.uf_m for r in rows])
        vf = np.stack([jd_full[r["jd_id"]] - self.vf_m for r in rows])
        uh = np.stack([cv_head[r["cv_id"]] - self.uh_m for r in rows])
        vh = np.stack([jd_head[r["jd_id"]] - self.vh_m for r in rows])
        vr = np.stack([jd_reqs[r["jd_id"]] - self.vr_m for r in rows])
        for arr in (uf, vf, uh, vh, vr):
            arr /= np.maximum(np.linalg.norm(arr, axis=1, keepdims=True), 1e-8)
        c_cos = np.column_stack([np.sum(uf * vf, axis=1), np.sum(uh * vh, axis=1), np.sum(uf * vr, axis=1)])
        prod = np.hstack([uf * vf, uh * vh, uf * vr])
        x44 = np.hstack([x41, c_cos])
        x44[:, 10] = np.log1p(np.maximum(x44[:, 10], 0.0))
        return x44, prod

    def fit(self, tr_rows, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup,
            cv_full, jd_full, cv_head, jd_head, jd_reqs, sample_weight):
        tr_cvs = sorted({r["cv_id"] for r in tr_rows})
        tr_jds = sorted({r["jd_id"] for r in tr_rows})
        self.lexical.fit([cv_clean_map[k] for k in tr_cvs], [jd_raw_map[k] for k in tr_jds])

        self.uf_m = np.mean([cv_full[k] for k in tr_cvs], axis=0).astype(np.float32)
        self.vf_m = np.mean([jd_full[k] for k in tr_jds], axis=0).astype(np.float32)
        self.uh_m = np.mean([cv_head[k] for k in tr_cvs], axis=0).astype(np.float32)
        self.vh_m = np.mean([jd_head[k] for k in tr_jds], axis=0).astype(np.float32)
        self.vr_m = np.mean([jd_reqs[k] for k in tr_jds], axis=0).astype(np.float32)

        x41 = self.lexical.build_pure_match(tr_rows, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup)
        x44, prod = self._centered_blocks(tr_rows, x41, cv_full, jd_full, cv_head, jd_head, jd_reqs)

        self.imp44 = SimpleImputer(strategy="median", add_indicator=False, keep_empty_features=True)
        self.sc44 = StandardScaler()
        d_s = self.sc44.fit_transform(self.imp44.fit_transform(x44))

        self.scp = StandardScaler()
        p_s = self.scp.fit_transform(prod)
        x_lin = np.hstack([d_s, p_s])

        y_pf = np.array([1 if r["label"] in ("Potential Fit", "Good Fit") else 0 for r in tr_rows])
        y_gf = np.array([1 if r["label"] == "Good Fit" else 0 for r in tr_rows])

        self.w_pf, self.b_pf = fit_monotone_logreg(
            x_lin, y_pf, sample_weight, self.c_dense, self.c_prod, d_s.shape[1], MONO_DIRS
        )
        self.w_gf, self.b_gf = fit_monotone_logreg(
            x_lin, y_gf, sample_weight, self.c_dense, self.c_prod, d_s.shape[1], MONO_DIRS
        )

        self.gb_pf = HistGradientBoostingClassifier(
            max_depth=4, learning_rate=0.04, max_iter=160, min_samples_leaf=35,
            l2_regularization=6.0, monotonic_cst=MONO_DIRS, random_state=42
        ).fit(x44, y_pf, sample_weight=sample_weight)
        self.gb_gf = HistGradientBoostingClassifier(
            max_depth=4, learning_rate=0.04, max_iter=160, min_samples_leaf=35,
            l2_regularization=6.0, monotonic_cst=MONO_DIRS, random_state=42
        ).fit(x44, y_gf, sample_weight=sample_weight)
        return self

    def predict(self, rows, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup,
                cv_full, jd_full, cv_head, jd_head, jd_reqs):
        x41 = self.lexical.build_pure_match(rows, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup)
        x44, prod = self._centered_blocks(rows, x41, cv_full, jd_full, cv_head, jd_head, jd_reqs)
        d_s = self.sc44.transform(self.imp44.transform(x44))
        p_s = self.scp.transform(prod)
        x_lin = np.hstack([d_s, p_s])

        l_ppf = _sigm(x_lin @ self.w_pf + self.b_pf)
        l_pgf = np.minimum(_sigm(x_lin @ self.w_gf + self.b_gf), l_ppf)
        g_ppf = self.gb_pf.predict_proba(x44)[:, 1]
        g_pgf = np.minimum(gb_gf_prob := self.gb_gf.predict_proba(x44)[:, 1], g_ppf)
        _ = gb_gf_prob

        p_ge_pf = (1.0 - self.w_gb) * l_ppf + self.w_gb * g_ppf
        p_eq_gf = np.minimum((1.0 - self.w_gb) * l_pgf + self.w_gb * g_pgf, p_ge_pf)
        score = self.alpha_gf * p_eq_gf + (1.0 - self.alpha_gf) * p_ge_pf
        return score, p_eq_gf, p_ge_pf - p_eq_gf, 1.0 - p_ge_pf
