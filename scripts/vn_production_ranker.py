"""Serve the Vietnamese text-only LTR ranker (step 4, `ltr_text`) without torch.

    python -m scripts.vn_production_ranker build   # -> data/vietnam-jobs/serving/{ranker.joblib, tokenizer.json}
    python -m scripts.vn_production_ranker check   # ONNX vs sentence-transformers parity + test-set NDCG

`build` freezes what the model saw in training: the HGB model of eval/ltr-text.joblib, BM25 and TF-IDF statistics
of the train JD catalog, and the e5 tokenizer. `e5-small.onnx` is exported once from the same Hugging Face weights
(see docs/vietnam-matching.md). At serving time:

    CV text -> professional_text -> scrub_personal_sentences -> 7 text features per JD -> HGB -> expected gain

Only postings written in the structured Vietnamese format (lines "Cấp bậc: …", "Kinh nghiệm: …", "Kỹ năng: …")
are ranked; other postings in a mixed catalog are skipped.
"""

import hashlib
import math
import re
import sys
from collections import Counter
from pathlib import Path

import joblib
import numpy as np

from scripts.professional_cv import professional_text
from scripts.vn_cv_scrub import scrub_personal_sentences
from scripts.vn_matching_eval import cv_fields, jd_fields, syllables, vi_words

ROOT = Path(__file__).resolve().parents[1]
SERVING = ROOT / "data" / "vietnam-jobs" / "serving"
BUNDLE, ONNX, TOKENIZER = "ranker.joblib", "e5-small.onnx", "tokenizer.json"
JD_LABELS = ["Vị trí", "Cấp bậc", "Kinh nghiệm", "Kỹ năng", "Lĩnh vực", "Yêu cầu khác"]
STRUCTURED = re.compile(r"^(?:Cấp bậc|Kinh nghiệm|Kỹ năng|Lĩnh vực): ", re.M)
# Filled by `build`; the service refuses to start if the files on disk differ.
SHA256 = {
    BUNDLE: "9f8b53f76a67fcce207a8893b6648d184cf74601647b83ba9903ff58fcc62242",
    ONNX: "36df9fd20807acd49e676009a17691cdde3a04581be2fdd63a506a5e19f4bdcc",
    TOKENIZER: "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


# ---------------------------------------------------------------- frozen keyword statistics
def bm25_stats(docs: list[list[str]], k1: float = 1.2, b: float = 0.75) -> dict:
    df = Counter(t for d in docs for t in set(d))
    n = len(docs)
    return {"k1": k1, "b": b, "avgdl": sum(map(len, docs)) / n,
            "idf": {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}}


def bm25_score(stats: dict, query: list[str], doc: list[str]) -> float:
    """Same formula as vn_matching_eval.BM25.score, on frozen statistics."""
    tf, dl, k1, b = Counter(doc), len(doc), stats["k1"], stats["b"]
    total = 0.0
    for term in set(query):
        if term in tf:
            f = tf[term]
            total += stats["idf"].get(term, 0.0) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / stats["avgdl"]))
    return total


def tfidf_vector(stats: dict, text: str) -> dict:
    """sklearn TfidfVectorizer(sublinear_tf=True, norm='l2') with the frozen vocabulary and idf."""
    counts = Counter(t for t in vi_words(text) if t in stats["vocabulary"])
    weights = {t: (1 + math.log(c)) * stats["idf"][stats["vocabulary"][t]] for t, c in counts.items()}
    norm = math.sqrt(sum(w * w for w in weights.values())) or 1.0
    return {t: w / norm for t, w in weights.items()}


# ---------------------------------------------------------------- e5 on onnxruntime
class E5Onnx:
    def __init__(self, root: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(root / TOKENIZER))
        self.tokenizer.enable_truncation(512)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(root / ONNX), options, providers=["CPUExecutionProvider"])
        self.cache: dict[str, np.ndarray] = {}

    def encode(self, texts: list[str], prefix: str, batch_size: int = 32) -> np.ndarray:
        """Mean-pooled, L2-normalized embeddings (as sentence-transformers does for e5), cached per text."""
        keys = [prefix + t for t in texts]
        missing = sorted({k for k in keys if k not in self.cache}, key=len)
        for start in range(0, len(missing), batch_size):
            batch = missing[start:start + batch_size]
            encoded = self.tokenizer.encode_batch(batch)
            ids = np.array([e.ids for e in encoded], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
            hidden = self.session.run(None, {"input_ids": ids, "attention_mask": mask})[0]
            pooled = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            self.cache.update(zip(batch, pooled.astype(np.float32)))
        return np.stack([self.cache[k] for k in keys])


# ---------------------------------------------------------------- postings
def posting_jd_text(posting: dict) -> str | None:
    """Rebuild the training `jd_text` from a JobApply posting; None if it is not in the Vietnamese format."""
    body = "\n".join([posting.get("description", ""), posting.get("requirements", "")])
    if not STRUCTURED.search(body):
        return None
    lines = {"Vị trí": posting["title"].strip().lower()}
    for line in body.split("\n"):
        label, sep, value = line.partition(": ")
        if sep and label in JD_LABELS and value.strip():
            lines[label] = value.strip()
    return "\n".join(f"{label}: {lines[label]}" for label in JD_LABELS if label in lines)


def features(cv_text: str, jd_texts: list[str], bundle: dict, encoder: E5Onnx) -> tuple[list[dict], list[dict]]:
    """The 7 TEXT_FEATURES of vn_matching_eval for one CV against many JDs, plus matched/missing skills."""
    ci = cv_fields(cv_text)
    jds = [jd_fields(t) for t in jd_texts]
    cv_full = encoder.encode([cv_text], "query: ")[0]
    cv_title = encoder.encode([ci["title"]], "query: ")[0]
    jd_full = encoder.encode(jd_texts, "passage: ")
    jd_title = encoder.encode([j["title"] for j in jds], "passage: ")
    cv_syl, cv_vi = syllables(cv_text), vi_words(cv_text)
    cv_words, cv_skills = set(cv_vi), set(ci["skills"])
    cv_tfidf = tfidf_vector(bundle["tfidf"], cv_text)
    rows, skills = [], []
    for i, (text, ji) in enumerate(zip(jd_texts, jds)):
        jd_skills = sorted(set(ji["skills"]))
        covered = [s for s in jd_skills if all(w in cv_words for w in vi_words(s))]
        jd_tfidf = tfidf_vector(bundle["tfidf"], text)
        rows.append({
            "bm25_syllable": bm25_score(bundle["bm25_syllable"], cv_syl, syllables(text)),
            "bm25_pyvi": bm25_score(bundle["bm25_pyvi"], cv_vi, vi_words(text)),
            "tfidf_pyvi": sum(w * jd_tfidf.get(t, 0.0) for t, w in cv_tfidf.items()),
            "emb_full": float(cv_full @ jd_full[i]),
            "emb_title": float(cv_title @ jd_title[i]),
            "skill_exact": len(cv_skills & set(jd_skills)) / len(jd_skills) if jd_skills else 0.0,
            "skill_cover": len(covered) / len(jd_skills) if jd_skills else 0.0,
        })
        skills.append({"matched": covered, "missing": [s for s in jd_skills if s not in covered]})
    return rows, skills


class VietnameseRanker:
    def __init__(self, root: Path = SERVING, verify: bool = True):
        if verify:
            for name, digest in SHA256.items():
                if sha256(root / name) != digest:
                    raise ValueError(f"Unexpected checksum: {name}")
        self.bundle = joblib.load(root / BUNDLE)
        self.encoder = E5Onnx(root)

    def score_texts(self, cv_text: str, jd_texts: list[str]) -> tuple[np.ndarray, list[dict], list[dict]]:
        rows, skills = features(cv_text, jd_texts, self.bundle, self.encoder)
        x = np.array([[r[f] for f in self.bundle["features"]] for r in rows])
        return self.bundle["model"].predict(x), rows, skills

    def rank(self, text: str, postings: list[dict]) -> list[dict]:
        cv = scrub_personal_sentences(professional_text(text))
        if not cv.strip():
            raise ValueError("CV contains no scorable text after filtering")
        entries = [(p, jd) for p in postings if (jd := posting_jd_text(p))]
        if not entries:
            return []
        gains, rows, skills = self.score_texts(cv, [jd for _, jd in entries])
        result = []
        for (posting, _), gain, row, skill in zip(entries, gains, rows, skills, strict=True):
            result.append({
                "title": posting["title"], "job_id": posting.get("id"),
                # Expected gain is in [0, 2] (No/Potential/Good Fit = 0/1/2); the web shows a 0-1 score.
                "good_fit_score": float(min(max(gain / 2, 0.0), 1.0)), "expected_gain": float(gain),
                "bm25": row["bm25_pyvi"], "e5_cosine": row["emb_full"],
                "required_matched": skill["matched"], "required_missing": skill["missing"],
            })
        return sorted(result, key=lambda r: (-r["good_fit_score"], r["job_id"] or r["title"]))


# ---------------------------------------------------------------- build / check (development only)
def build():
    import shutil

    from huggingface_hub import hf_hub_download

    from scripts.vn_matching_eval import DATA, EMBED_MODEL, OUT, load

    _, jds, pairs = load(DATA)
    train = sorted({p["job_id"] for p in pairs if p["split"] == "train"})
    from sklearn.feature_extraction.text import TfidfVectorizer
    tfidf = TfidfVectorizer(analyzer=vi_words, sublinear_tf=True, min_df=2).fit([jds[j] for j in train])
    ltr = joblib.load(OUT / "ltr-text.joblib")
    bundle = {
        "model": ltr["model"], "features": ltr["features"], "kind": ltr["kind"],
        "bm25_syllable": bm25_stats([syllables(jds[j]) for j in train]),
        "bm25_pyvi": bm25_stats([vi_words(jds[j]) for j in train]),
        "tfidf": {"vocabulary": {t: int(i) for t, i in tfidf.vocabulary_.items()}, "idf": tfidf.idf_.tolist()},
        "train_catalog_size": len(train), "embed_model": EMBED_MODEL,
    }
    SERVING.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, SERVING / BUNDLE)
    shutil.copy(hf_hub_download(EMBED_MODEL, TOKENIZER), SERVING / TOKENIZER)
    for name in SHA256:
        print(f'    {name!r}: "{sha256(SERVING / name)}",')


def check():
    import csv
    from collections import defaultdict

    from scripts.vn_matching_eval import DATA, OUT, evaluate, load

    ranker = VietnameseRanker(verify=False)
    cvs, jds, pairs = load(DATA)
    # 1) ONNX embeddings vs the sentence-transformers cache used in step 4.
    cache = dict(np.load(OUT / "cache" / "emb-intfloat_multilingual-e5-small-passage.npz"))
    sample = sorted(jds)[:300]
    onnx = ranker.encoder.encode([jds[j] for j in sample], "passage: ")
    st = np.stack([cache[hashlib.sha1(jds[j].encode("utf-8")).hexdigest()] for j in sample])
    print(f"embedding parity on {len(sample)} JDs: min cosine {float((onnx * st).sum(1).min()):.6f}, "
          f"max abs diff {float(np.abs(onnx - st).max()):.2e}")
    # 2) Serving features on the test split, scored per CV, vs the step-4 test scores.
    by_cv = defaultdict(list)
    for p in pairs:
        if p["split"] == "test":
            by_cv[p["cv_id"]].append(p)
    rows = []
    for cv_id, items in by_cv.items():
        gains, _, _ = ranker.score_texts(cvs[cv_id]["cv_text"], [jds[p["job_id"]] for p in items])
        rows += [{"cv_id": cv_id, "job_id": p["job_id"], "label": p["label"], "candidate": p["candidate"],
                  "serving": float(g)} for p, g in zip(items, gains)]
    with (OUT / "scores_test.csv").open(encoding="utf-8-sig", newline="") as handle:
        offline = {(r["cv_id"], r["job_id"]): float(r["ltr_text"]) for r in csv.DictReader(handle)}
    for r in rows:
        r["offline"] = offline[(r["cv_id"], r["job_id"])]
    diff = np.array([r["serving"] - r["offline"] for r in rows])
    print(f"score diff serving-offline on {len(rows)} test pairs: mean abs {np.abs(diff).mean():.4f}, "
          f"max abs {np.abs(diff).max():.4f}")
    for key in ("offline", "serving"):
        result = evaluate(rows, lambda r, k=key: r[k])
        print(key, {k: v for k, v in result.items() if not k.startswith("_")})


if __name__ == "__main__":
    {"build": build, "check": check}[sys.argv[1]]()
