"""Offline search contracts, including query privacy and token limits."""

from contextlib import contextmanager
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest
import sqlalchemy as sa
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.auth import identity
from app.auth.provider import Identity
from app.core.config import Settings
from app.indexing import assets
from app.main import create_app
from app.retrieval import queries, service
from app.retrieval.evaluate import dataset, measure
from app.retrieval.schemas import Search

USER = Identity(uuid4(), uuid4())
URL = "/v1/retrieval/search"
VALID = dict(
    question="What is normalization?",
    branch_id=str(uuid4()),
    subject_id=str(uuid4()),
    semester=5,
    syllabus_version_id=str(uuid4()),
)


@pytest.mark.parametrize(
    "change",
    [
        {"semester": 0},
        {"semester": 9},
        {"semester": True},
        {"semester": "5"},
        {"subject_id": None},
        {"branch_id": "bad"},
        {"syllabus_version_id": None},
        {"topic_id": str(uuid4())},
        {"question": " \n"},
        {"question": "?\u200d"},
        {"question": "text\x00"},
        {"question": "x" * 1501},
        {"question": "\u202eSQL"},
        {"source_kind": "private"},
        {"top_k": 0},
        {"top_k": 13},
        {"top_k": False},
        {"top_k": 1.5},
        {"embedding": [1]},
        {"min_score": 0},
        {"user_id": str(uuid4())},
        {"model": "ignored"},
        {"published": False},
    ],
)
def test_invalid_search(change):
    with pytest.raises(ValidationError):
        Search(**(VALID | change))


def test_multilingual_query_normalization():
    body = Search(
        **(VALID | {"question": "\n  तालिका \t me   cafe\u0301 kya hai? "}),
        unit_id=uuid4(),
        topic_id=uuid4(),
    )
    assert body.question == "तालिका me café kya hai?"
    assert body.top_k == 5


class FakeEngine:
    def __init__(self, events):
        self.events = iter(events)
        self.open = False
        self.calls = []

    @contextmanager
    def begin(self):
        assert not self.open
        self.open = True
        try:
            yield self
        finally:
            self.open = False

    def scalar(self, query, params):
        assert self.open
        self.calls.append((query, params))
        event = next(self.events)
        if isinstance(event, Exception):
            raise event
        return event

    def exec_driver_sql(self, query):
        assert self.open and query.startswith("SET LOCAL statement_timeout")


@pytest.fixture
def api():
    app = create_app(Settings(app_env="test", _env_file=None))
    with TestClient(app) as client:
        app.dependency_overrides[identity] = lambda: USER
        yield app, client


def test_no_bearer_or_get_search(api):
    app, client = api
    app.dependency_overrides.clear()
    assert client.post(URL, json=VALID).status_code == 401
    assert client.get(URL).status_code == 405


def test_no_echo_of_sensitive_query(api, caplog):
    _, client = api
    data = VALID | {"top_k": 100, "question": "secret-synthetic"}
    reply = client.post(URL, json=data)
    assert reply.status_code == 422 and reply.headers["cache-control"] == "no-store"
    assert "secret-synthetic" not in reply.text + caplog.text


@pytest.mark.parametrize(
    ("events", "code", "encoded"),
    [
        ([False], 401, False),
        ([True, False], 404, False),
        ([True, True, False], 401, True),
        ([True, True, True, None], 404, True),
        ([True, True, True, sa.exc.SQLAlchemyError("private")], 503, True),
    ],
)
def test_session_and_selection_rechecked(api, events, code, encoded, monkeypatch):
    app, client = api
    app.state.db_engine = FakeEngine(events)
    model = Mock(return_value=([0.1], 8))
    monkeypatch.setattr(app.state.query_encoder, "encode", model)
    res = client.post(URL, json=VALID)
    assert res.status_code == code and model.called == encoded
    assert "private" not in res.text and res.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("matched", [True, False])
def test_scope_binding_and_response_projection(api, matched, monkeypatch):
    app, client = api
    unit, topic = uuid4(), uuid4()
    row = dict(
        chunk_id=uuid4(),
        document_version_id=uuid4(),
        document_revision=1,
        syllabus_version_id=VALID["syllabus_version_id"],
        title="Test",
        kind="notes",
        page_number=1,
        start_char=10,
        end_char=14,
        body="Test",
        score=0.89,
        unit_number=1,
        unit_id=unit,
        topic_id=topic,
        embedding=[0],
        storage_key="private",
    )
    db = FakeEngine([True, True, True, [row] if matched else []])
    app.state.db_engine = db

    def query(text):
        assert not db.open and text == VALID["question"]
        return [1.0] + [0.0] * 383, 9

    monkeypatch.setattr(app.state.query_encoder, "encode", query)
    body = VALID | dict(unit_id=str(unit), topic_id=str(topic), source_kind="notes", top_k=1)
    res = client.post(URL, json=body)
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    assert "private" not in res.text and "embedding" not in res.text
    assert res.json()["status"] == ("matched" if matched else "insufficient_evidence")
    assert len(res.json()["items"]) == int(matched)
    assert all("question" not in params for _, params in db.calls)
    sql, values = db.calls[-1]
    assert sql is service.RETRIEVE and str(values["request_id"]) == res.json()["request_id"]
    assert values["revision"] == assets.REVISION and values["tokens"] == 9
    assert values["unit_id"] == unit and values["topic_id"] == topic
    assert values["source_kind"] == "notes" and values["top_k"] == 1


def test_search_quota_is_separate_and_per_user(api):
    app, client = api
    for _ in range(20):
        app.state.retrieval_attempts.check(str(USER.user_id))
    reply = client.post(URL, json=VALID)
    assert reply.status_code == 429 and reply.headers["retry-after"] == "60"
    app.state.retrieval_attempts.check(str(uuid4()))
    app.state.attempts.check(str(USER.user_id))


def test_lazy_model_reused_and_token_limit_enforced(monkeypatch):
    fake = Mock()
    fake.query_tokens.side_effect = [512, 513]
    fake.embed_query.return_value = [0]
    load_model = Mock(return_value=fake)
    monkeypatch.setattr(queries, "LocalE5", load_model)
    enc = queries.QueryEncoder()
    try:
        load_model.assert_not_called()
        assert enc.encode("question") == ([0], 512)
        with pytest.raises(HTTPException) as error:
            enc.encode("too long")
        assert error.value.status_code == 422
        load_model.assert_called_once()
        fake.embed_query.assert_called_once_with("question")
    finally:
        enc.close()


def test_unknown_model_fails_closed(monkeypatch):
    monkeypatch.setenv("SCHOLAR_EMBEDDING_MODEL", "unknown")
    enc = queries.QueryEncoder()
    try:
        with pytest.raises(HTTPException) as error:
            enc.encode("test")
        assert error.value.status_code == 503 and "unknown" not in error.value.detail
    finally:
        enc.close()


def test_slow_running_inference_keeps_slot(monkeypatch):
    started, release = Event(), Event()
    enc = queries.QueryEncoder()

    def slow(text):
        started.set()
        release.wait(5)
        return [1], 1

    monkeypatch.setattr(enc, "_encode", slow)
    monkeypatch.setattr(queries, "TIMEOUT", 0.2)
    try:
        with pytest.raises(HTTPException) as error:
            enc.encode("first")
        assert error.value.status_code == 503 and started.is_set()
        assert enc._capacity.acquire(blocking=False)
        with pytest.raises(HTTPException) as busy:
            enc.encode("another")
        assert busy.value.headers["Retry-After"] == "2"
        enc._capacity.release()
    finally:
        release.set()
        enc.close()


def test_metric_denominators_and_missing_answers():
    cases = [["en", "a", [1, 2]], ["hi", "b", [3]], ["hinglish", "c", []], ["en", "d", []]]
    results = {"a": [5, 2, 2], "b": [], "c": [], "d": [1]}
    assert measure(cases, results.__getitem__) == {
        "answerable": 2,
        "top1_hits": 0,
        "precision@5": 0.1,
        "recall@5": 0.25,
        "mrr@5": 0.25,
        "correct_returned": 1,
        "total_returned": 4,
        "unanswerable": 2,
        "correct_abstentions": 1,
    }


def test_labels_do_not_overlap_calibration():
    data = dataset()
    questions = {q for _, q, _ in data["test"]}
    assert len(questions) == 12 and questions.isdisjoint(q for q, _ in data["calibration"])
    for language in ("en", "hi", "hinglish"):
        labels = [gold for lang, _, gold in data["test"] if lang == language]
        assert len(labels) == 4 and labels.count([]) == 1
        assert all(1 <= i <= len(data["pages"]) for group in labels for i in group)


def test_local_query_matches_registered_adapter():
    if not all((assets.directory() / p).is_file() for p in assets.FILES):
        pytest.skip("Pinned weights are not installed")
    enc = queries.QueryEncoder()
    try:
        vector, count = enc.encode("कुंजी का क्या काम है?")
        assert len(vector) == assets.DIM and 1 <= count <= 512
        assert sum(x * x for x in vector) == pytest.approx(1.0, abs=1e-5)
        with pytest.raises(HTTPException) as exc:
            enc.encode("a " * 700)
        assert exc.value.status_code == 422
    finally:
        enc.close()
