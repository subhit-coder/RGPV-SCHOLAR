"""Isolated CPU inference between short PostgreSQL transactions."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.core.config import Settings
from app.db.session import build_engine
from app.indexing import assets
from app.storage.validation import parser_environment

SAVE = sa.text("SELECT scholar.save_index(:job,:attempt,:batch,:elapsed)").bindparams(
    sa.bindparam("batch", type_=JSONB)
)
MODEL_KEY = (assets.PROVIDER, assets.MODEL, assets.REVISION, assets.DIM)


class ProcessingError(Exception):
    """Fixed database error codes only."""


def infer(sections: list[dict]) -> list[dict]:
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("inference.py")),
                str(assets.directory()),
            ],
            input=json.dumps(sections, ensure_ascii=False, default=str).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=300,
            env=parser_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise ProcessingError("inference_timeout") from None
    if result.returncode:
        raise ProcessingError("input_limit" if result.returncode == 2 else "worker_error")
    if len(result.stdout) > 8 * 1024 * 1024:
        raise ProcessingError("invalid_output")
    try:
        batch = json.loads(result.stdout)
        if not isinstance(batch, list) or not 1 <= len(batch) <= 512:
            raise ValueError
        for row in batch:
            vec = row["vector"]
            if (
                len(vec) != assets.DIM
                or not all(math.isfinite(v) for v in vec)
                or abs(math.hypot(*vec) - 1) > 1e-4
            ):
                raise ValueError
        return batch
    except ValueError, TypeError, KeyError, OverflowError:
        raise ProcessingError("invalid_output") from None


def claim(engine: sa.Engine, job: UUID | None = None) -> dict | None:
    with engine.begin() as conn:
        return conn.scalar(sa.text("SELECT scholar.claim_index(CAST(:job AS uuid))"), {"job": job})


def finish(engine: sa.Engine, lease: dict, batch: list[dict], elapsed: int) -> str:
    with engine.begin() as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout = '4s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '45s'")
        return conn.scalar(
            SAVE,
            dict(job=UUID(lease["job_id"]), attempt=lease["attempt"], batch=batch, elapsed=elapsed),
        )


def fail(engine: sa.Engine, lease: dict, code: str) -> str:
    with engine.begin() as conn:
        return (
            conn.scalar(
                sa.text("SELECT scholar.fail_index(:job,:attempt,:code)"),
                dict(job=UUID(lease["job_id"]), attempt=lease["attempt"], code=code),
            )
            or "stale"
        )


def process_one(engine: sa.Engine, only_job: UUID | None = None) -> str:
    lease = claim(engine, only_job)
    if not lease:
        return "idle"
    if lease.get("failed"):
        return "failed"
    key = tuple(lease[k] for k in ("provider", "model_name", "revision", "dimensions"))
    if key != MODEL_KEY:
        return fail(engine, lease, "model_mismatch")
    start = time.monotonic()
    try:
        batch = infer(lease["sections"])
        return finish(engine, lease, batch, int(1000 * (time.monotonic() - start)))
    except ProcessingError as exc:
        return fail(engine, lease, str(exc))
    except sa.exc.DataError, sa.exc.IntegrityError:
        return fail(engine, lease, "invalid_output")
    except Exception:
        return fail(engine, lease, "worker_error")


def run(settings: Settings, *, check: bool, once: bool) -> int:
    if (settings.supabase_db_user or "").partition(".")[0] != "scholar_worker":
        print("Use the dedicated worker login.")
        return 2
    if os.getenv("SCHOLAR_EMBEDDING_MODEL", assets.MODEL) != assets.MODEL:
        print("Unknown model. Use a supported pinned adapter.")
        return 2
    assets.prepare(assets.directory())
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.connect() as conn:
            if not conn.scalar(
                sa.text("""
                SELECT current_user='scholar_worker' AND
                  has_function_privilege(current_user,'scholar.claim_index(uuid)','EXECUTE')
                  AND NOT has_table_privilege(current_user,'scholar.embeddings','SELECT')
            """)
            ):
                return 2
        if check:
            text = "Synthetic indexing check"
            infer([dict(section_number=0, start_char=0, end_char=len(text), body=text)])
            print("Worker login and local 384-dimensional inference passed. No job claimed.")
            return 0
        while True:
            try:
                status = process_one(engine)
            except sa.exc.SQLAlchemyError:
                status = "database_error"
            if once or status != "idle":
                print("Index status", status, flush=True)
            if once:
                return 0 if status in {"idle", "completed"} else 1
            if status in {"idle", "database_error"}:
                time.sleep(10 if status == "database_error" else 5)
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--once", action="store_true")
    args = parser.parse_args()
    try:
        return run(Settings(), check=args.check, once=args.once)
    except KeyboardInterrupt:
        return 130
    except Exception:
        print("Index worker unavailable. Check verified assets, migration and worker login.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
