"""Generate synthetic, in-memory OCR fixtures. No university material or external files."""

import io

import pymupdf
from PIL import Image, ImageDraw, ImageFont

from app.vision.worker import read_image


def encode(image: Image.Image, fmt: str = "PNG", **options) -> bytes:
    output = io.BytesIO()
    image.save(output, format=fmt, **options)
    return output.getvalue()


def printed(text: str, fmt: str = "PNG") -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page(width=710, height=80 + 40 * text.count("\n"))
        for i, line in enumerate(text.splitlines()):
            page.insert_text((22, 48 + 40 * i), line, fontsize=20)
        image = page.get_pixmap(dpi=180)
        return encode(Image.frombytes("RGB", (image.width, image.height), image.samples), fmt)


def hindi() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page(width=580, height=160)
        page.insert_htmlbox(
            (25, 30, 564, 140), "भारत परीक्षा विज्ञान 12345", css="*{font-size:36pt;}"
        )
        return page.get_pixmap(dpi=180).tobytes("png")


def diagram(direction: str = "right") -> bytes:
    image = Image.new("RGB", (1170, 270), "white")
    pen = ImageDraw.Draw(image)
    for x, label in ((30, "START"), (450, "READ"), (870, "END")):
        pen.rectangle((x, 40, x + 260, 230), outline="black", width=5)
        pen.text(
            (x + 130, 135), label, fill="black", font=ImageFont.load_default(size=49), anchor="mm"
        )
        if x < 870:
            pen.line((x + 290, 135, x + 392, 135), fill="black", width=5)
            if direction == "right":
                pen.polygon([(x + 365, 110), (x + 365, 160), (x + 398, 135)], fill="black")
            elif direction == "left":
                pen.polygon([(x + 310, 110), (x + 310, 160), (x + 285, 135)], fill="black")
    return encode(image)


if __name__ == "__main__":
    for raw, kind in (
        (
            printed(
                "Which constraint stops a child record from referring to a nonexistent parent?"
            ),
            "PNG",
        ),
        (printed("2x + 3 = 11", "JPEG"), "JPEG"),
        (hindi(), "PNG"),
        (printed("1. Explain normalization.\n2. What is a primary key?", "WEBP"), "WEBP"),
        (diagram(), "PNG"),
        (diagram("left"), "PNG"),
    ):
        print(ascii(read_image(raw, kind).model_dump()), flush=True)
