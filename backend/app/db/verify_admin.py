"""Development-only admin API checks. Every identity and change is rolled back."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.admin import repository as repo
from app.api.auth import identity
from app.auth.provider import Identity
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.main import create_app
from app.models.activity import AuditLog
from app.models.catalog import Branch, Profile, Semester, SyllabusVersion, UserRole
from app.models.documents import Document, DocumentVersion


class SavepointEngine:
    """Let sequential TestClient requests share an isolated PostgreSQL fixture."""

    def __init__(self, conn: sa.Connection):
        self.conn = conn

    @contextmanager
    def begin(self) -> Iterator[sa.Connection]:
        with self.conn.begin_nested():
            yield self.conn


def fixture_identity(conn: sa.Connection, role: str) -> Identity:
    user = Identity(uuid4(), uuid4())
    conn.execute(
        sa.text(
            "INSERT INTO auth.users(id,email_confirmed_at,is_anonymous) VALUES (:uid,now(),false)"
        ),
        {"uid": user.user_id},
    )
    conn.execute(
        sa.text("INSERT INTO auth.sessions(id,user_id) VALUES (:sid,:uid)"),
        {"uid": user.user_id, "sid": user.session_id},
    )
    conn.execute(sa.insert(Profile).values(id=user.user_id))
    conn.execute(sa.insert(UserRole).values(user_id=user.user_id, role=role))
    return user


def denied_write(conn: sa.Connection, code: str) -> None:
    try:
        with conn.begin_nested():
            repo.write(conn, repo.branches, None, None, {"code": code, "name": "Synthetic denied"})
    except sa.exc.DBAPIError as exc:
        require(exc.orig.sqlstate == "42501", "expected_database_denial")
    else:
        raise VerificationError("non_admin_write_allowed")


def verify_admin(conn: sa.Connection) -> None:
    marker = uuid4()
    code = "TEST-" + marker.hex.upper()
    draft_id = None
    outer = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT scholar_api TO postgres WITH SET TRUE")
        student, reviewer, admin = [
            fixture_identity(conn, r) for r in ("student", "reviewer", "admin")
        ]
        doc = conn.scalar(
            sa.insert(Document).values(kind="syllabus", title=code).returning(Document.id)
        )
        source = conn.scalar(
            sa.insert(DocumentVersion)
            .values(
                document_id=doc,
                revision=1,
                storage_key=code,
                sha256=marker.hex * 2,
                review_status="approved",
                reviewed_by=reviewer.user_id,
                reviewed_at=sa.func.now(),
                rights="Synthetic rollback check only",
            )
            .returning(DocumentVersion.id)
        )
        pending = conn.scalar(
            sa.insert(DocumentVersion)
            .values(
                document_id=doc,
                revision=2,
                storage_key=code + "-pending",
                sha256=uuid4().hex * 2,
                rights="Synthetic pending revision",
            )
            .returning(DocumentVersion.id)
        )
        occupied = set(conn.scalars(sa.select(Semester.number)))
        free = [n for n in range(1, 9) if n not in occupied]
        existing = conn.scalar(sa.select(Semester.id).limit(1))
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        require(conn.scalar(sa.text("SELECT scholar.catalog_admin()")) is None, "no_admin_session")
        denied_write(conn, code)
        settings = Settings(
            app_env="test",
            _env_file=None,
            supabase_db_user=None,
            supabase_db_host=None,
            supabase_db_password=None,
            supabase_db_ca=None,
            supabase_publishable_key=None,
        )
        app = create_app(settings)
        headers = {"X-Scholar-Client": "web"}
        prefix = "/v1/admin/"
        with TestClient(app, raise_server_exceptions=False) as client:
            app.state.db_engine = SavepointEngine(conn)
            require(client.get(prefix + "branches").status_code == 401, "anonymous")
            current = student
            app.dependency_overrides[identity] = lambda: current

            def request(method, path, status, data=None, params=None):
                response = client.request(
                    method, prefix + path, headers=headers, json=data, params=params
                )
                require(
                    response.status_code == status,
                    f"{method}_{path.split('/')[0]}_expected_{status}_got_{response.status_code}",
                )
                return response.json()

            for current in (student, reviewer):
                request("GET", "audit", 403)
                request("POST", "branches", 403, {"code": code, "name": "Synthetic"})
                require(
                    conn.scalar(
                        sa.text("SELECT scholar.start_request(:uid,:sid)"),
                        {"uid": current.user_id, "sid": current.session_id},
                    ),
                    "bind_user",
                )
                require(
                    not conn.scalar(
                        sa.text("SELECT EXISTS (SELECT 1 FROM scholar.admin_versions)")
                    ),
                    "hidden_admin_rows",
                )
                denied_write(conn, code)
            current = admin
            branch = request("POST", "branches", 201, {"code": code, "name": "Synthetic branch"})
            request("POST", "branches", 409, {"code": code, "name": "Duplicate"})
            bpath = "branches/" + branch["id"]
            renamed = request(
                "PATCH", bpath, 200, {"revision": branch["revision"], "name": "Edited"}
            )
            require(renamed["name"] == "Edited", "rename")
            request("PATCH", bpath, 409, {"revision": branch["revision"], "name": "Stale"})
            subject = request("POST", "subjects", 201, {"code": code, "name": "Synthetic subject"})
            subject = request(
                "PATCH",
                "subjects/" + subject["id"],
                200,
                {"revision": subject["revision"], "name": "Synthetic corrected subject"},
            )
            if free:
                semester = request("POST", "semesters", 201, {"number": free[0]})
                if len(free) > 1:
                    semester = request(
                        "PATCH",
                        "semesters/" + semester["id"],
                        200,
                        {"number": free[1], "revision": semester["revision"]},
                    )
                semester_id = semester["id"]
            else:
                semester_id = str(existing)
            draft = request(
                "POST",
                "versions",
                201,
                {
                    "branch_id": branch["id"],
                    "semester_id": semester_id,
                    "subject_id": subject["id"],
                    "scheme": code,
                },
            )
            draft_id = UUID(draft["id"])
            require(draft["status"] == "draft", "must_start_private")
            for path, key in (
                ("branches", branch["id"]),
                ("semesters", semester_id),
                ("subjects", subject["id"]),
                ("versions", draft["id"]),
            ):
                rows = request("GET", path, 200, params={"id": key})["items"]
                require(len(rows) == 1 and rows[0]["id"] == key, "admin_lookup_" + path)
            unit_body = {"syllabus_version_id": draft["id"], "number": 2, "title": "Synthetic"}
            request("POST", "units", 409, unit_body)
            sources = request("GET", "sources", 200, params={"id": str(source)})["items"]
            require(len(sources) == 1 and "storage_key" not in sources[0], "safe_sources")
            require(
                not request("GET", "sources", 200, params={"id": str(pending)})["items"],
                "pending_source_hidden",
            )
            request(
                "PATCH",
                "versions/" + draft["id"],
                409,
                {"revision": draft["revision"], "document_version_id": str(pending)},
            )
            request(
                "PATCH",
                "versions/" + draft["id"],
                200,
                {"revision": draft["revision"], "document_version_id": str(source)},
            )
            request("PATCH", bpath, 409, {"revision": renamed["revision"], "name": "Locked"})
            unit = request("POST", "units", 201, unit_body)
            request(
                "PATCH",
                "units/" + unit["id"],
                200,
                {"revision": unit["revision"], "title": "Edited unit"},
            )
            topic = request(
                "POST", "topics", 201, {"unit_id": unit["id"], "position": 1, "title": "Synthetic"}
            )
            request(
                "PATCH",
                "topics/" + topic["id"],
                200,
                {"revision": topic["revision"], "title": "Edited topic"},
            )
            units = request("GET", "units", 200, params={"syllabus_version_id": draft["id"]})[
                "items"
            ]
            require(len(units) == 1 and units[0]["title"] == "Edited unit", "unit_updated")
            topics = request("GET", "topics", 200, params={"unit_id": unit["id"]})["items"]
            require(len(topics) == 1 and topics[0]["title"] == "Edited topic", "topic_updated")
            events = request("GET", "audit", 200, params={"target_id": branch["id"]})["items"]
            require(
                len(events) == 2
                and all(e["actor_id"] == str(admin.user_id) for e in events)
                and any(e["fields"] == ["name"] for e in events),
                "atomic_actor_audit",
            )
            require(
                client.get("/v1/catalog/versions/" + draft["id"]).status_code == 404,
                "private_draft_in_student_api",
            )
            conn.exec_driver_sql("RESET ROLE")
            conn.execute(
                sa.update(SyllabusVersion)
                .where(SyllabusVersion.id == draft_id)
                .values(status="published")
            )
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            request("POST", "units", 409, {**unit_body, "number": 3})
            conn.exec_driver_sql("RESET ROLE")
            conn.execute(sa.delete(UserRole).where(UserRole.user_id == admin.user_id))
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            request("GET", "branches", 403)
            denied_write(conn, code)
    finally:
        outer.rollback()
    require(
        conn.scalar(sa.select(Branch.id).where(Branch.code == code)) is None
        and conn.scalar(sa.select(AuditLog.id).where(AuditLog.target_id == draft_id)) is None
        and not conn.scalar(
            sa.text("SELECT EXISTS (SELECT 1 FROM auth.users WHERE id IN (:a,:b,:c))"),
            {"a": admin.user_id, "b": reviewer.user_id, "c": student.user_id},
        ),
        "admin_rollback",
    )
    print(
        "Admin HTTP checks passed: role denial, draft edits, source gate, stale edit, "
        "audit attribution, role removal and rollback."
    )


def main() -> int:
    settings = Settings()
    if settings.app_env != "development":
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.begin() as conn:
            verify_admin(conn)
    except VerificationError as exc:
        print(f"Verification failed: {exc}")
        return 1
    except sa.exc.SQLAlchemyError as exc:
        print("Database check failed:", getattr(getattr(exc, "orig", None), "sqlstate", None))
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
