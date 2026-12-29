"""One temporary synthetic PDF on private Storage, with rolled-back application records."""

from collections.abc import Callable
from hashlib import sha256
from uuid import UUID, uuid4

import httpx2
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.auth import identity
from app.auth.provider import Identity
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.db.verify_admin import SavepointEngine, fixture_identity
from app.main import create_app
from app.models.documents import IngestionJob, UploadTicket
from app.storage.client import BUCKET, PDF, Storage, StorageError, object_key
from app.storage.repository import RESERVE, command

BASE = "/v1/admin/documents"


class TestObject(Storage):
    """Restrict cleanup to the exact UUID and synthetic digest created by this run."""

    created: UUID | None = None
    digest: str
    size: int

    def put_once(self, ticket: UUID, data: bytes) -> bool:
        require(sha256(data).hexdigest() == self.digest, "test_body")
        require(self.created is None, "unexpected_second_storage_write")
        result = super().put_once(ticket, data)
        require(result, "unexpected_storage_collision")
        self.created = ticket
        return result

    def check_private(self) -> None:
        require(self.created is not None, "missing_test_file")
        path = object_key(self.created)
        result = httpx2.get(
            f"{self._base}/object/public/{BUCKET}/{path}",
            timeout=12,
            follow_redirects=False,
            trust_env=False,
        )
        require(result.status_code in (400, 401, 403, 404), "unexpected_public_result")

    def cleanup(self) -> None:
        if self.created is None:
            return
        key = object_key(self.created)
        response = self._request("DELETE", f"/object/{BUCKET}", data={"prefixes": [key]})
        require(response.status_code in (200, 204), "storage_cleanup")


def sample_pdf() -> bytes:
    import pymupdf

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 70), f"Synthetic storage verification only - {uuid4()}")
        return doc.tobytes()


Exercise = Callable[[sa.Connection, TestObject, TestClient, UUID, Identity, Identity], None]


def verify(
    conn: sa.Connection,
    storage: TestObject,
    *,
    data: bytes | None = None,
    expected_pages: int = 1,
    exercise: Exercise | None = None,
) -> None:
    if data is None:
        data = sample_pdf()
    storage.digest = sha256(data).hexdigest()
    storage.size = len(data)
    storage.ensure_bucket()
    test = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT scholar_api TO postgres WITH SET TRUE")
        student = fixture_identity(conn, "student")
        admin = fixture_identity(conn, "admin")
        require(
            not conn.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM scholar.upload_authorization)")),
            "run_on_unbound_development_project",
        )
        uploader = fixture_identity(conn, "uploader")
        email = f"synthetic-{uploader.user_id}@example.test"
        identity_values = {"id": uploader.user_id, "email": email}
        conn.execute(sa.text("UPDATE auth.users SET email=:email WHERE id=:id"), identity_values)
        conn.execute(
            sa.text("INSERT INTO scholar.upload_authorization(user_id,email) VALUES (:id,:email)"),
            identity_values,
        )
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        settings = Settings(
            app_env="test",
            _env_file=None,
            supabase_db_user=None,
            supabase_db_host=None,
            supabase_db_password=None,
            supabase_db_ca=None,
            supabase_publishable_key=None,
            supabase_storage_key=None,
        )
        app = create_app(settings)
        app.state.storage = storage
        meta = {
            "kind": "syllabus",
            "title": "Synthetic verification only",
            "rights": "Synthetic rollback fixture created for storage tests",
        }
        with TestClient(app, raise_server_exceptions=False) as browser:
            app.state.db_engine = SavepointEngine(conn)

            def send():
                return browser.post(
                    BASE,
                    headers={"X-Scholar-Client": "web"},
                    data=meta,
                    files={"file": ("synthetic.pdf", data, PDF)},
                )

            require(browser.get(BASE).status_code == 401, "anonymous")
            app.dependency_overrides[identity] = lambda: student
            require(send().status_code == 403, "student_write")
            app.dependency_overrides[identity] = lambda: admin
            require(send().status_code == 403, "non_uploader_admin_denied")
            app.dependency_overrides[identity] = lambda: uploader
            # Simulate a client interruption after reservation and retry with identical metadata.
            reserved = command(
                app.state.db_engine,
                uploader,
                RESERVE,
                digest=storage.digest,
                size=len(data),
                pages=expected_pages,
                meta=meta,
            )
            result = send()
            require(result.status_code == 201, f"upload_http_{result.status_code}")
            info = result.json()
            require(
                storage.created == reserved
                and info["page_count"] == expected_pages
                and info["review_status"] == "draft"
                and info["publication_status"] == "unpublished"
                and "ticket_id" not in info
                and "sha256" not in info,
                "draft_registration",
            )
            vid = UUID(info["id"])
            storage.check_private()
            url = f"{BASE}/{vid}/download"
            require(browser.get(url).status_code == 403, "uploader_download_denied")
            require(browser.get(BASE).status_code == 403, "uploader_inventory_denied")
            require(send().status_code == 409, "duplicate_denied")
            app.dependency_overrides[identity] = lambda: admin
            download = browser.get(url)
            require(
                download.status_code == 200
                and download.content == data
                and "attachment" in download.headers["content-disposition"],
                "private_download",
            )
            require(
                browser.get(BASE, params={"document_id": info["document_id"]}).json()["items"]
                == [info],
                "inventory",
            )
            require(browser.get("/v1/admin/uploads").status_code == 200, "upload_tickets")
            app.dependency_overrides[identity] = lambda: student
            require(browser.get(url).status_code == 403, "student_download")
            conn.exec_driver_sql("RESET ROLE")
            require(
                conn.scalar(
                    sa.select(IngestionJob.state).where(IngestionJob.document_version_id == vid)
                )
                == "queued",
                "processing_job",
            )
            require(
                conn.scalar(
                    sa.text(
                        "SELECT count(*) FROM scholar.audit_logs WHERE "
                        "actor_id=:uid AND target_id=:vid AND action='storage.uploaded'"
                    ),
                    {"uid": uploader.user_id, "vid": vid},
                )
                == 1,
                "upload_audit",
            )
            print(
                "Synthetic PDF upload, retry, private download, anonymous and student denial, "
                "duplicate conflict, draft, audit and queued job passed."
            )
            if exercise is not None:
                exercise(conn, storage, browser, vid, student, admin)
    finally:
        test.rollback()
    require(
        not conn.scalar(sa.select(UploadTicket.id).where(UploadTicket.sha256 == storage.digest)),
        "database_cleanup",
    )


def main(
    *, data: bytes | None = None, expected_pages: int = 1, exercise: Exercise | None = None
) -> int:
    settings = Settings()
    if settings.app_env != "development":
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        storage = TestObject(settings)
        try:
            with engine.begin() as conn:
                verify(conn, storage, data=data, expected_pages=expected_pages, exercise=exercise)
        finally:
            if storage.created is not None:
                storage.cleanup()
                with engine.begin() as conn:
                    conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                    require(
                        not conn.scalar(
                            sa.text(
                                "SELECT EXISTS (SELECT 1 FROM storage.objects "
                                "WHERE bucket_id=:bucket AND name=:key)"
                            ),
                            {"bucket": BUCKET, "key": object_key(storage.created)},
                        ),
                        "object_cleanup",
                    )
                print("Temporary Storage object removed and absence verified.")
    except (VerificationError, StorageError) as exc:
        print(f"Verification incomplete: {exc}")
        return 1
    except sa.exc.SQLAlchemyError as exc:
        print(
            "Database verification failed:", getattr(getattr(exc, "orig", None), "sqlstate", None)
        )
        return 1
    except Exception as exc:
        print("Storage check interrupted:", type(exc).__name__)
        return 1
    finally:
        engine.dispose()
    print("Database fixture rollback confirmed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
