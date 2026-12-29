"""Run as a disposable interpreter with the PDF on stdin. No network or database calls."""

import re
import sys

import pymupdf

ACTIVE = re.compile(r"/(?:JS|JavaScript|Launch|EmbeddedFile|RichMedia|SubmitForm|ImportData|XFA)\b")


def inspect(data: bytes) -> int:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if not doc.is_pdf or doc.needs_pass or doc.is_repaired or doc.embfile_count():
            return 0
        if not 1 <= doc.page_count <= 500 or doc.xref_length() > 40000:
            return 0
        for ref in range(1, doc.xref_length()):
            if ACTIVE.search(doc.xref_object(ref, compressed=True)):
                return 0
        for page in doc:
            if page.rect.is_empty or page.rect.is_infinite:
                return 0
        return doc.page_count


if __name__ == "__main__":
    try:
        pymupdf.TOOLS.mupdf_display_errors(False)
        pymupdf.TOOLS.mupdf_display_warnings(False)
        pages = inspect(sys.stdin.buffer.read(6 * 1024 * 1024 + 1))
    except Exception:
        pages = 0
    print(pages)
