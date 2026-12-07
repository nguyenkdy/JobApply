"""Compare BM25 and MiniLM on published validation pairs (CV as query)."""

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from statistics import mean
from urllib.request import urlopen

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from prepare_matching import CHECKSUMS, DATA, REVISION, content_id, source_file, write_csv

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
GRAPH = "onnx/model_quint8_avx2.onnx"
MODEL_FILES = {
    GRAPH: "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}
PROTOCOLS = ("new_cv", "new_jd")
GAIN = {"No Fit": 0, "Potential Fit": 1, "Good Fit": 2}
WORD = re.compile(r"\w+(?:[+#]+|(?:[.-]\w+)*)", re.UNICODE)


def model_dir(download):
    root = DATA / "models" / MODEL_REV
    for name, checksum in MODEL_FILES.items():
        path = root / name
        if download and not path.exists():
            url = f"https://huggingface.co/{MODEL}/resolve/{MODEL_REV}/{name}?download=true"
            with urlopen(url, timeout=90) as response:
                payload = response.read()
            if hashlib.sha256(payload).hexdigest() != checksum:
                raise ValueError(f"Invalid model download: {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != checksum:
                raise ValueError(f"Invalid model file: {name}")
    return root


def load_texts(pairs):
    texts = {}
    needed = {(r["source"], int(r["record"])): r for r in pairs}
    for source in CHECKSUMS:
        with source_file(source, False).open(encoding="utf-8-sig", newline="") as f:
            for i, raw in enumerate(csv.DictReader(f), 1):
                row = needed.get((source, i))
                if row is None:
                    continue
                for field, column in (("cv_id", "resume_text"), ("jd_id", "job_description_text")):
                    value = " ".join(raw[column].split())
                    if content_id(value) != row[field]:
                        raise ValueError("Source text does not match prepared manifest")
                    texts[row[field]] = value
    return texts


def load_encoder(root):
    tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(root / GRAPH), options, providers=["CPUExecutionProvider"])
    special = [tokenizer.token_to_id(t) for t in ("[CLS]", "[SEP]", "[PAD]")]
    return tokenizer, session, special


def encode(texts, root, batch_size=16, *, runtime=None):
    tokenizer, session, special = runtime or load_encoder(root)
    chunks = []
    for key, value in sorted(texts.items()):
        ids = tokenizer.encode(value, add_special_tokens=False).ids
        if not ids:
            raise ValueError(f"Empty token sequence: {key}")
        for start in range(0, len(ids), 254):
            chunks.append((key, [special[0], *ids[start:start + 254], special[1]]))
    chunks.sort(key=lambda item: len(item[1]))
    sums = defaultdict(lambda: np.zeros(384, dtype=np.float64))
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        tokens = np.full((len(batch), len(batch[-1][1])), special[2], dtype=np.int64)
        masks = np.zeros_like(tokens)
        for i, (_, ids) in enumerate(batch):
            tokens[i, :len(ids)] = ids
            masks[i, :len(ids)] = 1
        inputs = {"input_ids": tokens, "attention_mask": masks, "token_type_ids": np.zeros_like(tokens)}
        hidden = session.run(None, {i.name: inputs[i.name] for i in session.get_inputs()})[0]
        for (key, ids), states in zip(batch, hidden, strict=True):
            sums[key] += states[:len(ids)].mean(axis=0) * (len(ids) - 2)
    vectors = {key: value / np.linalg.norm(value) for key, value in sums.items()}
    if not all(np.isfinite(v).all() for v in vectors.values()):
        raise ValueError("Non-finite embedding")
    return vectors


class BM25:
    def __init__(self, documents):
        self.documents = {key: Counter(WORD.findall(text.casefold())) for key, text in documents.items()}
        df = Counter(term for doc in self.documents.values() for term in doc)
        n = len(documents)
        self.idf = {term: math.log1p((n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}
        avg = mean(doc.total() for doc in self.documents.values())
        self.length_norm = {key: 1.2 * (0.25 + 0.75 * doc.total() / avg) for key, doc in self.documents.items()}

    def score(self, terms, jd):
        doc = self.documents[jd]
        return sum(self.idf[t] * (2.2 * doc[t]) / (doc[t] + self.length_norm[jd]) for t in terms if t in doc)


def metrics(rows, method):
    # Stable, label-independent tie break is shared by both methods.
    ranked = sorted(rows, key=lambda r: (-r[method], r["jd_id"]))
    gains = [GAIN[r["label"]] for r in ranked]
    def dcg(values):
        return sum(g / math.log2(i + 2) for i, g in enumerate(values[:5]))
    return gains[:5].count(2) / gains.count(2), dcg(gains) / dcg(sorted(gains, reverse=True))


def score_pairs(rows, texts, vectors):
    # Index unique postings in the current catalog; fit no label-dependent parameters.
    bm25 = BM25({r["jd_id"]: texts[r["jd_id"]] for r in rows})
    queries = {cv: sorted(set(WORD.findall(texts[cv].casefold()))) for cv in {r["cv_id"] for r in rows}}
    scored = []
    for r in rows:
        cv, jd = r["cv_id"], r["jd_id"]
        row = dict(cv_id=cv, jd_id=jd, label=r["label"], bm25=bm25.score(queries[cv], jd),
                   embedding=float(vectors[cv] @ vectors[jd]))
        scored.append(row)
    return scored


def evaluate(rows, texts, vectors):
    scored = score_pairs(rows, texts, vectors)
    pools = defaultdict(list)
    for row in scored:
        pools[row["cv_id"]].append(row)
    per_cv = []
    for cv, pool in pools.items():
        labels = {r["label"] for r in pool}
        if len(pool) <= 5 or "Good Fit" not in labels or len(labels) == 1:
            continue
        for method in ("bm25", "embedding"):
            recall, ndcg = metrics(pool, method)
            per_cv.append(dict(cv_id=cv, method=method, recall_at_5=recall, ndcg_at_5=ndcg))
    summary = {"pairs": len(rows), "cvs": len(pools), "eligible_cvs": len(per_cv) // 2}
    for method in ("bm25", "embedding"):
        summary[method] = {m: mean(r[m] for r in per_cv if r["method"] == method) for m in ("recall_at_5", "ndcg_at_5")}
    return scored, per_cv, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-model", action="store_true")
    parser.add_argument("--train-scores", action="store_true", help="Prepare training inputs for Logistic Regression.")
    args = parser.parse_args()
    root = model_dir(args.download_model)
    split = "train" if args.train_scores else "validation"
    with (DATA / "prepared/pairs.csv").open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if any(r[p] == split for p in PROTOCOLS)]
    texts = load_texts(rows)
    vectors = encode(texts, root)
    report = dict(dataset_revision=REVISION, model=MODEL, model_revision=MODEL_REV, split="validation")
    out = DATA / "baselines"
    out.mkdir(parents=True, exist_ok=True)
    for p in PROTOCOLS:
        subset = [r for r in rows if r[p] == split]
        if args.train_scores:
            scores = score_pairs(subset, texts, vectors)
            write_csv(out / f"{p}_train_scores.csv", scores, list(scores[0]))
            print(f"{p}: {len(scores)} training pairs")
            continue
        scores, per_cv, report[p] = evaluate(subset, texts, vectors)
        for name, table in (("scores", scores), ("metrics_by_cv", per_cv)):
            write_csv(out / f"{p}_{name}.csv", table, list(table[0]))
    if args.train_scores:
        return
    result = json.dumps(report, indent=2)
    (out / "validation.json").write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
