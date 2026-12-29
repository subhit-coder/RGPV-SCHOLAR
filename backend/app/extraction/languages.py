"""Install or verify two pinned Tesseract language packs for local OCR."""

import argparse
import hashlib
import os
import tempfile
from pathlib import Path

import httpx2

from app.core.config import REPO_ROOT

COMMIT = "87416418657359cb625c412a48b6e1d6d41c29bd"
DATA = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "hin": "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825",
}


def directory() -> Path:
    return Path(os.getenv("SCHOLAR_TESSDATA") or REPO_ROOT / ".tools" / "tessdata").resolve()


def verify_models(path: Path, *, install: bool = False) -> None:
    for lang, expected in DATA.items():
        file = path / f"{lang}.traineddata"
        if install and not file.exists():
            path.mkdir(parents=True, exist_ok=True)
            url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{COMMIT}/{file.name}"
            result = httpx2.get(url, timeout=45, follow_redirects=False, trust_env=False)
            if result.status_code != 200 or hashlib.sha256(result.content).hexdigest() != expected:
                raise ValueError("Unexpected OCR data")
            with tempfile.NamedTemporaryFile(dir=path, delete=False) as temp:
                temp.write(result.content)
            Path(temp.name).replace(file)
        if (
            file.stat().st_size > 6 * 1024 * 1024
            or hashlib.sha256(file.read_bytes()).hexdigest() != expected
        ):
            raise ValueError("Invalid OCR data")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--install", action="store_true", help="Fetch missing official language files"
    )
    args = parser.parse_args()
    try:
        verify_models(directory(), install=args.install)
    except OSError, ValueError, httpx2.HTTPError:
        print("English or Hindi OCR data missing or invalid. Check SCHOLAR_TESSDATA.")
        raise SystemExit(1) from None
    print("English and Hindi Tesseract models verified.")
