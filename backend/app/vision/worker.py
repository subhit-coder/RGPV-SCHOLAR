"""Send bounded bytes to a single-use OCR process and expose safe errors only."""

import json
import subprocess
import sys
from pathlib import Path

from fastapi import HTTPException

from app.extraction.languages import directory, verify_models
from app.storage.validation import parser_environment
from app.vision.schemas import Recognition

PARSER = Path(__file__).with_name("recognize.py")
MAX_BYTES = 8_000_000
FORMATS = {
    "image/png": ("PNG", (".png",), b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": ("JPEG", (".jpg", ".jpeg"), b"\xff\xd8\xff"),
    "image/webp": ("WEBP", (".webp",), b"RIFF"),
}


def check_image(name: str, mime: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Image exceeds 8 MB")
    if not name or len(name) > 255 or any(c in name for c in ("/", "\\", "\x00", "\n", "\r")):
        raise HTTPException(422, "Invalid image filename")
    spec = FORMATS.get(mime.casefold())
    if (
        not spec
        or not name.casefold().endswith(spec[1])
        or not data.startswith(spec[2])
        or spec[0] == "WEBP"
        and data[8:12] != b"WEBP"
    ):
        raise HTTPException(415, "Use one JPEG, PNG or WebP image with matching type")
    return spec[0]


def read_image(data: bytes, expected: str) -> Recognition:
    try:
        folder = directory()
        verify_models(folder)
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(PARSER), expected, str(folder)],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=parser_environment(),
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode or len(proc.stdout) > 12000:
            raise ValueError("Invalid OCR result")
        result = json.loads(proc.stdout.decode("utf8"))
        if isinstance(result, dict) and result.get("error") in (
            "dimensions",
            "animated",
            "invalid_image",
        ):
            raise HTTPException(
                422, "Use a valid still image, 32–8192 pixels per side and at most 16 MP"
            )
        return Recognition.model_validate(result)
    except subprocess.TimeoutExpired:
        raise HTTPException(503, "Image recognition timed out. Try a smaller crop.") from None
    except OSError, ValueError, RecursionError:
        raise HTTPException(503, "Local image recognition unavailable") from None
