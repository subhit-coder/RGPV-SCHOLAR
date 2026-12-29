"""HTTP contract checks with isolated synthetic rows. Live SQL runs in verify_catalog."""

from uuid import uuid4

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.auth import identity
from app.api.catalog import active_connection
from app.auth.provider import Identity
from app.catalog import repository as repo
from app.catalog.drafts import PILOT, Pilot
from app.catalog.editor import UnitEdit
from app.core.config import Settings
from app.main import create_app

BASE = "/v1/catalog"
VID = uuid4()
BRANCH = uuid4()
SUBJECT = uuid4()
SCOPE = {"branch_id": str(BRANCH), "semester": 5, "subject_id": str(SUBJECT)}


@pytest.fixture
def app():
    return create_app(Settings(app_env="test", _env_file=None))


@pytest.fixture
def client(app):
    app.dependency_overrides[active_connection] = lambda: object()
    with TestClient(app) as browser:
        yield browser


def version():
    return dict(
        id=VID,
        scheme="Synthetic",
        effective_from=None,
        branch_id=BRANCH,
        branch_name="Synthetic branch",
        branch_code="TEST",
        semester=5,
        subject_id=SUBJECT,
        subject_name="Synthetic subject",
        subject_code="TEST-1",
        document_version_id=uuid4(),
        revision=2,
        source_title="Synthetic source",
        storage_key="never expose",
    )


def test_catalog_requires_bearer_and_no_cache(app):
    with TestClient(app) as browser:
        paths = browser.get("/openapi.json").json()["paths"]
        routes = [path for path in paths if path.startswith(BASE)]
        assert len(routes) == 6
        for route in routes:
            assert list(paths[route]) == ["get"]
            assert paths[route]["get"]["security"]
            path = route.replace("{version_id}", str(VID)).replace("{number}", "2")
            response = browser.get(path)
            assert response.status_code == 401
            assert response.headers["Cache-Control"] == "no-store"


def test_missing_db_fails_closed(app):
    app.dependency_overrides[identity] = lambda: Identity(uuid4(), uuid4())
    with TestClient(app) as browser:
        assert browser.get(BASE + "/branches").status_code == 503


@pytest.mark.parametrize(
    ("route", "params"),
    [
        ("/branches", {"limit": 0}),
        ("/branches", {"limit": 101}),
        ("/branches", {"offset": -1}),
        ("/semesters", {}),
        ("/subjects", {"branch_id": BRANCH, "semester": 9}),
        ("/versions", {"branch_id": BRANCH, "semester": 5}),
        ("/versions", {**SCOPE, "status": "draft"}),
        ("/versions/not-a-uuid", {}),
        (f"/versions/{VID}/units/0", {}),
    ],
)
def test_invalid_scope_is_redacted(client, route, params):
    response = client.get(BASE + route, params=params)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request fields"}


def test_cascading_selectors_and_page_bounds(client, monkeypatch):
    seen = []

    def read(conn, query, limit, offset):
        seen.append(dict(query.compile().params))
        assert (limit, offset) == (1, 2)
        return [{"id": BRANCH, "code": "TEST", "name": "Synthetic"}, {"id": uuid4()}]

    monkeypatch.setattr(repo, "read_page", read)
    for path, params in (("branches", {}), ("subjects", {"branch_id": BRANCH, "semester": 5})):
        response = client.get(f"{BASE}/{path}", params={**params, "limit": 1, "offset": 2})
        assert response.status_code == 200
        result = response.json()
        assert result["has_more"] and len(result["items"]) == 1
    assert set(seen[-1].values()) == {BRANCH, 5}
    monkeypatch.setattr(repo, "read_page", lambda *_: [{"number": 5}])
    assert client.get(BASE + "/semesters", params={"branch_id": BRANCH}).json()["items"] == [
        {"number": 5}
    ]


def test_versions_are_scoped_and_private_fields_omitted(client, monkeypatch):
    def read(conn, query, limit, offset):
        assert set(query.compile().params.values()) == {BRANCH, 5, SUBJECT}
        return [version()]

    monkeypatch.setattr(repo, "read_page", read)
    response = client.get(BASE + "/versions", params=SCOPE)
    assert response.status_code == 200
    data = response.json()["items"][0]
    assert data["id"] == str(VID) and data["source"]["revision"] == 2
    assert "storage_key" not in response.text and "never expose" not in response.text


def test_hidden_and_unknown_versions_share_empty_behavior(client, monkeypatch):
    monkeypatch.setattr(repo, "read_page", lambda *_: [])
    monkeypatch.setattr(repo, "read_outline", lambda *_: [])
    assert client.get(BASE + "/branches").json() == {
        "items": [],
        "limit": 25,
        "offset": 0,
        "has_more": False,
    }
    for path in (f"/versions/{VID}", f"/versions/{VID}/units/2"):
        assert client.get(BASE + path).status_code == 404


def test_outline_groups_topics_and_respects_unit_number(client, monkeypatch):
    header = version()
    uid = uuid4()

    def read(conn, vid, number):
        assert vid == VID and number in {None, 2}
        rows = [
            dict(
                header,
                unit_id=uid,
                unit_number=2,
                unit_title="Synthetic unit",
                topic_id=uuid4(),
                topic_position=n,
                topic_title=f"Synthetic topic {n}",
            )
            for n in [1, 2]
        ]
        if number is None:
            rows.append(
                dict(header, unit_id=uuid4(), unit_number=3, unit_title="Empty unit", topic_id=None)
            )
        return rows

    monkeypatch.setattr(repo, "read_outline", read)
    path = f"{BASE}/versions/{VID}"
    assert client.get(path).json()["units"][1]["topics"] == []
    units = client.get(path + "/units/2").json()["units"]
    assert len(units) == 1 and units[0]["number"] == 2
    assert [t["position"] for t in units[0]["topics"]] == [1, 2]


def test_private_manifest_validation():
    data = Pilot.model_validate_json(PILOT.read_bytes()).model_dump()
    assert len(data["subjects"]) == 2
    for change in (
        {"status": "published"},
        {"semester": 9},
        {"subjects": data["subjects"][:1] * 2},
        {"source_url": "https://www.rgpv.ac.in.example.com/test.pdf"},
    ):
        with pytest.raises(ValidationError):
            Pilot.model_validate(data | change)


def test_scoped_selects_never_read_raw_tables():
    for query in (
        repo.branches(),
        repo.semesters(BRANCH),
        repo.subjects(BRANCH, 5),
        repo.schemes(BRANCH, 5, SUBJECT),
    ):
        assert isinstance(query, sa.Select)
        assert query.get_final_froms() == [repo.versions]


@pytest.mark.parametrize(
    "invalid",
    [
        {"title": "  "},
        {"topics": {0: "Synthetic topic"}},
        {"topics": {2: " "}},
        {"number": 0},
        {"status": "published"},
        {"document_version_id": None},
    ],
)
def test_reject_invalid_draft_edit(invalid):
    valid = dict(version_id=VID, document_version_id=uuid4(), number=2, title="Synthetic")
    with pytest.raises(ValidationError):
        UnitEdit.model_validate(valid | invalid)
