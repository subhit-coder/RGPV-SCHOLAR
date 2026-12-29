"""Local CPU adapter. Token counting and inference use the same tokenizer and prefixes."""

from pathlib import Path
from typing import Protocol

import numpy as np

from app.indexing.assets import DIM, prepare

MAX_TOKENS = 512
BATCH = 4


class Encoder(Protocol):
    def count(self, body: str) -> int: ...
    def embed_passages(self, bodies: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def normalized_mean(hidden: np.ndarray, mask: np.ndarray) -> list[list[float]]:
    if hidden.shape != (*mask.shape, DIM) or not np.isfinite(hidden).all():
        raise ValueError("Invalid hidden states")
    lengths = mask.sum(axis=1, keepdims=True)
    if (lengths <= 0).any():
        raise ValueError("Empty sequence")
    mean = (hidden * mask[:, :, None]).sum(axis=1) / lengths
    norm = np.linalg.norm(mean, axis=1, keepdims=True)
    if not np.isfinite(norm).all() or (norm < 1e-8).any():
        raise ValueError("Invalid vector")
    return (mean / norm).astype(np.float32).tolist()


class LocalE5:
    def __init__(self, root: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        prepare(root)
        spec = Tokenizer.from_file(str(root / "tokenizer.json"))
        spec.padding = None
        spec.truncation = None
        self.tokenizer = spec.compile()
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = 2
        settings.inter_op_num_threads = 1
        settings.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(root / "onnx/model_int8.onnx"),
            sess_options=settings,
            providers=["CPUExecutionProvider"],
        )

    def count(self, body: str) -> int:
        return len(self.tokenizer.encode("passage: " + body).ids)

    def query_tokens(self, text: str) -> int:
        return len(self.tokenizer.encode("query: " + text).ids)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not 1 <= len(texts) <= BATCH:
            raise ValueError("Invalid batch")
        rows = [self.tokenizer.encode(x).ids for x in texts]
        length = max(map(len, rows))
        if length > MAX_TOKENS:
            raise ValueError("Refusing silent truncation")
        ids = np.full((len(rows), length), 1, dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, row in enumerate(rows):
            ids[i, : len(row)] = row
            mask[i, : len(row)] = 1
        output = self.session.run(
            ["last_hidden_state"],
            {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
        )
        return normalized_mean(output[0], mask)

    def embed_passages(self, bodies: list[str]) -> list[list[float]]:
        if any(not x.strip() for x in bodies):
            raise ValueError("Empty passage")
        return self._embed(["passage: " + text for text in bodies])

    def embed_query(self, text: str) -> list[float]:
        if not text.strip() or len(text) > 3000:
            raise ValueError("Invalid query")
        return self._embed(["query: " + text])[0]
