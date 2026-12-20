"""Lightweight multilingual-e5-small ONNX Runtime encoder for offline training and production serving."""

import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_DIR = ROOT / "data" / "vietnam-jobs" / "serving"


class E5OnnxEncoder:
    """CPU-optimized multilingual-e5-small encoder with dynamic length-sorted batching."""

    def __init__(self, model_dir: Path | str | None = None, intra_threads: int | None = None):
        mdir = Path(model_dir or os.getenv("VI_MODEL_DIR") or DEFAULT_MODEL_DIR)
        self.model_dir = mdir
        self.tokenizer = Tokenizer.from_file(str(mdir / "tokenizer.json"))
        self.pad_id = self.tokenizer.token_to_id("<pad>")
        if self.pad_id is None:
            self.pad_id = 1

        opts = ort.SessionOptions()
        threads = intra_threads or max(2, min(8, (os.cpu_count() or 4)))
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(mdir / "e5-small.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.input_names = [inp.name for inp in self.session.get_inputs()]

    def encode_prefixed(
        self,
        prefixed_texts: list[str],
        *,
        max_length: int = 384,
        batch_size: int = 48,
    ) -> np.ndarray:
        """Encode already-prefixed ('query: ...' or 'passage: ...') strings into L2-normalized float32 vectors."""
        if not prefixed_texts:
            return np.zeros((0, 384), dtype=np.float32)

        # Deduplicate identical strings so repeated clauses/chunks encode once.
        unique_texts = []
        index_map = []
        seen = {}
        for t in prefixed_texts:
            idx = seen.get(t)
            if idx is None:
                idx = len(unique_texts)
                seen[t] = idx
                unique_texts.append(t)
            index_map.append(idx)

        encoded = [self.tokenizer.encode(t).ids[:max_length] for t in unique_texts]
        # Ensure non-empty token list
        for i, ids in enumerate(encoded):
            if not ids:
                encoded[i] = [0, 2]

        order = sorted(range(len(encoded)), key=lambda i: len(encoded[i]))
        out_unique = np.empty((len(unique_texts), 384), dtype=np.float32)

        for start in range(0, len(order), batch_size):
            batch_idx = order[start : start + batch_size]
            max_tok = max(len(encoded[i]) for i in batch_idx)
            # Dynamic batch size adjustment for longer sequences to keep cache locality high
            input_ids = np.full((len(batch_idx), max_tok), self.pad_id, dtype=np.int64)
            attn_mask = np.zeros((len(batch_idx), max_tok), dtype=np.int64)
            for row_i, orig_i in enumerate(batch_idx):
                ids = encoded[orig_i]
                input_ids[row_i, : len(ids)] = ids
                attn_mask[row_i, : len(ids)] = 1

            feed = {"input_ids": input_ids, "attention_mask": attn_mask}
            if "token_type_ids" in self.input_names:
                feed["token_type_ids"] = np.zeros_like(input_ids)
            hidden = self.session.run(None, {k: feed[k] for k in self.input_names})[0]
            mask_f = attn_mask[..., None].astype(np.float32)
            pooled = (hidden * mask_f).sum(axis=1) / np.maximum(mask_f.sum(axis=1), 1e-9)
            norms = np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            out_unique[batch_idx] = (pooled / norms).astype(np.float32)

        return out_unique[np.asarray(index_map, dtype=np.int64)]

