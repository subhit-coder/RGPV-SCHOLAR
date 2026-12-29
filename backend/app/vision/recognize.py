"""Disposable local image decoder. No web framework, project credentials or file output."""

import io
import json
import re
import sys
import unicodedata
import warnings
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8_000_000
MAX_PIXELS = 16_000_000
MAX_SIDE = 8192
FORMATS = ("JPEG", "PNG", "WEBP")


class Rejected(Exception):
    """Only predefined error codes cross the subprocess boundary."""


def sanitize(data: bytes, expected: str) -> Image.Image:
    if not data or len(data) > MAX_BYTES or expected not in FORMATS:
        raise Rejected("invalid_image")
    if expected == "JPEG" and not data.endswith(b"\xff\xd9"):
        raise Rejected("invalid_image")
    if expected == "PNG" and not data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"):
        raise Rejected("invalid_image")
    if expected == "WEBP" and int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise Rejected("invalid_image")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(data), formats=[expected]) as probe:
                w, h = probe.size
                if min(w, h) < 32 or max(w, h) > MAX_SIDE or w * h > MAX_PIXELS:
                    raise Rejected("dimensions")
                if getattr(probe, "n_frames", 1) != 1:
                    raise Rejected("animated")
                probe.verify()
            with Image.open(io.BytesIO(data), formats=[expected]) as image:
                image.load()
                ImageOps.exif_transpose(image, in_place=True)
                image.thumbnail((2200, 2200), Image.Resampling.LANCZOS)
                # Flatten transparency onto white and copy only pixels to a fresh canvas.
                clean = Image.new("L", image.size, 255)
                rgba = image.convert("RGBA")
                clean.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
                clean = ImageOps.autocontrast(clean)
                clean.info.clear()
                return clean
        except Image.DecompressionBombError, Image.DecompressionBombWarning:
            raise Rejected("dimensions") from None
        except OSError, ValueError, SyntaxError, UnidentifiedImageError:
            raise Rejected("invalid_image") from None


def ocr(canvas: Image.Image, folder: Path) -> str:
    stream = io.BytesIO()
    canvas.convert("RGB").save(stream, format="PNG")
    pix = pymupdf.Pixmap(stream.getvalue())
    pix.set_dpi(200, 200)
    raw = pix.pdfocr_tobytes(language="eng+hin", tessdata=str(folder))
    with pymupdf.open(stream=raw, filetype="pdf") as result:
        text = result[0].get_text("text")
    lines = []
    for line in unicodedata.normalize("NFC", text).splitlines():
        line = "".join(c for c in line if not unicodedata.category(c).startswith("C"))
        if line.strip():
            lines.append(" ".join(line.split()))
    return "\n".join(lines)


def bands(mask: np.ndarray) -> list[tuple[int, int]]:
    transitions = np.diff(np.pad(mask.astype(np.int8), (1, 1)))
    return list(
        zip(
            np.flatnonzero(transitions == 1).tolist(),
            np.flatnonzero(transitions == -1).tolist(),
            strict=True,
        )
    )


def flow(canvas: Image.Image, folder: Path) -> tuple[str, str] | None:
    """Only recognize 2–4 separated boxes on one row with visible right-pointing arrows."""
    w, h = canvas.size
    if w < h * 1.5:
        return None
    ink = np.asarray(canvas) < 120
    vertical = bands(ink.mean(axis=0) > 0.4)
    if len(vertical) not in (4, 6, 8):
        return None
    boxes = []
    for (outer_left, left), (right, outer_right) in zip(vertical[::2], vertical[1::2], strict=True):
        if right - left < 48:
            return None
        horizontal = bands(ink[:, outer_left:outer_right].mean(axis=1) > 0.85)
        if len(horizontal) != 2:
            return None
        (_, top), (bottom, _) = horizontal
        if bottom - top < 40:
            return None
        boxes.append((left + 2, top + 2, right - 2, bottom - 2))
    for a, b in zip(boxes[:-1], boxes[1:], strict=True):
        gap = ink[:, a[2] + 8 : b[0] - 8]
        # A continuous shaft and an arrowhead with its widest part towards the right.
        if gap.shape[1] < 22:
            return "diagram_unclear", ""
        shaft = bands(gap[gap.sum(axis=1).argmax()])
        if len(shaft) != 1 or shaft[0][1] - shaft[0][0] < 0.6 * gap.shape[1]:
            return "diagram_unclear", ""
        start, end = shaft[0]
        widths = gap[:, start:end].sum(axis=0)
        mid = len(widths) // 2
        peak = int(widths.argmax())
        if (
            not mid < peak < len(widths) - 3
            or widths[-1] * 2 >= widths[peak]
            or widths[peak] < max(8, 2 * widths[:mid].max())
        ):
            return "diagram_unclear", ""
    labels = []
    for box in boxes:
        label = ocr(canvas.crop(box), folder).strip()
        if not re.fullmatch(r"[\w][\w ]{0,39}", label):
            return "diagram_unclear", ""
        labels.append(label)
    return "flow", " -> ".join(labels)


def recognize(data: bytes, expected: str, folder: Path) -> dict:
    canvas = sanitize(data, expected)
    try:
        if canvas.getextrema()[0] == canvas.getextrema()[1]:
            return {"kind": "text", "text": ""}
        kind, text = flow(canvas, folder) or ("text", ocr(canvas, folder))
        if len(text) > 1500:
            return {"kind": "too_long", "text": ""}
        return {"kind": kind, "text": text}
    finally:
        canvas.close()


if __name__ == "__main__":
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        payload = recognize(sys.stdin.buffer.read(MAX_BYTES + 1), sys.argv[1], Path(sys.argv[2]))
    except Rejected as exc:
        payload = {"error": str(exc)}
    except Exception:
        payload = {"error": "recognition_failed"}
    sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
