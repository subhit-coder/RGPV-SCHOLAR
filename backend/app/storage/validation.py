"""Bounded upload validation. Keep untrusted PDF parsing out of API threads."""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.storage.client import LIMIT, PDF


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["syllabus", "exam", "notes"]
    title: str = Field(min_length=1, max_length=240)
    rights: str = Field(min_length=12, max_length=1000)
    source_url: str | None = Field(default=None, max_length=2048)
    document_id: UUID | None = None

    @field_validator("title", "rights", "source_url")
    @classmethod
    def no_controls(cls, value: str | None) -> str | None:
        if value is not None and re.search(r"[\x00-\x1f\x7f]", value):
            raise ValueError("Control characters are not accepted")
        return value

    @field_validator("source_url")
    @classmethod
    def public_reference(cls, url: str | None) -> str | None:
        if url is None:
            return None
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.port not in {None, 443}
            or parts.username is not None
            or parts.password is not None
            or parts.fragment
            or "\\" in url
            or any(c.isspace() for c in url)
            or (parts.query and not re.fullmatch(r"Filepath=[A-Za-z0-9%+_./-]+", parts.query))
        ):
            raise ValueError("Provide a public HTTPS reference without embedded credentials")
        return url


def check_file(filename: str, mime: str, data: bytes) -> None:
    if len(data) > LIMIT:
        raise HTTPException(413, "Maximum PDF size is 6 MiB")
    if (
        not filename.lower().endswith(".pdf")
        or len(filename) > 200
        or re.search(r"[/\\:\x00-\x1f]", filename)
        or mime != PDF
    ):
        raise HTTPException(415, "Expected a PDF file")
    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", data) or not data.rstrip().endswith(b"%%EOF"):
        raise HTTPException(422, "Invalid PDF structure")


def parser_environment() -> dict[str, str]:
    # Pass an allowlist of OS settings. No database or Storage credentials go to the parser.
    return {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "TMPDIR",
            "LOCALAPPDATA",
            "USERPROFILE",
            "HOME",
        }
    }


def page_count(data: bytes) -> int:
    try:
        parsed = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).with_name("pdf_probe.py"))],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15,
            env=parser_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(422, "PDF validation timed out") from None
    except OSError:
        raise HTTPException(503, "PDF validator unavailable") from None
    if parsed.returncode or not parsed.stdout.strip().isdigit():
        raise HTTPException(503, "PDF validator unavailable")
    pages = int(parsed.stdout)
    if not 1 <= pages <= 500:
        raise HTTPException(422, "PDF is damaged, protected, unsupported or exceeds 500 pages")
    return pages
