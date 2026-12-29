"""Synthetic cases for SQL filters, chronology, reviewed equivalence and privacy."""

from datetime import date
from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect

from app.api.catalog import active_connection
from app.api.review import staff_connection
from app.core.config import Settings
from app.main import create_app
from app.pyq import repository as repo
from app.pyq import schemas as m
from app.pyq import service
from app.review.schemas import Exam

SCOPE = dict(
    branch_id=str(uuid4()), semester=5, subject_id=str(uuid4()), syllabus_version_id=str(uuid4())
)
GROUP = dict(
    syllabus_version_id=SCOPE["syllabus_version_id"],
    label="Synthetic group",
    question_ids=[str(uuid4()), str(uuid4())],
    confirmed=True,
)
EXAM = dict(
    subject_id=SCOPE["subject_id"],
    session_label="Synthetic 2005",
    exam_type="Test",
    questions=[dict(number="1", page_number=1, unit_ids=[uuid4()], approved_text="Synthetic?")],
)
HEADERS = {"X-Scholar-Client": "web"}
STAFF = "/v1/review/question-families"


def question(**fields):
    return (
        dict(
            **SCOPE,
            id=uuid4(),
            number="1",
            question_text="Synthetic?",
            exam_year=2005,
            session_label="Synthetic",
            session_date=None,
            exam_type="Test",
            marks=Decimal("0.00"),
            paper_code=None,
            title="Synthetic title",
            page_number=3,
            document_version_id=uuid4(),
            document_revision=1,
            unit_ids=[uuid4()],
            family_id=None,
            family_label=None,
        )
        | fields
    )


@pytest.fixture
def app():
    return create_app(Settings(_env_file=None, app_env="test"))


def test_auth_and_no_cache(app):
    with TestClient(app) as client:
        ops = [
            (path, method)
            for path, route in app.openapi()["paths"].items()
            for method, op in route.items()
            if "Verified PYQs" in op.get("tags", [])
        ]
        assert len(ops) == 7
        for url, method in ops:
            r = client.request(method, url.format(family_id=uuid4()), headers=HEADERS)
            assert r.status_code == 401 and r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "bad",
    [
        dict(branch_id="wrong"),
        dict(semester=9),
        dict(semester=0),
        dict(year="May"),
        dict(year=99),
        dict(year=10000),
        dict(marks=-1),
        dict(marks="NaN"),
        dict(marks="1.234"),
        dict(marks=10000),
        dict(session="  "),
        dict(session="A\nB"),
        dict(exam_type="a" * 161),
        dict(family_id="private"),
        dict(unit_id="other"),
        dict(limit=51),
        dict(offset=-1),
        dict(review_status="draft"),
        dict(sql="private"),
        dict(user_id=uuid4()),
    ],
)
def test_filters_reject_invalid_fields(bad):
    with pytest.raises(ValidationError):
        m.Filters(**(SCOPE | bad))


@pytest.mark.parametrize(
    "bad",
    [
        dict(confirmed=False),
        dict(confirmed=1),
        dict(reviewed_by=uuid4()),
        dict(label=" "),
        dict(label="a\nb"),
        dict(label="x" * 161),
        dict(question_ids=[uuid4()]),
        dict(question_ids=[GROUP["question_ids"][0]] * 2),
        dict(question_ids=[uuid4() for _ in range(101)]),
        dict(review_status="approved"),
        dict(subject_id=uuid4()),
    ],
)
def test_only_explicit_unique_members(bad):
    with pytest.raises(ValidationError):
        m.Group(**(GROUP | bad))


@pytest.mark.parametrize("year", [0, 10000, True, 2004, "2005"])
def test_year_must_match_verified_date(year):
    with pytest.raises(ValidationError):
        Exam(**EXAM, exam_year=year, session_date=date(2005, 6, 4))


def test_year_never_inferred_from_label_or_fabricated_date():
    unknown = Exam(**EXAM)
    assert unknown.session_date is None and unknown.exam_year is None
    year_only = Exam(**EXAM, exam_year=2005)
    assert year_only.session_date is None and year_only.exam_year == 2005


@pytest.mark.parametrize("builder", [repo.filtered, repo.latest, repo.repeat_rows])
def test_filters_are_bound_and_scope_precedes_ranking(builder):
    label = "Mock ' -- %"
    query = m.Filters(
        **SCOPE,
        unit_id=uuid4(),
        year=2005,
        session=label,
        exam_type="Test",
        marks="0.00",
        family_id=uuid4(),
        document_version_id=uuid4(),
    )
    compiled = builder(query).compile(dialect=dialect())
    sql = str(compiled)
    assert label not in sql and label in compiled.params.values()
    assert "LIKE" not in sql and "scholar.pyq_questions" in sql
    assert all(
        name in sql
        for name in (
            "branch_id =",
            "semester =",
            "subject_id =",
            "syllabus_version_id =",
            "ANY (",
            "exam_year =",
            "marks =",
            "family_id =",
            "document_version_id =",
            "lower(btrim(",
        )
    )
    assert all(name not in sql for name in ("raw_text", "storage_key", "reviewed_by", "rights"))
    assert any(isinstance(v, Decimal) and v == 0 for v in compiled.params.values())


@pytest.mark.parametrize(
    ("year", "day", "partial", "missing", "status"),
    [
        (None, None, 0, 0, "unavailable"),
        (None, None, 0, 2, "unknown_year"),
        (2005, None, 1, 0, "latest_verified_year"),
        (2005, date(2005, 4, 4), 1, 1, "latest_verified_year"),
        (2005, date(2005, 4, 4), 0, 1, "latest_verified_date"),
    ],
)
def test_last_available_never_asserts_actual_history(year, day, partial, missing, status):
    summary = dict(
        latest_verified_year=year,
        candidate_date=day,
        year_only=partial,
        unknown_year_papers=missing,
        id=None,
    )
    reply = service.latest_page([summary], m.Filters(**SCOPE, offset=40))
    assert reply.status == status and reply.latest_actual_exam == "unknown" and not reply.items
    assert reply.latest_verified_date == (None if partial else day)


def test_repeat_pagination_counts_groups_instead_of_examples():
    ids = [uuid4(), uuid4()]
    rows = [
        question(
            family_id=family,
            family_label="Approved concept",
            session_count=2,
            first_year=2003,
            last_year=2005,
            exam_year=year,
        )
        for family in ids
        for year in (2005, 2003)
    ]
    reply = service.repeats_page(rows, m.Filters(**SCOPE, limit=1))
    assert reply.has_more and len(reply.items) == 1 and reply.items[0].family_id == ids[0]
    assert [q.exam_year for q in reply.items[0].examples] == [2005, 2003]
    assert "guarantee" in reply.notice


def test_read_http_boundaries_and_unknown_metadata(app):
    db = Mock()
    app.dependency_overrides[active_connection] = lambda: db
    with TestClient(app) as client:
        db.scalar.return_value = False
        for name in ("questions", "latest", "repeats"):
            assert client.get("/v1/pyq/" + name, params=SCOPE).status_code == 404
        db.execute.assert_not_called()
        db.scalar.return_value = True
        db.execute.return_value.mappings.return_value.all.return_value = [
            question(marks=None, exam_year=None, raw_text="private", storage_key="private"),
            question(),
        ]
        reply = client.get("/v1/pyq/questions", params=SCOPE | dict(limit=1))
        assert reply.status_code == 200 and reply.headers["cache-control"] == "no-store"
        result = reply.json()
        assert "private" not in reply.text and result["has_more"]
        assert result["items"][0]["marks"] is None and result["items"][0]["exam_year"] is None
        assert result["items"][0]["question_text"] == "Synthetic?"
        assert result["coverage"] == "verified_records_only"
        r = client.get("/v1/pyq/questions", params=SCOPE | dict(debug="synthetic-private"))
        assert r.status_code == 422 and "synthetic-private" not in r.text


def test_group_writes_guarded_and_staff_only(app, monkeypatch):
    app.dependency_overrides[staff_connection] = lambda: object()
    family = m.Family(
        id=uuid4(),
        subject_id=SCOPE["subject_id"],
        label="Test",
        revision=2,
        review_status="approved",
        question_ids=GROUP["question_ids"],
    )
    write = Mock(return_value=family)
    monkeypatch.setattr(repo, "review", write)
    with TestClient(app) as client:
        assert client.post(STAFF, json=GROUP).status_code == 403
        bad = HEADERS | {"Origin": "https://untrusted.invalid"}
        assert client.post(STAFF, json=GROUP, headers=bad).status_code == 403
        write.assert_not_called()
        assert client.post(STAFF, json=GROUP, headers=HEADERS).status_code == 201
        url = STAFF + "/" + str(family.id)
        assert client.patch(url, json=GROUP, headers=HEADERS).status_code == 422
        assert client.patch(url, json=GROUP | dict(revision=1), headers=HEADERS).status_code == 200
        assert (
            client.post(
                url + "/withdraw", json=dict(confirmed=True, revision=2), headers=HEADERS
            ).status_code
            == 200
        )
        assert write.call_count == 3
