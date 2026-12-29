"""Bounded subprocess. Accept one PDF on stdin and emit only structured page data."""

import json
import math
import re
import sys
import unicodedata
from pathlib import Path

import pymupdf

MAX_INPUT = 6 * 1024 * 1024
MAX_OUTPUT = 8 * 1024 * 1024
MAX_PAGE = 200000
MAX_PIXELS = 12000000


class Rejected(Exception):
    pass


def clean(raw: str) -> str:
    text = unicodedata.normalize("NFC", raw.replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]", "", text)
    lines = [line.rstrip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def read_page(page: pymupdf.Page, tessdata: Path) -> dict:
    # Reconstructing lines from glyph positions can split Devanagari conjuncts.
    raw = page.get_text("text")
    if len(raw) > MAX_PAGE:
        raise Rejected("text_limit")
    area = page.rect.get_area()
    if not math.isfinite(area) or area <= 0:
        raise Rejected("invalid_pdf")
    # A scanned sheet can include a small selectable header. Preserve legible digital text.
    visible = sum(c.isalnum() for c in raw)
    images = page.get_image_info()
    bad = raw.count("\ufffd") > max(2, visible // 8)
    full = not visible or bad
    large_image = any(pymupdf.Rect(im["bbox"]).get_area() >= 0.2 * area for im in images)
    use_ocr = bad or large_image or (not visible and bool(images or page.get_drawings()))
    if use_ocr:
        dpi = min(240, int(72 * math.sqrt(MAX_PIXELS / area)))
        if dpi < 90 or max(page.rect.width, page.rect.height) * dpi / 72 > 10000:
            raise Rejected("render_limit")
        if not all((tessdata / f"{code}.traineddata").is_file() for code in ("eng", "hin")):
            raise Rejected("ocr_unavailable")
        try:
            textpage = page.get_textpage_ocr(
                language="eng+hin", dpi=dpi, full=full, tessdata=str(tessdata)
            )
            recognized = page.get_text("text", textpage=textpage)
        except Exception:
            raise Rejected("ocr_error") from None
        if recognized.strip():
            raw = recognized
    raw = raw.replace("\x00", "")
    if len(raw) > MAX_PAGE:
        raise Rejected("text_limit")
    return {
        "page_number": page.number + 1,
        "raw_text": raw,
        "cleaned_text": clean(raw),
        "used_ocr": use_ocr,
    }


def parse(data: bytes, tessdata: Path) -> bytes:
    if len(data) > MAX_INPUT or not data.startswith(b"%PDF-"):
        raise Rejected("invalid_pdf")
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if not doc.is_pdf or doc.needs_pass or doc.is_repaired or not 1 <= doc.page_count <= 500:
            raise Rejected("invalid_pdf")
        rows = []
        total = 2
        readable = False
        for page in doc:
            result = read_page(page, tessdata)
            readable |= any(c.isalnum() for c in result["cleaned_text"])
            row = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf8")
            total += len(row) + 1
            if total > MAX_OUTPUT:
                raise Rejected("text_limit")
            rows.append(row)
        if not readable:
            raise Rejected("no_text")
    return b"[" + b",".join(rows) + b"]"


if __name__ == "__main__":
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        output = parse(sys.stdin.buffer.read(MAX_INPUT + 1), Path(sys.argv[1]))
    except Rejected as exc:
        output = json.dumps({"error": str(exc)}).encode()
    except Exception:
        output = b'{"error":"invalid_pdf"}'
    sys.stdout.buffer.write(output)
