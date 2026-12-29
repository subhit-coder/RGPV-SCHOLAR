"""Lease one PDF at a time and keep Storage and OCR outside database transactions."""

import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.core.config import Settings
from app.db.session import build_engine
from app.extraction.languages import directory, verify_models
from app.storage.client import Storage, StorageError
from app.storage.validation import parser_environment

PARSER = Path(__file__).with_name("parse_pdf.py")
PARSER_ERRORS = {
    "invalid_pdf",
    "ocr_error",
    "ocr_unavailable",
    "text_limit",
    "render_limit",
    "no_text",
}
SAVE = sa.text("SELECT scholar.save_extraction(:job,:attempt,:pages)").bindparams(
    sa.bindparam("pages", type_=JSONB)
)


@dataclass(frozen=True)
class Lease:
    job_id: UUID
    version_id: UUID
    attempt: int
    ticket_id: UUID
    checksum: str
    byte_size: int
    page_count: int


class ExtractionError(Exception):
    """Only allow predefined error codes to leave the parser boundary."""


def extract(data: bytes, expected: int) -> list[dict]:
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(PARSER), str(directory())],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=parser_environment(),
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise ExtractionError("parser_timeout") from None
    except OSError:
        raise ExtractionError("worker_error") from None
    if proc.returncode or len(proc.stdout) > 8 * 1024 * 1024:
        raise ExtractionError("worker_error")
    try:
        rows = json.loads(proc.stdout.decode("utf8"))
    except ValueError, RecursionError:
        raise ExtractionError("worker_error") from None
    if isinstance(rows, dict):
        code = rows.get("error")
        raise ExtractionError(
            code if isinstance(code, str) and code in PARSER_ERRORS else "worker_error"
        )
    if not isinstance(rows, list) or len(rows) != expected or not 1 <= expected <= 500:
        raise ExtractionError("invalid_pages")
    readable = False
    for index, page in enumerate(rows, 1):
        if (
            not isinstance(page, dict)
            or set(page) != {"raw_text", "cleaned_text", "used_ocr", "page_number"}
            or type(page["page_number"]) is not int
            or page["page_number"] != index
            or type(page["used_ocr"]) is not bool
            or any(
                not isinstance(page[key], str) or len(page[key]) > 200000 or "\0" in page[key]
                for key in ("raw_text", "cleaned_text")
            )
        ):
            raise ExtractionError("invalid_pages")
        readable |= any(c.isalnum() for c in page["cleaned_text"])
    if not readable:
        raise ExtractionError("no_text")
    return rows


def claim(engine: sa.Engine, only_job: UUID | None = None) -> Lease | None:
    with engine.begin() as conn:
        row = (
            conn.execute(
                sa.text("SELECT * FROM scholar.claim_extraction(CAST(:job AS uuid))"),
                {"job": only_job},
            )
            .mappings()
            .one_or_none()
        )
        return Lease(**row) if row else None


def fail(engine: sa.Engine, lease: Lease, code: str) -> str:
    with engine.begin() as conn:
        return (
            conn.scalar(
                sa.text("SELECT scholar.fail_extraction(:job,:attempt,:code)"),
                {"job": lease.job_id, "attempt": lease.attempt, "code": code},
            )
            or "stale"
        )


def save(engine: sa.Engine, lease: Lease, pages: list[dict]) -> str:
    with engine.begin() as conn:
        saved = conn.scalar(SAVE, {"job": lease.job_id, "attempt": lease.attempt, "pages": pages})
        return "review_required" if saved else "stale"


def process_one(engine: sa.Engine, storage: Storage, only_job: UUID | None = None) -> str:
    lease = claim(engine, only_job)
    if lease is None:
        return "idle"
    try:
        storage.ensure_bucket()
        data = storage.download(lease.ticket_id, lease.checksum, lease.byte_size)
        pages = extract(data, lease.page_count)
        return save(engine, lease, pages)
    except StorageError:
        return fail(engine, lease, "storage_error")
    except ExtractionError as exc:
        return fail(engine, lease, str(exc))
    except sa.exc.DataError:
        return fail(engine, lease, "invalid_pages")
    except Exception:
        # A failed acknowledgement cannot overwrite a committed or superseded attempt.
        return fail(engine, lease, "worker_error")


def run(settings: Settings, *, check: bool, once: bool) -> int:
    if (settings.supabase_db_user or "").partition(".")[0] != "scholar_worker":
        print("Use the dedicated scholar_worker login.")
        return 2
    verify_models(directory())
    storage = Storage(settings)
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.connect() as conn:
            if not conn.scalar(
                sa.text("""
                SELECT current_user='scholar_worker'
                  AND has_function_privilege(current_user,
                      'scholar.claim_extraction(uuid)','EXECUTE')
                  AND NOT has_table_privilege(current_user,'scholar.document_pages','SELECT')
            """)
            ):
                print("Worker privileges do not match.")
                return 2
        storage.ensure_bucket()
        print("Worker login, private bucket and OCR models verified.", flush=True)
        if check:
            return 0
        while True:
            try:
                result = process_one(engine, storage)
            except sa.exc.SQLAlchemyError:
                result = "database_error"
            if once or result != "idle":
                print(f"Extraction status: {result}", flush=True)
            if once:
                return 0 if result in {"idle", "review_required"} else 1
            if result in {"database_error", "idle"}:
                time.sleep(10 if result == "database_error" else 5)
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="Verify dependencies without claiming work"
    )
    mode.add_argument("--once", action="store_true", help="Process at most one ready PDF")
    args = parser.parse_args()
    try:
        return run(Settings(), check=args.check, once=args.once)
    except KeyboardInterrupt:
        return 130
    except OSError, ValueError:
        print("Check worker settings and verified OCR models.")
    except StorageError:
        print("Check private Storage and the associated development key.")
    except Exception:
        print("Worker unavailable. Verify database access and migration status.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
