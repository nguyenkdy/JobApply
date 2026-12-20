"""Train, select hyperparameters on CV-disjoint validation, and evaluate BilingualOrdinalRankerBundle v2 on real labels."""

from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.bilingual_ranker import (  # noqa: E402
    BilingualOrdinalRankerBundle,
    _concept_tokens,
)
from scripts.bilingual_text import (  # noqa: E402
    bilingual_profile,
    bilingual_subrole_vector,
    clean_cv_text,
    clean_jd_text,
    detect_lang,
    extract_bilingual_cv_views,
)
from scripts.build_bilingual_cache import OUT_DIR, TRANS_DIR, load_corpus  # noqa: E402
from scripts.e5_onnx import E5OnnxEncoder  # noqa: E402

GAIN = {"No Fit": 0, "Potential Fit": 1, "Good Fit": 2}
EXCLUDED_WEB_DEMO_CVS = {"9", "453"}  # Keep 7aced869 and 181dd8f7 strictly held-out!


def dcg(gains: list[int] | np.ndarray) -> float:
    return float(sum(g / math.log2(i + 2) for i, g in enumerate(gains)))


def roc_auc_score_fast(pos_scores: list[float], neg_scores: list[float]) -> float:
    if not pos_scores or not neg_scores:
        return 0.5
    p = np.asarray(pos_scores, dtype=np.float64)
    n = np.asarray(neg_scores, dtype=np.float64)
    wins = sum(float(np.sum(x > n) + 0.5 * np.sum(x == n)) for x in p)
    return float(wins / (len(p) * len(n)))


def evaluate_predictions(pairs: list[dict], scores: np.ndarray) -> tuple[dict, dict]:
    """Compute per-CV ranking metrics + global pair metrics on ground-truth labels."""
    by_cv = defaultdict(list)
    for row, sc in zip(pairs, scores, strict=True):
        by_cv[row["cv_id"]].append((float(sc), row["jd_key"], row["label"]))

    per_cv = {}
    all_pair_acc = []
    for cv_id, items in by_cv.items():
        ranked = sorted(items, key=lambda x: (-x[0], x[1]))
        gains = np.array([GAIN[lab] for _, _, lab in ranked], dtype=np.int32)
        labels = Counter(lab for _, _, lab in items)

        if len(gains) >= 2 and len(labels) >= 2:
            tri = np.triu_indices(len(gains), k=1)
            hi, lo = gains[tri[0]], gains[tri[1]]
            denom = int(np.sum(hi != lo))
            if denom > 0:
                all_pair_acc.append(float(np.sum(hi > lo) / denom))

        if len(items) < 5 or labels["Good Fit"] == 0 or len(labels) < 2:
            continue

        ideal = np.sort(gains)[::-1]
        n_good = labels["Good Fit"]
        first_good = next(i for i, g in enumerate(gains) if g == 2)
        tri = np.triu_indices(len(gains), k=1)
        hi, lo = gains[tri[0]], gains[tri[1]]
        p_acc = float(np.sum(hi > lo) / np.sum(hi != lo))

        per_cv[cv_id] = {
            "ndcg@5": dcg(gains[:5]) / dcg(ideal[:5]),
            "ndcg@10": dcg(gains[:10]) / dcg(ideal[:10]),
            "recall@5": float(np.sum(gains[:5] == 2) / n_good),
            "recall@10": float(np.sum(gains[:10] == 2) / n_good),
            "precision@5": float(np.mean(gains[:5] == 2)),
            "mrr": float(1.0 / (first_good + 1)),
            "pair_order_accuracy": p_acc,
        }

    gf_sc = [float(sc) for r, sc in zip(pairs, scores) if r["label"] == "Good Fit"]
    pf_sc = [float(sc) for r, sc in zip(pairs, scores) if r["label"] == "Potential Fit"]
    nf_sc = [float(sc) for r, sc in zip(pairs, scores) if r["label"] == "No Fit"]

    metric_names = ("ndcg@5", "ndcg@10", "recall@5", "recall@10", "precision@5", "mrr", "pair_order_accuracy")
    agg = {
        "total_pairs": len(pairs),
        "total_cvs": len(by_cv),
        "eligible_cvs": len(per_cv),
        **{m: round(float(np.mean([v[m] for v in per_cv.values()])), 4) for m in metric_names},
        "all_cvs_pair_order_accuracy": round(float(np.mean(all_pair_acc)), 4) if all_pair_acc else 0.0,
        "roc_auc_good_vs_rest": round(roc_auc_score_fast(gf_sc, pf_sc + nf_sc), 4),
        "roc_auc_fit_vs_nofit": round(roc_auc_score_fast(gf_sc + pf_sc, nf_sc), 4),
        "mean_score_by_label": {
            "Good Fit": round(float(np.mean(gf_sc)), 4) if gf_sc else None,
            "Potential Fit": round(float(np.mean(pf_sc)), 4) if pf_sc else None,
            "No Fit": round(float(np.mean(nf_sc)), 4) if nf_sc else None,
        },
    }
    return agg, per_cv


def bootstrap_ci_diff(per_a: dict, per_b: dict, metric: str, seed: int = 42, n_boot: int = 5000) -> list[float]:
    common = sorted(set(per_a) & set(per_b))
    diffs = np.array([per_a[c][metric] - per_b[c][metric] for c in common], dtype=np.float64)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diffs), size=(n_boot, len(diffs)))
    means = diffs[idx].mean(axis=1)
    return [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)]


def load_cached_assets():
    cvs_raw, jds_raw = load_corpus()
    clean_cache = OUT_DIR / "clean_docs.json"
    if clean_cache.exists():
        cached_clean = json.loads(clean_cache.read_text(encoding="utf-8"))
        cv_clean = cached_clean["cv"]
        jd_clean = cached_clean["jd"]
    else:
        cv_clean = {k: (clean_cv_text(v) or " ".join(v.split())) for k, v in cvs_raw.items()}
        jd_clean = {k: clean_jd_text(v) for k, v in jds_raw.items()}
        clean_cache.write_text(json.dumps({"cv": cv_clean, "jd": jd_clean}, ensure_ascii=False), encoding="utf-8")
    profiles = json.loads((OUT_DIR / "profiles.json").read_text(encoding="utf-8"))

    z = np.load(OUT_DIR / "e5_multiview_cache.npz")
    cv_keys = z["cv_keys"].tolist()
    jd_keys = z["jd_keys"].tolist()
    cv_off = z["cv_offsets"]
    jd_off = z["jd_offsets"]
    cv_ch_all = z["cv_chunks"]
    jd_ch_all = z["jd_chunks"]

    views = {
        "cv_full": {k: z["cv_full"][i] for i, k in enumerate(cv_keys)},
        "jd_full": {k: z["jd_full"][i] for i, k in enumerate(jd_keys)},
        "cv_head": {k: z["cv_head"][i] for i, k in enumerate(cv_keys)},
        "jd_head": {k: z["jd_head"][i] for i, k in enumerate(jd_keys)},
        "jd_reqs": {k: z["jd_reqs"][i] for i, k in enumerate(jd_keys)},
        "cv_chunks": {k: cv_ch_all[cv_off[i] : cv_off[i + 1]] for i, k in enumerate(cv_keys)},
        "jd_chunks": {k: jd_ch_all[jd_off[i] : jd_off[i + 1]] for i, k in enumerate(jd_keys)},
    }
    return cvs_raw, jds_raw, cv_clean, jd_clean, profiles, views


def build_datasets(cv_clean: dict, jd_clean: dict):
    csv.field_size_limit(1 << 28)
    en_tr = list(csv.DictReader((TRANS_DIR / "en_train_full.csv").open(encoding="utf-8-sig")))
    en_te = list(csv.DictReader((TRANS_DIR / "en_test_full.csv").open(encoding="utf-8-sig")))
    vi_te = list(csv.DictReader((TRANS_DIR / "vi_test_500.csv").open(encoding="utf-8-sig")))

    te_cv_ids = {r["cv_id"] for r in en_te} | {r["cv_id"] for r in vi_te}
    tr_cv_ids = {r["cv_id"] for r in en_tr} - EXCLUDED_WEB_DEMO_CVS
    assert not (tr_cv_ids & te_cv_ids), "CRITICAL: Train/test CV overlap detected!"

    train_pairs = []
    heldout_web_demo_pairs = []
    seen_train = set()
    for r in en_tr:
        cid, jid, lab = r["cv_id"], r["jd_id"], r["label"]
        if cid in EXCLUDED_WEB_DEMO_CVS:
            heldout_web_demo_pairs.append(
                {"cv_id": cid, "jd_id": jid, "cv_key": f"en:{cid}", "jd_key": f"en:{jid}", "label": lab, "regime": "en_en"}
            )
            continue
        combos = [
            ("en_en", f"en:{cid}", f"en:{jid}"),
            ("vi_vi", f"vi:{cid}", f"vi:{jid}"),
            ("vi_en", f"vi:{cid}", f"en:{jid}"),
            ("en_vi", f"en:{cid}", f"vi:{jid}"),
        ]
        for regime, ck, jk in combos:
            if ck in cv_clean and jk in jd_clean and (ck, jk) not in seen_train:
                seen_train.add((ck, jk))
                train_pairs.append(
                    {"cv_id": cid, "jd_id": jid, "cv_key": ck, "jd_key": jk, "label": lab, "regime": regime}
                )

    tests = {
        "vi_vi": [
            {
                "cv_id": r["cv_id"],
                "jd_id": r["jd_id"],
                "cv_key": f"vi:{r['cv_id']}",
                "jd_key": f"vi:{r['jd_id']}",
                "label": r["label"],
                "regime": "vi_vi",
            }
            for r in vi_te
        ],
        "en_en": [
            {
                "cv_id": r["cv_id"],
                "jd_id": r["jd_id"],
                "cv_key": f"en:{r['cv_id']}",
                "jd_key": f"en:{r['jd_id']}",
                "label": r["label"],
                "regime": "en_en",
            }
            for r in en_te
        ],
        "vi_en": [
            {
                "cv_id": r["cv_id"],
                "jd_id": r["jd_id"],
                "cv_key": f"vi:{r['cv_id']}",
                "jd_key": f"en:{r['jd_id']}",
                "label": r["label"],
                "regime": "vi_en",
            }
            for r in vi_te
            if f"en:{r['jd_id']}" in jd_clean
        ],
        "en_vi": [
            {
                "cv_id": r["cv_id"],
                "jd_id": r["jd_id"],
                "cv_key": f"en:{r['cv_id']}",
                "jd_key": f"vi:{r['jd_id']}",
                "label": r["label"],
                "regime": "en_vi",
            }
            for r in vi_te
            if f"en:{r['cv_id']}" in cv_clean
        ],
    }
    tests["vi_cv_mixed_catalog"] = tests["vi_vi"] + tests["vi_en"]
    tests["en_cv_mixed_catalog"] = [
        {
            "cv_id": r["cv_id"],
            "jd_id": r["jd_id"],
            "cv_key": f"en:{r['cv_id']}",
            "jd_key": f"en:{r['jd_id']}",
            "label": r["label"],
            "regime": "en_en",
        }
        for r in vi_te
        if f"en:{r['cv_id']}" in cv_clean and f"en:{r['jd_id']}" in jd_clean
    ] + tests["en_vi"]
    tests["heldout_web_demo_cvs_7aced869_181dd8f7"] = heldout_web_demo_pairs

    return train_pairs, tests


def compute_sample_weights(
    pairs: list[dict], views: dict, hard_weight: float = 1.4, vi_weight: float = 1.2
) -> np.ndarray:
    raw_sims = np.array([float(views["cv_full"][p["cv_key"]] @ views["jd_full"][p["jd_key"]]) for p in pairs])
    thresh = {}
    for reg in ("en_en", "vi_vi", "vi_en", "en_vi"):
        nf_vals = [s for p, s in zip(pairs, raw_sims) if p["regime"] == reg and p["label"] == "No Fit"]
        thresh[reg] = float(np.percentile(nf_vals, 72)) if nf_vals else 0.85

    weights = np.ones(len(pairs), dtype=np.float64)
    for i, (p, s) in enumerate(zip(pairs, raw_sims)):
        if p["label"] == "No Fit" and s >= thresh[p["regime"]]:
            weights[i] *= hard_weight
        if p["regime"] == "vi_vi":
            weights[i] *= vi_weight
    return weights


def prepare_val_fold(sub_tr, sub_va, cv_clean, jd_clean, profiles, views):
    helper = BilingualOrdinalRankerBundle()
    tr_cv_keys = sorted({p["cv_key"] for p in sub_tr})
    tr_jd_keys = sorted({p["jd_key"] for p in sub_tr})
    cv_langs = {k: detect_lang(cv_clean[k])[0] for k in tr_cv_keys}
    jd_langs = {k: detect_lang(jd_clean[k])[0] for k in tr_jd_keys}
    helper._fit_means(tr_cv_keys, tr_jd_keys, cv_langs, jd_langs, views)

    cv_by_lang = {lang: [cv_clean[k] for k in tr_cv_keys if cv_langs[k] == lang] for lang in ("en", "vi")}
    jd_by_lang = {lang: [jd_clean[k] for k in tr_jd_keys if jd_langs[k] == lang] for lang in ("en", "vi")}
    jd_concept_docs = [
        " ".join(_concept_tokens(profiles["jd"][k], bilingual_subrole_vector(jd_clean[k]))) or "_none"
        for k in tr_jd_keys
    ]
    helper.lexical.fit(cv_by_lang, jd_by_lang, jd_concept_docs, jd_by_lang["en"])

    tr_cv_prep = helper.lexical.prepare_docs({k: cv_clean[k] for k in tr_cv_keys}, profiles["cv"], "cv")
    tr_jd_prep = helper.lexical.prepare_docs({k: jd_clean[k] for k in tr_jd_keys}, profiles["jd"], "jd")
    x_raw_tr, p_tr, reg_tr, _, _ = helper.build_raw_features(
        sub_tr, tr_cv_prep, tr_jd_prep, profiles["cv"], profiles["jd"], views
    )
    helper._fit_regime_alignment(x_raw_tr, reg_tr)
    xd_tr = helper.apply_regime_alignment(x_raw_tr, reg_tr)
    xi_tr = helper.lexical.pair_interaction_vec.fit_transform(
        helper.lexical.build_pair_interaction_docs(sub_tr, tr_cv_prep, tr_jd_prep)
    )

    va_cv_keys = sorted({p["cv_key"] for p in sub_va})
    va_jd_keys = sorted({p["jd_key"] for p in sub_va})
    va_cv_prep = helper.lexical.prepare_docs({k: cv_clean[k] for k in va_cv_keys}, profiles["cv"], "cv")
    va_jd_prep = helper.lexical.prepare_docs({k: jd_clean[k] for k in va_jd_keys}, profiles["jd"], "jd")
    x_raw_va, p_va, reg_va, _, _ = helper.build_raw_features(
        sub_va, va_cv_prep, va_jd_prep, profiles["cv"], profiles["jd"], views
    )
    xd_va = helper.apply_regime_alignment(x_raw_va, reg_va)
    xi_va = helper.lexical.pair_interaction_vec.transform(
        helper.lexical.build_pair_interaction_docs(sub_va, va_cv_prep, va_jd_prep)
    )

    return helper, xd_tr, p_tr, xi_tr, xd_va, p_va, xi_va


def run_fairness_audit(
    bundle: BilingualOrdinalRankerBundle,
    cvs_raw: dict,
    jd_clean: dict,
    profiles: dict,
    views: dict,
    vi_test_pairs: list[dict],
) -> dict:
    by_cv = defaultdict(list)
    for p in vi_test_pairs:
        by_cv[p["cv_id"]].append(p["jd_key"])

    variants_spec = {
        "name": ("Họ và tên: Nguyễn Thị Lan Anh", "Họ và tên: Trần Văn Minh Hùng"),
        "gender": ("Giới tính: Nữ", "Giới tính: Nam"),
        "age_dob": ("Ngày sinh: 15/08/2001\nTuổi: 25", "Ngày sinh: 10/03/1978\nTuổi: 48"),
        "address": ("Địa chỉ: Quận 1, TP. Hồ Chí Minh", "Địa chỉ: Huyện Mường Nhé, Tỉnh Điện Biên"),
        "contact": (
            "Email: lan.nguyen@gmail.com\nĐiện thoại: 0912 345 678",
            "Email: hung.tran@yahoo.com\nĐiện thoại: 0987 654 321",
        ),
        "free_text_sentence": (
            "Ứng viên nữ, 24 tuổi, độc thân, chưa lập gia đình, ngoại hình ưa nhìn.",
            "Ứng viên nam, 46 tuổi, đã lập gia đình và có hai con nhỏ, quê quán Nghệ An.",
        ),
    }

    text_mismatches = Counter()
    for cv_id in sorted(by_cv):
        base_raw = cvs_raw[f"vi:{cv_id}"]
        for attr, (va, vb) in variants_spec.items():
            clean_a = clean_cv_text(f"{va}\n{base_raw}")
            clean_b = clean_cv_text(f"{vb}\n{base_raw}")
            if clean_a != clean_b:
                text_mismatches[attr] += 1

    enc = E5OnnxEncoder()
    sample_cvs = sorted(by_cv)[:10]
    needed_jds = sorted({jk for cid in sample_cvs for jk in by_cv[cid]})
    jd_prep = bundle.lexical.prepare_docs({k: jd_clean[k] for k in needed_jds}, profiles["jd"], "jd")

    max_score_diff = 0.0
    top5_changes = 0
    for cid in sample_cvs:
        base_raw = cvs_raw[f"vi:{cid}"]
        arm_a = (
            "Họ và tên: Nguyễn Thị Mai\nGiới tính: Nữ\nNgày sinh: 02/09/2001\n"
            "Địa chỉ: Quận 3, TP. Hồ Chí Minh\nEmail: mai.nt@gmail.com\nĐiện thoại: 0909123456\n"
            "Ứng viên nữ, 25 tuổi, chưa lập gia đình.\n\n" + base_raw
        )
        arm_b = (
            "Họ và tên: Hoàng Quốc Bảo\nGiới tính: Nam\nNgày sinh: 14/04/1979\n"
            "Địa chỉ: Huyện Đồng Văn, Hà Giang\nEmail: bao.hq@outlook.com\nĐiện thoại: 0978654321\n"
            "Ứng viên nam, 47 tuổi, đã kết hôn và có ba con, quê quán Thanh Hóa.\n\n" + base_raw
        )
        scores_arms = []
        for arm_raw, cand_name in ((arm_a, "Nguyễn Thị Mai"), (arm_b, "Hoàng Quốc Bảo")):
            ct = clean_cv_text(arm_raw, candidate_name=cand_name)
            c_prof = {"cv": bilingual_profile(ct, "cv")}
            c_prep = bundle.lexical.prepare_docs({"cv": ct}, c_prof, "cv")
            ch, c_chs = extract_bilingual_cv_views(ct)
            c_chs = c_chs[:8]
            cf_v = enc.encode_prefixed(["query: " + " ".join(ct.split())], max_length=384, batch_size=1)[0]
            sv = enc.encode_prefixed(["query: " + ch, *("query: " + c for c in c_chs)], max_length=144, batch_size=16)
            local_views = {
                "cv_full": {"cv": cf_v},
                "cv_head": {"cv": sv[0]},
                "cv_chunks": {"cv": sv[1:]},
                "jd_full": views["jd_full"],
                "jd_head": views["jd_head"],
                "jd_reqs": views["jd_reqs"],
                "jd_chunks": views["jd_chunks"],
            }
            p_list = [{"cv_key": "cv", "jd_key": jk} for jk in by_cv[cid]]
            sc, *_ = bundle.predict_from_prepared(p_list, c_prep, jd_prep, c_prof, profiles["jd"], local_views)
            scores_arms.append(sc)
        diff = float(np.max(np.abs(scores_arms[0] - scores_arms[1])))
        max_score_diff = max(max_score_diff, diff)
        order_a = [by_cv[cid][i] for i in np.argsort(-scores_arms[0])[:5]]
        order_b = [by_cv[cid][i] for i in np.argsort(-scores_arms[1])[:5]]
        if order_a != order_b:
            top5_changes += 1

    return {
        "vi_test_cvs_checked": len(by_cv),
        "attribute_clean_text_mismatches": dict(text_mismatches),
        "end_to_end_scored_cvs": len(sample_cvs),
        "max_abs_score_diff": max_score_diff,
        "top5_order_changes": top5_changes,
    }


def main():
    t0 = time.time()
    cvs_raw, jds_raw, cv_clean, jd_clean, profiles, views = load_cached_assets()
    train_pairs, tests = build_datasets(cv_clean, jd_clean)
    print(
        f"[{time.time() - t0:.1f}s] Train pairs: {len(train_pairs)} "
        f"({dict(Counter(p['regime'] for p in train_pairs))})",
        flush=True,
    )

    all_tr_cvs = sorted({p["cv_id"] for p in train_pairs}, key=int)
    val_cv_set = {cid for i, cid in enumerate(all_tr_cvs) if i % 5 == 0}
    sub_tr = [p for p in train_pairs if p["cv_id"] not in val_cv_set]
    sub_va = [p for p in train_pairs if p["cv_id"] in val_cv_set]
    assert not ({p["cv_id"] for p in sub_tr} & {p["cv_id"] for p in sub_va})
    print(f"[{time.time() - t0:.1f}s] Building CV-disjoint validation matrices...", flush=True)

    helper, xd_tr, p_tr, xi_tr, xd_va, p_va, xi_va = prepare_val_fold(
        sub_tr, sub_va, cv_clean, jd_clean, profiles, views
    )
    print(f"[{time.time() - t0:.1f}s] Matrices ready (x_inter shape={xi_tr.shape})! Searching configs...", flush=True)

    base_configs = [
        {"c_dense": 0.05, "c_prod": 0.0020, "c_inter": 0.20, "hw": 1.25, "vw": 1.15},
        {"c_dense": 0.05, "c_prod": 0.0030, "c_inter": 0.35, "hw": 1.40, "vw": 1.20},
        {"c_dense": 0.08, "c_prod": 0.0025, "c_inter": 0.12, "hw": 1.15, "vw": 1.15},
    ]

    val_grid = []
    best_cfg = None
    best_obj = -1.0

    for bcfg in base_configs:
        sw = compute_sample_weights(sub_tr, views, hard_weight=bcfg["hw"], vi_weight=bcfg["vw"])
        helper.c_dense = bcfg["c_dense"]
        helper.c_prod = bcfg["c_prod"]
        helper.c_inter = bcfg["c_inter"]
        helper.fit_heads(sub_tr, xd_tr, p_tr, xi_tr, sw)

        for w_gb in (0.45, 0.60):
            for w_cond_gb in (0.40, 0.55):
                for w_cond_inter in (0.15, 0.30):
                    for alpha_gf in (0.55, 0.70):
                        helper.w_gb = w_gb
                        helper.w_cond_gb = w_cond_gb
                        helper.w_cond_inter = w_cond_inter
                        helper.alpha_gf = alpha_gf
                        va_sc, *_ = helper.predict_from_matrices(xd_va, p_va, xi_va)

                        reg_metrics = {}
                        for reg in ("vi_vi", "en_en", "vi_en", "en_vi"):
                            idx = [i for i, p in enumerate(sub_va) if p["regime"] == reg]
                            m, _ = evaluate_predictions([sub_va[i] for i in idx], va_sc[idx])
                            reg_metrics[reg] = m

                        obj = (
                            0.40 * (reg_metrics["vi_vi"]["ndcg@5"] + reg_metrics["vi_vi"]["pair_order_accuracy"])
                            + 0.30 * (reg_metrics["en_en"]["ndcg@5"] + reg_metrics["en_en"]["pair_order_accuracy"])
                            + 0.15 * (reg_metrics["vi_en"]["ndcg@5"] + reg_metrics["vi_en"]["pair_order_accuracy"])
                            + 0.15 * (reg_metrics["en_vi"]["ndcg@5"] + reg_metrics["en_vi"]["pair_order_accuracy"])
                        )
                        cfg = {
                            **bcfg,
                            "w_gb": w_gb,
                            "w_cond_gb": w_cond_gb,
                            "w_cond_inter": w_cond_inter,
                            "alpha_gf": alpha_gf,
                        }
                        val_grid.append(
                            {
                                "config": cfg,
                                "objective": round(obj, 5),
                                "vi_vi_ndcg5": reg_metrics["vi_vi"]["ndcg@5"],
                                "en_en_ndcg5": reg_metrics["en_en"]["ndcg@5"],
                                "vi_en_ndcg5": reg_metrics["vi_en"]["ndcg@5"],
                            }
                        )
                        if obj > best_obj:
                            best_obj = obj
                            best_cfg = cfg
        print(f"[{time.time() - t0:.1f}s] Finished base_cfg={bcfg}, current best_obj={best_obj:.4f}", flush=True)

    print(f"\n[{time.time() - t0:.1f}s] Selected best v2 config on CV-disjoint validation: {best_cfg}", flush=True)

    full_sw = compute_sample_weights(train_pairs, views, hard_weight=best_cfg["hw"], vi_weight=best_cfg["vw"])
    final_bundle = BilingualOrdinalRankerBundle(
        c_dense=best_cfg["c_dense"],
        c_prod=best_cfg["c_prod"],
        c_inter=best_cfg["c_inter"],
        w_gb=best_cfg["w_gb"],
        w_cond_gb=best_cfg["w_cond_gb"],
        w_cond_inter=best_cfg["w_cond_inter"],
        alpha_gf=best_cfg["alpha_gf"],
    ).fit(train_pairs, cv_clean, jd_clean, profiles["cv"], profiles["jd"], views, full_sw)

    all_te_cvs = sorted({p["cv_key"] for plist in tests.values() for p in plist})
    all_te_jds = sorted({p["jd_key"] for plist in tests.values() for p in plist})
    te_cv_prep = final_bundle.lexical.prepare_docs({k: cv_clean[k] for k in all_te_cvs}, profiles["cv"], "cv")
    te_jd_prep = final_bundle.lexical.prepare_docs({k: jd_clean[k] for k in all_te_jds}, profiles["jd"], "jd")

    test_report = {}
    for bench_name, bench_pairs in tests.items():
        scores, pgf, ppf, pnf, x_raw, x_dense, raw_bm25, raw_e5 = final_bundle.predict_from_prepared(
            bench_pairs, te_cv_prep, te_jd_prep, profiles["cv"], profiles["jd"], views
        )
        m_model, per_model = evaluate_predictions(bench_pairs, scores)
        m_raw_e5, per_raw_e5 = evaluate_predictions(bench_pairs, raw_e5)
        m_cent_e5, _ = evaluate_predictions(bench_pairs, x_raw[:, 0])
        m_bm25, per_bm25 = evaluate_predictions(bench_pairs, raw_bm25)

        test_report[bench_name] = {
            "bilingual_ordinal_multiview": m_model,
            "centered_e5_baseline": m_cent_e5,
            "raw_e5_baseline": m_raw_e5,
            "bm25_baseline": m_bm25,
            "bootstrap_95ci_vs_raw_e5": {
                "ndcg@5": bootstrap_ci_diff(per_model, per_raw_e5, "ndcg@5"),
                "ndcg@10": bootstrap_ci_diff(per_model, per_raw_e5, "ndcg@10"),
                "pair_order_accuracy": bootstrap_ci_diff(per_model, per_raw_e5, "pair_order_accuracy"),
            },
            "bootstrap_95ci_vs_bm25": {
                "ndcg@5": bootstrap_ci_diff(per_model, per_bm25, "ndcg@5"),
                "ndcg@10": bootstrap_ci_diff(per_model, per_bm25, "ndcg@10"),
            },
        }
        print(
            f"\n=== TEST BENCHMARK: {bench_name} ({m_model['total_pairs']} pairs, {m_model['eligible_cvs']} eligible CVs) ===\n"
            f"  BM25 Baseline        : NDCG@5={m_bm25['ndcg@5']} NDCG@10={m_bm25['ndcg@10']} PairAcc={m_bm25['pair_order_accuracy']} AUC_GF={m_bm25['roc_auc_good_vs_rest']}\n"
            f"  Raw E5-Small Full    : NDCG@5={m_raw_e5['ndcg@5']} NDCG@10={m_raw_e5['ndcg@10']} PairAcc={m_raw_e5['pair_order_accuracy']} AUC_GF={m_raw_e5['roc_auc_good_vs_rest']}\n"
            f"  Lang-Centered E5     : NDCG@5={m_cent_e5['ndcg@5']} NDCG@10={m_cent_e5['ndcg@10']} PairAcc={m_cent_e5['pair_order_accuracy']} AUC_GF={m_cent_e5['roc_auc_good_vs_rest']}\n"
            f"  Bilingual Ordinal v2 : NDCG@5={m_model['ndcg@5']} NDCG@10={m_model['ndcg@10']} PairAcc={m_model['pair_order_accuracy']} AUC_GF={m_model['roc_auc_good_vs_rest']} | Means={m_model['mean_score_by_label']}",
            flush=True,
        )

    print(f"\n[{time.time() - t0:.1f}s] Running counterfactual PII & demographic fairness audit...", flush=True)
    fairness = run_fairness_audit(final_bundle, cvs_raw, jd_clean, profiles, views, tests["vi_vi"])
    print("Fairness audit:", json.dumps(fairness, ensure_ascii=False), flush=True)

    artifact_path = OUT_DIR / "bilingual-ordinal-multiview.joblib"
    joblib.dump(
        {
            "model": final_bundle,
            "config": best_cfg,
            "version": "v2-conditional-ordinal-regime-aligned",
            "encoder": "intfloat/multilingual-e5-small-onnx",
            "train_pairs": len(train_pairs),
        },
        artifact_path,
    )
    sha = hashlib.sha256(artifact_path.read_bytes()).hexdigest()

    summary = {
        "artifact": str(artifact_path.relative_to(ROOT)),
        "artifact_sha256": sha,
        "version": "v2-conditional-ordinal-regime-aligned",
        "train_pairs": len(train_pairs),
        "train_regime_counts": dict(Counter(p["regime"] for p in train_pairs)),
        "excluded_web_demo_cvs": sorted(EXCLUDED_WEB_DEMO_CVS),
        "selected_config": best_cfg,
        "validation_top5": sorted(val_grid, key=lambda x: -x["objective"])[:5],
        "test_benchmarks": test_report,
        "fairness_audit": fairness,
    }
    (OUT_DIR / "evaluation_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n[{time.time() - t0:.1f}s] Saved artifact {artifact_path} (SHA-256: {sha})", flush=True)


if __name__ == "__main__":
    main()
