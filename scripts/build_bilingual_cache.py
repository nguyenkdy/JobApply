"""Precompute and cache multilingual-e5-small multi-view embeddings and bilingual profiles for translation-data."""

import csv
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.bilingual_text import (  # noqa: E402
    bilingual_profile,
    clean_cv_text,
    clean_jd_text,
    extract_bilingual_cv_views,
    extract_bilingual_jd_views,
)
from scripts.e5_onnx import E5OnnxEncoder  # noqa: E402

TRANS_DIR = ROOT / "translation-data"
OUT_DIR = ROOT / "data" / "bilingual"


def load_corpus():
    csv.field_size_limit(1 << 28)
    en_tr = list(csv.DictReader((TRANS_DIR / "en_train_full.csv").open(encoding="utf-8-sig")))
    en_te = list(csv.DictReader((TRANS_DIR / "en_test_full.csv").open(encoding="utf-8-sig")))
    vi_te = list(csv.DictReader((TRANS_DIR / "vi_test_500.csv").open(encoding="utf-8-sig")))
    vi_cvs_raw = list(csv.DictReader((TRANS_DIR / "unique_cvs_translated_vi.csv").open(encoding="utf-8-sig")))
    vi_jds_raw = list(csv.DictReader((TRANS_DIR / "unique_jds_translated_vi.csv").open(encoding="utf-8-sig")))

    cvs = {}
    jds = {}

    for r in en_tr + en_te:
        key_c = f"en:{r['cv_id']}"
        key_j = f"en:{r['jd_id']}"
        if key_c not in cvs:
            cvs[key_c] = r["resume_text"]
        if key_j not in jds:
            jds[key_j] = r["job_description_text"]

    for r in vi_cvs_raw:
        if r["resume_text_vi"].strip():
            cvs[f"vi:{r['cv_id']}"] = r["resume_text_vi"]
    for r in vi_jds_raw:
        if r["job_description_text_vi"].strip():
            jds[f"vi:{r['jd_id']}"] = r["job_description_text_vi"]

    # Ensure vi_test_500 texts are present verbatim
    for r in vi_te:
        cvs.setdefault(f"vi:{r['cv_id']}", r["resume_text"])
        jds.setdefault(f"vi:{r['jd_id']}", r["job_description_text"])

    return cvs, jds


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cvs_raw, jds_raw = load_corpus()
    print(f"[0.0s] Loaded unique corpus: {len(cvs_raw)} CVs, {len(jds_raw)} JDs", flush=True)

    cv_keys = sorted(cvs_raw)
    jd_keys = sorted(jds_raw)

    cv_clean = {k: (clean_cv_text(cvs_raw[k]) or " ".join(cvs_raw[k].split())) for k in cv_keys}
    jd_clean = {k: clean_jd_text(jds_raw[k]) for k in jd_keys}

    print(f"[{time.time() - t0:.1f}s] Extracting bilingual canonical profiles...", flush=True)
    profiles = {
        "cv": {k: bilingual_profile(cv_clean[k], "cv") for k in cv_keys},
        "jd": {k: bilingual_profile(jd_clean[k], "jd") for k in jd_keys},
    }
    (OUT_DIR / "profiles.json").write_text(
        json.dumps(profiles, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[{time.time() - t0:.1f}s] Saved profiles.json", flush=True)

    cv_heads, cv_chunks_list, cv_offsets = [], [], [0]
    for k in cv_keys:
        h, chs = extract_bilingual_cv_views(cv_clean[k])
        chs = chs[:8]
        cv_heads.append(h)
        cv_chunks_list.extend(chs)
        cv_offsets.append(len(cv_chunks_list))

    jd_heads, jd_reqs, jd_chunks_list, jd_offsets = [], [], [], [0]
    for k in jd_keys:
        h, rq, chs = extract_bilingual_jd_views(jd_clean[k])
        chs = chs[:8]
        jd_heads.append(h)
        jd_reqs.append(rq)
        jd_chunks_list.extend(chs)
        jd_offsets.append(len(jd_chunks_list))

    enc = E5OnnxEncoder()
    print(f"[{time.time() - t0:.1f}s] Encoding CV & JD full views ({len(cv_keys)} + {len(jd_keys)})...", flush=True)
    cv_full_vecs = enc.encode_prefixed(
        ["query: " + " ".join(cv_clean[k].split()) for k in cv_keys], max_length=384, batch_size=32
    )
    jd_full_vecs = enc.encode_prefixed(
        ["passage: " + " ".join(jd_clean[k].split()) for k in jd_keys], max_length=384, batch_size=32
    )

    print(f"[{time.time() - t0:.1f}s] Encoding head & requirements views...", flush=True)
    cv_head_vecs = enc.encode_prefixed(["query: " + h for h in cv_heads], max_length=144, batch_size=64)
    jd_head_vecs = enc.encode_prefixed(["passage: " + h for h in jd_heads], max_length=144, batch_size=64)
    jd_reqs_vecs = enc.encode_prefixed(["passage: " + rq for rq in jd_reqs], max_length=256, batch_size=48)

    print(
        f"[{time.time() - t0:.1f}s] Encoding multi-chunks ({len(cv_chunks_list)} CV + {len(jd_chunks_list)} JD)...",
        flush=True,
    )
    cv_chunk_vecs = enc.encode_prefixed(["query: " + c for c in cv_chunks_list], max_length=96, batch_size=64)
    jd_chunk_vecs = enc.encode_prefixed(["passage: " + c for c in jd_chunks_list], max_length=96, batch_size=64)

    cache_file = OUT_DIR / "e5_multiview_cache.npz"
    np.savez_compressed(
        cache_file,
        cv_keys=np.array(cv_keys),
        jd_keys=np.array(jd_keys),
        cv_full=cv_full_vecs,
        jd_full=jd_full_vecs,
        cv_head=cv_head_vecs,
        jd_head=jd_head_vecs,
        jd_reqs=jd_reqs_vecs,
        cv_chunks=cv_chunk_vecs,
        cv_offsets=np.array(cv_offsets, dtype=np.int32),
        jd_chunks=jd_chunk_vecs,
        jd_offsets=np.array(jd_offsets, dtype=np.int32),
    )
    print(f"[{time.time() - t0:.1f}s] Done! Saved {cache_file} ({cache_file.stat().st_size / 1e6:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()

