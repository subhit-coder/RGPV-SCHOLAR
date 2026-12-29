"""Greedy CPU decoding for the pinned non-thinking Qwen3 ONNX export."""

from dataclasses import dataclass
from time import monotonic
from typing import Protocol

import numpy as np

from app.rag import assets

MAX_INPUT = 2048
MAX_OUTPUT = 192
SECONDS = 40


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int


class Model(Protocol):
    def count(self, system: str, user: str) -> int: ...
    def generate(self, system: str, user: str, *, limit: int = MAX_OUTPUT) -> Completion: ...


class LocalQwen:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        root = assets.directory()
        assets.prepare(root)
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json")).compile()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        options.enable_cpu_mem_arena = True
        self.session = ort.InferenceSession(
            str(root / "onnx/model_q4.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.cache = [i.name for i in self.session.get_inputs() if i.name.startswith("past_")]
        outputs = [o.name for o in self.session.get_outputs()]
        if len(self.cache) != 56 or outputs != [
            "logits",
            *(k.replace("past_key_values.", "present.") for k in self.cache),
        ]:
            raise ValueError("Incompatible model cache")

    def _ids(self, system: str, user: str) -> list[int]:
        # Match the model's non-thinking chat template. User content is JSON-escaped upstream.
        if "<|" in user or "<|" in system:
            raise ValueError("Invalid control token")
        text = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n"
            '<|im_start|>assistant\n<think>\n\n</think>\n\n{"source":'
        )
        return self.tokenizer.encode(text).ids

    def count(self, system: str, user: str) -> int:
        return len(self._ids(system, user))

    def generate(self, system: str, user: str, *, limit: int = MAX_OUTPUT) -> Completion:
        ids = self._ids(system, user)
        if len(ids) > MAX_INPUT or not 1 <= limit <= MAX_OUTPUT:
            raise ValueError("Input token budget exceeded")
        deadline = monotonic() + SECONDS
        inputs = {
            "input_ids": np.array([ids], dtype=np.int64),
            "num_logits_to_keep": np.array(1, dtype=np.int64),
            **dict.fromkeys(self.cache, np.empty((1, 8, 0, 128), dtype=np.float32)),
        }
        generated = []
        for _ in range(limit):
            if monotonic() > deadline:
                raise TimeoutError
            inputs["attention_mask"] = np.ones((1, len(ids) + len(generated)), dtype=np.int64)
            logits, *past = self.session.run(None, inputs)
            scores = logits[0, -1]
            if not np.isfinite(scores).all():
                raise ValueError("Invalid logits")
            token = int(scores.argmax())
            if token in (151643, 151645):
                return Completion(
                    '{"source":' + self.tokenizer.decode(generated), len(ids), len(generated) + 1
                )
            if token >= 151643:
                raise ValueError("Unexpected control token")
            generated.append(token)
            inputs.update(zip(self.cache, past, strict=True))
            inputs["input_ids"] = np.array([[token]], dtype=np.int64)
        # Never try to parse a truncated completion.
        return Completion("", len(ids), limit)
