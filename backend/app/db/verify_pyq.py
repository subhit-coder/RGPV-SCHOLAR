"""Synthetic, rollback-only verification of paper approval, student reads and grouping."""

from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.auth import identity
from app.core.config import Settings
from app.db.migrate import VerificationError, require
from app.db.session import build_engine
from app.db.verify_admin import SavepointEngine, fixture_identity
from app.db.verify_review import APPROVE, REASON, fixture
from app.main import create_app
from app.models.activity import AuditLog
from app.models.catalog import Branch, Semester, Subject, SyllabusVersion, Topic, Unit, UserRole
from app.models.exams import (
    ExamPaper,
    ExamQuestion,
    QuestionFamily,
    QuestionFamilyMember,
    QuestionUnitMapping,
)
from app.pyq.repository import WRITE as GROUP
from app.review.repository import WRITE

ROOT = "/v1/pyq/"
STAFF = "/v1/review/question-families"


def verify_pyq(conn: sa.Connection) -> None:
    test = conn.begin_nested()
    scope = uuid4()
    try:
        conn.exec_driver_sql("GRANT scholar_api TO postgres WITH SET TRUE")
        student, reviewer, admin = [
            fixture_identity(conn, r) for r in ("student", "reviewer", "admin")
        ]
        parent = fixture(conn, "syllabus", ["Synthetic syllabus only"])
        labels = [
            "Synthetic Alpha",
            "Synthetic Beta",
            "Synthetic Gamma",
            "Synthetic label 2025",
            "Future",
        ]
        texts = [f"Synthetic variant {i}?" for i in range(5)]
        extra = "Synthetic subpart?"
        papers = [fixture(conn, "exam", [text]) for text in texts]
        code = "TEST-" + scope.hex.upper()

        def insert(model, **values):
            return conn.scalar(sa.insert(model).values(**values).returning(model.id))

        branch = insert(Branch, code=code, name="Synthetic")
        subject = insert(Subject, code=code, name="Synthetic")
        semester = conn.scalar(sa.select(Semester.id).where(Semester.number == 5))
        insert(
            SyllabusVersion,
            id=scope,
            branch_id=branch,
            subject_id=subject,
            semester_id=semester or insert(Semester, number=5),
            scheme=code,
            document_version_id=parent,
        )
        units = [
            insert(Unit, syllabus_version_id=scope, number=i, title=f"Unit {i}") for i in (1, 2)
        ]
        for unit in units:
            insert(Topic, unit_id=unit, position=1, title="Synthetic topic")
        versions = {doc: 0 for doc in [parent, *papers]}

        def bind(user):
            conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
            require(
                conn.scalar(
                    sa.text("SELECT scholar.start_request(:u,:s)"),
                    dict(u=user.user_id, s=user.session_id),
                ),
                "pyq_identity",
            )

        def decide(doc, action, **fields):
            versions[doc] = conn.scalar(
                WRITE, dict(doc=doc, operation=action, fields=fields, expected=versions[doc])
            )

        def release(doc):
            bind(admin)
            token = conn.scalar(
                sa.text(
                    "SELECT outline_token FROM scholar.admin_publication_preview WHERE id=:scope"
                ),
                dict(scope=scope),
            )
            decide(
                doc,
                "publish",
                syllabus_version_id=str(scope),
                scope_verified=True,
                outline_token=token,
            )

        bind(reviewer)
        decide(parent, "page", page_number=1, checked=True)
        decide(parent, "approve", **APPROVE)
        release(parent)
        bind(reviewer)
        dates = ["2001-03-01", "2002-05-04", None, None, "2999-01-01"]
        for n, paper in enumerate(papers):
            fields = dict(page_number=1, checked=True)
            if n == 0:
                fields["corrected_text"] = texts[0] + " " + extra
            decide(paper, "page", **fields)
            questions = [
                dict(
                    number="1",
                    page_number=1,
                    approved_text=texts[n],
                    unit_ids=[str(unit) for unit in units] if n == 0 else [str(units[1])],
                    marks=["7.50", "7.50", None, "0", "1"][n],
                )
            ]
            if n == 0:
                questions.append(
                    dict(
                        number="2",
                        page_number=1,
                        approved_text=extra,
                        unit_ids=[str(units[1])],
                        marks="7.50",
                    )
                )
            exam = dict(
                subject_id=str(subject),
                session_label=labels[n],
                session_date=dates[n],
                exam_type="Supplementary" if n == 1 else "Regular",
                paper_code=f"TEST-{n}",
                questions=questions,
            )
            if n == 2:
                exam["exam_year"] = 2002
            decide(paper, "approve", **APPROVE, syllabus_version_id=str(scope), exam=exam)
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
        current = student
        params = dict(
            branch_id=str(branch),
            semester=5,
            subject_id=str(subject),
            syllabus_version_id=str(scope),
        )
        with TestClient(app, raise_server_exceptions=False) as client:
            app.state.db_engine = SavepointEngine(conn)
            app.dependency_overrides[identity] = lambda: current

            def read(route="questions", expected=200, **query):
                res = client.get(ROOT + route, params=params | query)
                require(
                    res.status_code == expected, f"pyq_{route}_{expected}_got_{res.status_code}"
                )
                require(res.headers.get("cache-control") == "no-store", "pyq_cache")
                return res.json()

            def change(body, status=201, path=STAFF, method="POST"):
                res = client.request(method, path, json=body, headers={"X-Scholar-Client": "web"})
                require(res.status_code == status, f"pyq_group_{status}_got_{res.status_code}")
                return res.json()

            require(
                not read()["items"] and read("latest")["status"] == "unavailable", "private_pyq"
            )
            read(expected=404, branch_id=str(uuid4()))
            read(expected=404, semester=4)
            read(expected=404, subject_id=str(uuid4()))
            read(expected=404, syllabus_version_id=str(uuid4()))
            read(expected=404, unit_id=str(uuid4()))
            current = reviewer
            reviewed = client.get(f"/v1/review/documents/{papers[2]}/questions")
            require(
                reviewed.status_code == 200 and reviewed.json()["items"][0]["exam_year"] == 2002,
                "review_year",
            )
            current = student
            for paper in papers:
                release(paper)
            rows = read()["items"]
            require(
                len(rows) == 5
                and all(
                    not {
                        "raw_text",
                        "reviewed_by",
                        "storage_key",
                        "evidence_reference",
                        "rights",
                    }.intersection(q)
                    and q["page_number"] == 1
                    and q["document_revision"] == 1
                    for q in rows
                ),
                "pyq_projection",
            )
            by_text = {q["question_text"]: q for q in rows}
            require(set(by_text) == {*texts[:4], extra}, "pyq_transcription")
            a, b, c, d = [by_text[text] for text in texts[:4]]
            require(
                a["unit_ids"] == list(map(str, units))
                and read(unit_id=str(units[0]))["items"] == [a],
                "pyq_mapping",
            )
            require(
                read(
                    year=2002,
                    session="synthetic beta",
                    exam_type="SUPPLEMENTARY",
                    unit_id=str(units[1]),
                    marks="7.50",
                )["items"]
                == [b],
                "pyq_combined",
            )
            require(
                c["session_date"] is None
                and c["marks"] is None
                and c["exam_year"] == 2002
                and d["exam_year"] is None
                and read(marks="0")["items"] == [d],
                "pyq_unknowns",
            )
            require(not read(year=2025)["items"] and not read(session="%")["items"], "no_inference")
            require(
                read(limit=2)["has_more"] and read(limit=2, offset=2)["items"] == rows[2:4],
                "pyq_pagination",
            )
            recent = read("latest")
            require(
                recent["latest_actual_exam"] == "unknown"
                and recent["unknown_year_papers"] == 1
                and recent["status"] == "latest_verified_year"
                and recent["latest_verified_date"] is None
                and {q["id"] for q in recent["items"]} == {b["id"], c["id"]},
                "year_precision",
            )
            day = read("latest", exam_type="Supplementary")
            require(day["latest_verified_date"] == dates[1] and day["items"] == [b], "verified_day")
            unknown = read("latest", session=labels[3])
            require(unknown["status"] == "unknown_year" and not unknown["items"], "unknown_session")
            print(
                "Published pages, exact filters, unknowns, latest available and pagination passed.",
                flush=True,
            )
            pair = [a["id"], b["id"]]
            group = dict(
                confirmed=True, syllabus_version_id=str(scope), label=code, question_ids=pair
            )
            require(not read("repeats")["items"], "unreviewed_group")
            change(group, 403)
            bind(student)
            try:
                with conn.begin_nested():
                    conn.scalar(
                        GROUP,
                        dict(
                            target=None,
                            revision=None,
                            scope=scope,
                            label=code,
                            members=list(map(UUID, pair)),
                            confirmed=True,
                        ),
                    )
            except sa.exc.DBAPIError as exc:
                require(exc.orig.sqlstate == "42501", "pyq_role")
            else:
                raise VerificationError("pyq_student_write")
            current = reviewer
            change(group | dict(question_ids=[a["id"], by_text[extra]["id"]]), 409)
            change(group | dict(syllabus_version_id=str(uuid4())), 409)
            created = change(group)
            family = UUID(created["id"])
            path = STAFF + "/" + str(family)
            change(group | dict(label=code + "-overlap"), 409)
            updated = group | dict(
                revision=created["revision"], question_ids=[*pair, by_text[extra]["id"]]
            )
            saved = change(updated, 200, path, "PATCH")
            change(updated, 409, path, "PATCH")
            inventory = client.get(STAFF, params={"subject_id": str(subject)})
            require(
                inventory.status_code == 200 and inventory.json()["items"] == [saved], "group_read"
            )
            current = student
            require(
                client.get(STAFF, params={"subject_id": str(subject)}).status_code == 403,
                "private_groups",
            )
            found = read("repeats", unit_id=str(units[1]))["items"]
            require(
                len(found) == 1
                and found[0]["session_count"] == 2
                and {x["exam_year"] for x in found[0]["examples"]} == {2001, 2002}
                and len(read(family_id=str(family))["items"]) == 3,
                "pyq_distinct_sessions",
            )
            require(
                not read("repeats", year=2001)["items"]
                and not read("repeats", unit_id=str(units[0]))["items"],
                "filtered_counts",
            )
            # Each synthetic mutation rolls back independently. Verify eligibility at read time.
            second = UUID(b["id"])
            for mutation in (
                sa.update(QuestionFamilyMember)
                .where(QuestionFamilyMember.question_id == second)
                .values(review_status="rejected"),
                sa.update(QuestionUnitMapping)
                .where(QuestionUnitMapping.question_id == second)
                .values(review_status="rejected"),
                sa.update(ExamQuestion)
                .where(ExamQuestion.id == second)
                .values(approved_text="Unverified text absent from this page"),
                sa.update(ExamPaper)
                .where(ExamPaper.document_version_id == papers[1])
                .values(review_status="rejected"),
                sa.update(UserRole)
                .where(UserRole.user_id == reviewer.user_id)
                .values(role="student"),
            ):
                check = conn.begin_nested()
                try:
                    conn.exec_driver_sql("RESET ROLE")
                    require(conn.execute(mutation).rowcount == 1, "pyq_synthetic_update")
                    conn.exec_driver_sql("SET LOCAL ROLE scholar_api")
                    require(not read("repeats")["items"], "ineligible_repeat")
                finally:
                    check.rollback()
            require(read("repeats", unit_id=str(units[1]))["items"] == found, "pyq_restored")
            print(
                "Removed role, invalid membership, unit, page text and paper excluded.", flush=True
            )
            bind(admin)
            decide(papers[1], "withdraw", **REASON)
            require(
                not read("repeats")["items"]
                and not read(document_version_id=str(papers[1]))["items"],
                "pyq_release_removed",
            )
            current = admin
            removed = change(
                dict(revision=saved["revision"], confirmed=True), 200, path + "/withdraw"
            )
            require(
                removed["review_status"] == "rejected" and not removed["question_ids"],
                "group_removed",
            )
            current = student
            require(not read(family_id=str(family))["items"], "hidden_group")
            bind(admin)
            decide(parent, "withdraw", **REASON)
            read(expected=404)
            require(
                not conn.scalar(
                    sa.text(
                        "SELECT EXISTS(SELECT 1 FROM scholar.pyq_questions "
                        "WHERE syllabus_version_id=:scope)"
                    ),
                    dict(scope=scope),
                ),
                "withdrawn_parent",
            )
        conn.exec_driver_sql("RESET ROLE")
        require(
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.target_id == family,
                    AuditLog.action.in_(["pyq.review", "pyq.withdraw"]),
                )
            )
            == 3,
            "group_audit",
        )
        print(
            "Staff review, session counts, stale changes, withdrawal and audit passed.", flush=True
        )
    finally:
        test.rollback()
    require(
        not conn.scalar(sa.select(QuestionFamily.id).where(QuestionFamily.id == family))
        and not conn.scalar(
            sa.select(QuestionFamilyMember.question_id).where(
                QuestionFamilyMember.family_id == family
            )
        )
        and not conn.scalar(
            sa.select(ExamPaper.document_version_id).where(
                ExamPaper.document_version_id.in_(papers)
            )
        )
        and not conn.scalar(sa.select(AuditLog.id).where(AuditLog.target_id == family)),
        "pyq_cleanup",
    )
    print("PYQ fixture rollback confirmed.", flush=True)


def main() -> int:
    settings = Settings()
    if settings.app_env != "development":
        return 2
    engine = build_engine(settings)
    if engine is None:
        return 2
    try:
        with engine.begin() as conn:
            verify_pyq(conn)
    except VerificationError as exc:
        print("PYQ check failed", exc)
        return 1
    except sa.exc.SQLAlchemyError as exc:
        print("Database check failed", getattr(getattr(exc, "orig", None), "sqlstate", None))
        return 1
    except Exception as exc:
        print("PYQ check interrupted", type(exc).__name__)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
