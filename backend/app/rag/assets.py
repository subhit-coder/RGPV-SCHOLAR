"""Install pinned public Qwen3 files explicitly. Serving never downloads a model."""

import argparse
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

from app.core.config import REPO_ROOT
from app.indexing.assets import verify

REPO = "onnx-community/Qwen3-0.6B-ONNX-OPT"
COMMIT = "4799e655597b49210adb5c1ebe5b9d3bd04005a0"
MODEL = "Qwen3-0.6B-ONNX-OPT-q4"
FILES = {
    "tokenizer.json": (
        9117036,
        "40ae5d1ee027b985684a3bbeef4ee16b2b5697d1d90658bec5bc5d2a73018bd7",
    ),
    "onnx/model_q4.onnx": (
        369635,
        "be5f0d8d03ac387bdd2d2582e4e114ca3c23a44b70bf03be609844542107745c",
    ),
    "onnx/model_q4.onnx_data": (
        403007488,
        "22f7763f31c1be426affc5b14cc37aa9c1c48e29d8ff043551a20606bd105e0f",
    ),
}


def directory() -> Path:
    return Path(os.getenv("SCHOLAR_RAG_DIR") or REPO_ROOT / ".tools" / "rag" / COMMIT).resolve()


def prepare(root: Path, *, install: bool = False) -> None:
    for name, (size, digest) in FILES.items():
        dest = root / name
        if install and not dest.exists():
            print("Downloading", name, flush=True)
            dest.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
                tmp = Path(staging) / "download"
                url = f"https://huggingface.co/{REPO}/resolve/{COMMIT}/{name}"
                with urlopen(url, timeout=120) as reply, tmp.open("wb") as out:
                    if reply.status != 200 or not reply.url.startswith("https://"):
                        raise ValueError("Invalid download")
                    while block := reply.read(1024 * 1024):
                        if out.tell() + len(block) > size:
                            raise ValueError("Oversized file")
                        out.write(block)
                verify(tmp, size, digest)
                tmp.replace(dest)
        verify(dest, size, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    try:
        prepare(directory(), install=args.install)
    except (OSError, ValueError) as exc:
        print("RAG assets unavailable or invalid", type(exc).__name__, getattr(exc, "code", ""))
        raise SystemExit(1) from None
    print("Qwen3 Q4 and tokenizer verified.")
