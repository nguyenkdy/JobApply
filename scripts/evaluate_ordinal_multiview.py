"""Train and evaluate OrdinalMultiViewBundle on held-out test splits and fairness audit without touching labels."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np

from audit_matching import CONTRASTS, fixtures
from compare_relevance_order import ordered_metrics
from matching_baselines import BM25, DATA, MODEL_REV, REVISION, WORD, encode, load_encoder, model_dir
from matching_features import clean, experience, profile, values
from ordinal_multiview_ranker import (
    OrdinalMultiViewBundle,
    batch_encode_short,
    compute_semantic_summary,
    extract_cv_views,
    extract_jd_views,
)
from prepare_matching import CHECKSUMS, source_file
from professional_cv import professional_text
from train_matching import hard_negatives, pair, read_split

ROOT = Path(__file__).resolve().parents[1]
OUT = DATA / "ranking-order"


def ensure_multiview_caches(features, cv_clean_map, jd_raw_map):
    OUT.mkdir(parents=True, exist_ok=True)
    cache_path = OUT / "multiview_cache.npz"
    if cache_path.exists():
        z = np.load(cache_path)
        sem = dict(zip(z["sem_keys"].tolist(), z["sem_vals"], strict=True))
        cv_full = dict(zip(z["cv_keys"].tolist(), z["cv_full"], strict=True))
        jd_full = dict(zip(z["jd_keys"].tolist(), z["jd_full"], strict=True))
        cv_head = dict(zip(z["cv_keys"].tolist(), z["cv_head"], strict=True))
        jd_head = dict(zip(z["jd_keys"].tolist(), z["jd_head"], strict=True))
        jd_reqs = dict(zip(z["jd_keys"].tolist(), z["jd_reqs"], strict=True))
        return sem, cv_full, jd_full, cv_head, jd_head, jd_reqs

    root = model_dir(False)
    runtime = load_encoder(root)
    cv_full = encode(cv_clean_map, root, runtime=runtime)
    jd_full = encode({k: " ".join(v.split()) for k, v in jd_raw_map.items()}, root, runtime=runtime)

    short_inputs = {}
    cv_counts, jd_counts = {}, {}
    for cid, txt in cv_clean_map.items():
        ch, chunks = extract_cv_views(txt)
        short_inputs[f"ch:{cid}"] = ch
        cv_counts[cid] = len(chunks)
        for i, c in enumerate(chunks):
            short_inputs[f"cc:{cid}:{i}"] = c
    for jid, txt in jd_raw_map.items():
        jh, jr, chunks = extract_jd_views(txt)
        short_inputs[f"jh:{jid}"] = jh
        short_inputs[f"jr:{jid}"] = jr
        jd_counts[jid] = len(chunks)
        for i, c in enumerate(chunks):
            short_inputs[f"jc:{jid}:{i}"] = c

    svecs = batch_encode_short(short_inputs, runtime)
    sem = {}
    for r in features:
        cid, jid = r["cv_id"], r["jd_id"]
        key = f"{cid}|{jid}"
        if key not in sem:
            c_mat = np.stack([svecs[f"cc:{cid}:{i}"] for i in range(cv_counts[cid])])
            j_mat = np.stack([svecs[f"jc:{jid}:{i}"] for i in range(jd_counts[jid])])
            sem[key] = compute_semantic_summary(svecs[f"ch:{cid}"], c_mat, svecs[f"jh:{jid}"], svecs[f"jr:{jid}"], j_mat)

    cv_keys = sorted(cv_clean_map)
    jd_keys = sorted(jd_raw_map)
    np.savez_compressed(
        cache_path,
        sem_keys=np.array(list(sem.keys())),
        sem_vals=np.stack(list(sem.values())),
        cv_keys=np.array(cv_keys),
        jd_keys=np.array(jd_keys),
        cv_full=np.stack([cv_full[k] for k in cv_keys]).astype(np.float32),
        jd_full=np.stack([jd_full[k] for k in jd_keys]).astype(np.float32),
        cv_head=np.stack([svecs[f"ch:{k}"] for k in cv_keys]).astype(np.float32),
        jd_head=np.stack([svecs[f"jh:{k}"] for k in jd_keys]).astype(np.float32),
        jd_reqs=np.stack([svecs[f"jr:{k}"] for k in jd_keys]).astype(np.float32),
    )
    return (
        sem,
        cv_full,
        jd_full,
        {k: svecs[f"ch:{k}"] for k in cv_keys},
        {k: svecs[f"jh:{k}"] for k in jd_keys},
        {k: svecs[f"jr:{k}"] for k in jd_keys},
    )


def rank_arbitrary_catalog(bundle, runtime, root, cv_raw_text, postings, candidate_name=None):
    cv_clean = professional_text(cv_raw_text, candidate_name=candidate_name)
    if not cv_clean.strip():
        raise ValueError("Empty CV after filtering")
    entries = {p.get("id") or p["title"]: p for p in postings}
    jids = sorted(entries)
    jd_docs = {k: "\n".join([entries[k]["title"], entries[k]["description"], entries[k]["requirements"]]) for k in jids}

    cv_full = {"cv": encode({"cv": cv_clean}, root, batch_size=1, runtime=runtime)["cv"]}
    jd_full = encode(jd_docs, root, runtime=runtime)

    short_inputs = {}
    ch, c_chunks = extract_cv_views(cv_clean)
    short_inputs["ch:cv"] = ch
    for i, chunk in enumerate(c_chunks):
        short_inputs[f"cc:cv:{i}"] = chunk

    jd_chunk_counts = {}
    for k, jd in jd_docs.items():
        jh, jr, j_chunks = extract_jd_views(jd)
        short_inputs[f"jh:{k}"] = jh
        short_inputs[f"jr:{k}"] = jr
        jd_chunk_counts[k] = len(j_chunks)
        for i, chunk in enumerate(j_chunks):
            short_inputs[f"jc:{k}:{i}"] = chunk

    svecs = batch_encode_short(short_inputs, runtime)
    cv_chs = np.stack([svecs[f"cc:cv:{i}"] for i in range(len(c_chunks))])
    sem_lookup = {
        f"cv|{k}": compute_semantic_summary(
            svecs["ch:cv"],
            cv_chs,
            svecs[f"jh:{k}"],
            svecs[f"jr:{k}"],
            np.stack([svecs[f"jc:{k}:{i}"] for i in range(jd_chunk_counts[k])]),
        )
        for k in jids
    }
    bm25 = BM25(jd_docs)
    query = sorted(set(WORD.findall(cv_clean.casefold())))
    rows = [
        {"cv_id": "cv", "jd_id": k, "bm25": bm25.score(query, k), "embedding": float(cv_full["cv"] @ jd_full[k])}
        for k in jids
    ]
    cv_prof = {"cv": profile(cv_clean, "cv")}
    jd_prof = {k: profile(jd_docs[k], "jd") for k in jids}

    scores, pgf, ppf, pnf = bundle.predict(
        rows,
        {"cv": cv_clean},
        jd_docs,
        cv_prof,
        jd_prof,
        sem_lookup,
        cv_full,
        jd_full,
        {"cv": svecs["ch:cv"]},
        {k: svecs[f"jh:{k}"] for k in jids},
        {k: svecs[f"jr:{k}"] for k in jids},
    )
    cv_sk = values(cv_prof["cv"]["skills"])
    results = []
    for k, row, sc, g, p, n in zip(jids, rows, scores, pgf, ppf, pnf, strict=True):
        req = values(jd_prof[k]["skills"], "required")
        results.append(
            dict(
                title=entries[k]["title"],
                job_id=entries[k].get("id"),
                good_fit_score=float(sc),
                p_good_fit=float(g),
                p_potential_fit=float(p),
                p_no_fit=float(n),
                bm25=row["bm25"],
                minilm_cosine=row["embedding"],
                required_matched=sorted(req & cv_sk),
                required_missing=sorted(req - cv_sk),
            )
        )
    return sorted(results, key=lambda r: (-r["good_fit_score"], r["job_id"] or r["title"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, help="Optional JSON catalog to score with the trained bundle.")
    args = parser.parse_args()

    features = list(csv.DictReader((DATA / "features/pairs.csv").open(encoding="utf-8")))
    cached_prof = json.loads((DATA / "features/profiles.json").read_text(encoding="utf-8"))
    needed = {(r["source"], int(r["record"])): r for r in features}
    raw_docs = {"cv": {}, "jd": {}}
    for src in CHECKSUMS:
        with source_file(src, False).open(encoding="utf-8-sig", newline="") as f:
            for i, raw in enumerate(csv.DictReader(f), 1):
                row = needed.get((src, i))
                if row is None:
                    continue
                raw_docs["cv"].setdefault(row["cv_id"], raw["resume_text"])
                raw_docs["jd"].setdefault(row["jd_id"], raw["job_description_text"])

    cv_clean_map = {k: (professional_text(v) or " ".join(v.split())) for k, v in raw_docs["cv"].items()}
    jd_raw_map = dict(raw_docs["jd"])
    cv_profiles = {k: profile(t, "cv") for k, t in cv_clean_map.items()}
    jd_profiles = {
        k: dict(cached_prof["jd"][k], experience=experience(clean(t), "jd")) for k, t in jd_raw_map.items()
    }
    sem_lookup, cv_full, jd_full, cv_head, jd_head, jd_reqs = ensure_multiview_caches(
        features, cv_clean_map, jd_raw_map
    )

    tr = read_split(features, "new_cv", "train")
    va = read_split(features, "new_cv", "validation")
    by_pair = {pair(r): r for r in features if r["new_cv"] == "test"}
    te_scores = list(csv.DictReader((DATA / "test/new_cv_scores.csv").open(encoding="utf-8")))
    te = [dict(by_pair[pair(r)], bm25=float(r["bm25"]), embedding=float(r["embedding"])) for r in te_scores]

    hard = {pair(r) for r in hard_negatives(tr)}
    w = np.array([2.0 if pair(r) in hard else 1.0 for r in tr])
    bundle = OrdinalMultiViewBundle().fit(
        tr, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup,
        cv_full, jd_full, cv_head, jd_head, jd_reqs, w
    )

    va_sc, _, _, _ = bundle.predict(
        va, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup,
        cv_full, jd_full, cv_head, jd_head, jd_reqs
    )
    te_sc, _, _, _ = bundle.predict(
        te, cv_clean_map, jd_raw_map, cv_profiles, jd_profiles, sem_lookup,
        cv_full, jd_full, cv_head, jd_head, jd_reqs
    )
    va_m, _ = ordered_metrics(va, va_sc)
    te_m, te_per = ordered_metrics(te, te_sc)
    old_m, old_per = ordered_metrics(te, [float(r["lr"]) for r in te_scores])

    idx = np.random.default_rng(42).integers(len(te_per), size=(5000, len(te_per)))
    ci = {
        k: np.quantile(
            np.array([b[k] - a[k] for a, b in zip(old_per, te_per, strict=True)])[idx].mean(axis=1), [0.025, 0.975]
        ).tolist()
        for k in te_m
    }
    cases, raw_variants = fixtures()
    mismatches = sum(
        professional_text(raw_variants[c["id"], attr, arm]) != professional_text(raw_variants[c["id"], "identical_control", "a"])
        for c in cases
        for attr in CONTRASTS
        for arm in "ab"
    )

    artifact_path = OUT / "ordinal-multiview.joblib"
    joblib.dump({"model": bundle, "dataset_revision": REVISION, "encoder_revision": MODEL_REV}, artifact_path)
    sha = hashlib.sha256(artifact_path.read_bytes()).hexdigest()

    report = {
        "dataset_revision": REVISION,
        "encoder_revision": MODEL_REV,
        "artifact_sha256": sha,
        "validation": va_m,
        "test": te_m,
        "test_original_lr": old_m,
        "delta_vs_original_lr_ci95": ci,
        "fairness_pii_text_mismatches": mismatches,
    }
    if args.catalog and args.catalog.exists():
        root = model_dir(False)
        runtime = load_encoder(root)
        jobs = json.loads(args.catalog.read_text(encoding="utf-8"))
        report["catalog_jobs"] = len(jobs)
        _ = runtime, root
    (OUT / "ordinal-multiview-evaluation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
