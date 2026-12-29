"""Transaction-only catalog checks with synthetic identities on development PostgreSQL."""

from collections.abc import Callable
from uuid import UUID, uuid4

import sqlalchemy as sa

from app.catalog import repository as repo
from app.catalog.drafts import PILOT, DraftConflict, Pilot, stage
from app.catalog.editor import UnitEdit, edit_unit
from app.catalog.service import assemble
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.models.activity import AuditLog
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion, Topic, Unit
from app.models.documents import Document, DocumentVersion


def verify_pilot(conn: sa.Connection) -> None:
    """Compare the committed, metadata-only pilot against its approved input."""
    pilot = Pilot.model_validate_json(PILOT.read_bytes())
    v = SyllabusVersion
    rows = conn.execute(
        sa.select(
            Subject.code, Subject.name, v.id, v.status, v.document_version_id, AuditLog.details
        )
        .select_from(v)
        .join(Branch, Branch.id == v.branch_id)
        .join(Semester, Semester.id == v.semester_id)
        .join(Subject, Subject.id == v.subject_id)
        .join(AuditLog, AuditLog.target_id == v.id)
        .where(
            Branch.code == pilot.branch.code,
            Branch.name == pilot.branch.name,
            Semester.number == pilot.semester,
            v.scheme == pilot.scheme,
            Subject.code.in_([s.code for s in pilot.subjects]),
            AuditLog.target_type == "syllabus_version",
            AuditLog.action == "catalog.draft_created",
        )
    ).all()
    require(len(rows) == len(pilot.subjects), "pilot_count")
    by_code = {row.code: row for row in rows}
    for course in pilot.subjects:
        row = by_code.get(course.code)
        require(
            row is not None
            and row.name == course.name
            and row.status == "draft"
            and row.document_version_id is None
            and row.details
            == {
                "source_page": course.source_page,
                "source_url": pilot.source_url,
                "focus_unit": course.focus_unit,
                "scope": "reference_only",
            },
            "pilot_reference",
        )
    require(
        conn.scalar(
            sa.select(sa.func.count())
            .select_from(Unit)
            .where(Unit.syllabus_version_id.in_([row.id for row in rows]))
        )
        == 0,
        "pilot_has_content",
    )
    print(f"Committed pilot verified: {len(rows)} private references, no source files or units.")


def verify_catalog(
    conn: sa.Connection, exercise: Callable[[sa.Connection, UUID], None] | None = None
) -> None:
    """Check the same queries the API uses with the real restricted role."""
    uid, sid, marker = uuid4(), uuid4(), uuid4()
    code = f"TEST-{marker.hex.upper()}"
    pilot = Pilot.model_validate(
        {
            "branch": {"code": code, "name": "Synthetic branch"},
            "semester": 5,
            "scheme": "Synthetic test scheme",
            "source_url": "https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=TEST.pdf",
            "subjects": [
                {"code": code, "name": "Synthetic test subject", "source_page": 1, "focus_unit": 2}
            ],
        }
    )

    def add(model, **fields):
        return conn.scalar(sa.insert(model).values(**fields).returning(model.id))

    def assume_student():
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        require(
            conn.scalar(
                sa.text("SELECT scholar.start_request(:uid,:sid)"), {"uid": uid, "sid": sid}
            ),
            "student_session",
        )

    def visible(vid):
        return bool(repo.read_outline(conn, vid, None))

    test = conn.begin_nested()
    try:
        conn.exec_driver_sql("GRANT scholar_api TO postgres WITH SET TRUE")
        conn.execute(
            sa.text(
                "INSERT INTO auth.users(id,email_confirmed_at,is_anonymous) "
                "VALUES (:uid,now(),false)"
            ),
            {"uid": uid},
        )
        conn.execute(
            sa.text("INSERT INTO auth.sessions(id,user_id) VALUES (:sid,:uid)"),
            {"uid": uid, "sid": sid},
        )
        require(stage(conn, pilot) == 1 and stage(conn, pilot) == 0, "idempotent_draft")
        conflict = pilot.model_copy(deep=True)
        conflict.subjects[0].source_page = 2
        try:
            stage(conn, conflict)
        except DraftConflict:
            pass
        else:
            raise VerificationError("source_conflict_overwritten")

        branch = conn.scalar(sa.select(Branch.id).where(Branch.code == code))
        subject = conn.scalar(sa.select(Subject.id).where(Subject.code == code))
        v = SyllabusVersion
        vid, semester = conn.execute(
            sa.select(v.id, v.semester_id).where(v.branch_id == branch)
        ).one()
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        require(
            conn.scalar(sa.text("SELECT count(*) FROM scholar.catalog_versions")) == 0,
            "missing_session",
        )
        assume_student()
        require(not visible(vid), "private_draft")
        conn.exec_driver_sql("RESET ROLE")
        doc = add(Document, kind="syllabus", title="Synthetic syllabus")
        dv = add(
            DocumentVersion,
            document_id=doc,
            revision=1,
            storage_key=code,
            sha256=marker.hex * 2,
            rights="Synthetic test only",
        )
        conn.execute(
            sa.update(v).where(v.id == vid).values(document_version_id=dv, status="published")
        )
        assume_student()
        require(not visible(vid), "unreviewed_source")
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(
            sa.update(DocumentVersion)
            .where(DocumentVersion.id == dv)
            .values(
                review_status="approved",
                reviewed_by=uid,
                reviewed_at=sa.func.now(),
                published_at=sa.func.now(),
                publication_status="published",
            )
        )
        conn.execute(sa.update(v).where(v.id == vid).values(status="draft"))
        edit = UnitEdit(
            version_id=vid,
            document_version_id=dv,
            number=2,
            title="Synthetic unit",
            topics={2: "Second", 1: "First"},
        )
        unit = edit_unit(conn, edit)
        first_topic = sa.select(Topic.id).where(Topic.unit_id == unit, Topic.position == 1)
        tid = conn.scalar(first_topic)
        edit = edit.model_copy(update={"title": "Synthetic second unit", "topics": {1: "Edited"}})
        require(
            edit_unit(conn, edit) == unit and conn.scalar(first_topic) == tid, "stable_edit_ids"
        )
        edit_unit(
            conn,
            UnitEdit(
                version_id=vid, document_version_id=dv, number=1, title="Synthetic first unit"
            ),
        )
        assume_student()
        require(not visible(vid), "approved_source_private_draft")
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(sa.update(v).where(v.id == vid).values(status="published"))
        try:
            edit_unit(conn, edit)
        except DraftConflict:
            pass
        else:
            raise VerificationError("published_edit_allowed")
        other = add(
            v,
            branch_id=branch,
            semester_id=semester,
            subject_id=subject,
            scheme="Synthetic other scheme",
            status="published",
            document_version_id=dv,
        )
        add(Unit, syllabus_version_id=other, number=2, title="Other version only")
        conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
        conn.exec_driver_sql("SET LOCAL scholar.session_id = ''")
        require(not visible(vid), "public_row_without_session")
        assume_student()
        require(
            conn.scalar(repo.branches().where(repo.versions.c.branch_id == branch)) == branch,
            "visible_branch",
        )
        require(conn.scalars(repo.semesters(branch)).all() == [5], "semester_scope")
        require(conn.scalars(repo.subjects(branch, 5)).all() == [subject], "distinct_subject")
        require(not conn.scalars(repo.subjects(branch, 4)).all(), "wrong_semester")
        require(not conn.scalars(repo.schemes(uuid4(), 5, subject)).all(), "wrong_branch")
        query = repo.schemes(branch, 5, subject)
        require(
            {r["id"] for r in repo.read_page(conn, query, 1, 0)} == {vid, other}, "version_page"
        )
        result = assemble(repo.read_outline(conn, vid, None))
        require(
            [u.number for u in result.units] == [1, 2] and not result.units[0].topics,
            "ordered_units",
        )
        selected = assemble(repo.read_outline(conn, vid, 2))
        require(
            len(selected.units) == 1
            and selected.units[0].id == unit
            and selected.units[0].topics[0].title == "Edited"
            and [t.position for t in selected.units[0].topics] == [1, 2],
            "second_unit_only",
        )
        require(not repo.read_outline(conn, vid, 3), "missing_unit")
        if exercise:
            exercise(conn, vid)
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(sa.update(v).where(v.id == other).values(status="withdrawn"))
        assume_student()
        require(not visible(other) and visible(vid), "scheme_withdrawal")
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(sa.update(Document).where(Document.id == doc).values(kind="notes"))
        assume_student()
        require(not visible(vid), "wrong_document_kind")
        conn.exec_driver_sql("RESET ROLE")
        conn.execute(sa.update(Document).where(Document.id == doc).values(kind="syllabus"))
        conn.execute(
            sa.update(DocumentVersion)
            .where(DocumentVersion.id == dv)
            .values(publication_status="withdrawn")
        )
        assume_student()
        require(
            not visible(vid) and not conn.scalars(repo.semesters(branch)).all(), "source_withdrawal"
        )
    finally:
        test.rollback()
    require(
        conn.scalar(sa.select(Branch.id).where(Branch.code == code)) is None
        and not conn.scalar(
            sa.text("SELECT EXISTS (SELECT 1 FROM auth.users WHERE id=:uid)"), {"uid": uid}
        ),
        "catalog_rollback",
    )
    print("Catalog drafts, source gates, version isolation, ordered units and rollback passed.")


def verify_http(conn: sa.Connection, vid: UUID) -> None:
    """Exercise the API against the uncommitted fixture using its restricted connection."""
    from fastapi.testclient import TestClient

    from app.api.catalog import active_connection
    from app.main import create_app

    require(conn.scalar(sa.text("SELECT current_user")) == "scholar_api", "http_role")
    app = create_app(
        Settings(
            app_env="test",
            _env_file=None,
            supabase_db_user=None,
            supabase_db_host=None,
            supabase_db_password=None,
            supabase_db_ca=None,
            supabase_publishable_key=None,
        )
    )
    path = f"/v1/catalog/versions/{vid}"
    with TestClient(app) as browser:
        require(browser.get(path).status_code == 401, "http_anonymous")
        # The fixture has no real JWT. Reuse the session already bound in this savepoint.
        app.dependency_overrides[active_connection] = lambda: conn
        response = browser.get(path + "/units/2")
        require(
            response.status_code == 200
            and response.json()["id"] == str(vid)
            and [u["number"] for u in response.json()["units"]] == [2],
            "http_unit",
        )
        data = response.json()
        scope = {
            "branch_id": data["branch"]["id"],
            "semester": data["semester"],
            "subject_id": data["subject"]["id"],
        }
        result = browser.get("/v1/catalog/versions", params={**scope, "limit": 1})
        require(
            result.status_code == 200
            and result.json()["has_more"]
            and len(result.json()["items"]) == 1,
            "http_page",
        )
        require(browser.get(path + "/units/3").status_code == 404, "http_missing_unit")
    print("HTTP checks passed against session-bound PostgreSQL: 401, unit, paging and 404.")


def main() -> int:
    settings = Settings()
    engine = build_engine(settings)
    if settings.app_env != "development" or engine is None:
        return 2
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            verify_pilot(conn)
        with engine.begin() as conn:
            verify_catalog(conn, verify_http)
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
