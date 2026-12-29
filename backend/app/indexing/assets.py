"""Install the reviewed, checksum-pinned CPU model. Inference never downloads files."""

import argparse
import hashlib
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

from app.core.config import REPO_ROOT

MODEL = "Xenova/multilingual-e5-small"
COMMIT = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
DIM = 384
# Model revision includes encoding and pooling choices for future query compatibility.
REVISION = COMMIT + "-int8-mean-l2-v1"
PROVIDER = "onnx-cpu"
FILES = {
    "tokenizer.json": (
        17082730,
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    ),
    "onnx/model_int8.onnx": (
        118054593,
        "4d24e2bc01a447951524466ef533e52944bf48509e6552810bcee1a2711cb02c",
    ),
}


def directory() -> Path:
    path = os.getenv("SCHOLAR_EMBEDDING_DIR")
    return Path(path or REPO_ROOT / ".tools" / "embeddings" / COMMIT).resolve()


def verify(path: Path, size: int, digest: str) -> None:
    if path.stat().st_size != size:
        raise ValueError("Embedding model size mismatch")
    with path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
            raise ValueError("Embedding model checksum mismatch")


def prepare(root: Path, *, install: bool = False) -> None:
    for name, (size, digest) in FILES.items():
        target = root / name
        if install and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as work:
                tmp = Path(work) / "download"
                with (
                    urlopen(
                        f"https://huggingface.co/{MODEL}/resolve/{COMMIT}/{name}", timeout=90
                    ) as reply,
                    tmp.open("wb") as stream,
                ):
                    if reply.status != 200 or not reply.url.startswith("https://"):
                        raise ValueError("Model unavailable")
                    while block := reply.read(1024 * 1024):
                        if stream.tell() + len(block) > size:
                            raise ValueError("Oversized model")
                        stream.write(block)
                verify(tmp, size, digest)
                tmp.replace(target)
        verify(target, size, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="Download missing pinned assets")
    args = parser.parse_args()
    try:
        prepare(directory(), install=args.install)
    except (OSError, ValueError) as exc:
        print(
            "Embedding files unavailable or invalid.", type(exc).__name__, getattr(exc, "code", "")
        )
        raise SystemExit(1) from None
    print("Tokenizer and INT8 model verified.")
