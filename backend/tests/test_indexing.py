"""Synthetic passages and exact source offsets. No academic records or cloud access."""

import json
import math
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import indexing
from app.api.admin import admin_connection
from app.core.config import Settings
from app.indexing import assets, chunks, encoder, worker
from app.indexing.inference import encode
from app.main import create_app

DOC = uuid4()
UNIT = uuid4()
ITEM = dict(page_number=1, start_char=0, end_char=15, unit_id=str(UNIT))
DATA = dict(
    review_revision=3, syllabus_version_id=str(uuid4()), outline_token="a" * 64, sections=[ITEM]
)
URL = f"/v1/admin/documents/{DOC}/index-jobs"


def section(text, number=0, start=0):
    return dict(body=text, section_number=number, start_char=start, end_char=start + len(text))


def test_two_topics_never_mix_or_cross_pages():
    texts = ["Synthetic topic one. ", "अभ्यास के लिए हिंदी पाठ।"]
    parts = chunks.plan([section(texts[0], 0, 12), section(texts[1], 1, 32)], len)
    assert [s.section_number for s in parts] == [0, 1]
    assert [s.start_char for s in parts] == [12, 32]
    assert [s.body for s in parts] == texts


@pytest.mark.parametrize(
    "body",
    [
        "abc" * 2000,
        "Paragraph.\n\nNext sentence. " * 70,
        "यह केवल एक अभ्यास है। " * 90,
        "A test 👋. " * 432,
    ],
)
def test_coverage_overlap_and_exact_offsets(body):
    parts = chunks.plan([section(body, start=37)], len)
    assert len(parts) > 1
    assert parts[0].start_char == 37
    assert parts[-1].end_char == len(body) + 37
    for part in parts:
        assert part.body == body[part.start_char - 37 : part.end_char - 37]
        assert 0 < part.tokens <= chunks.TARGET
    for a, b in zip(parts, parts[1:], strict=False):
        assert a.start_char < b.start_char <= a.end_char < b.end_char
        assert a.end_char - b.start_char <= chunks.OVERLAP


def test_prefers_paragraph_to_middle_of_sentence():
    text = "X" * 282 + "\n\n" + "second sentence " * 46
    first = chunks.plan([section(text)], len)[0]
    assert first.body.endswith("\n\n")


@pytest.mark.parametrize(
    "parts",
    [
        [],
        [section("   ")],
        [section("bad", 5)],
        [section("bad") | {"end_char": 42}],
        [section("a" * 300001)],
    ],
)
def test_invalid_sources_rejected(parts):
    with pytest.raises(chunks.LimitError):
        chunks.plan(parts, len)


def test_refuse_too_many_chunks(monkeypatch):
    monkeypatch.setattr(chunks, "MAX_CHUNKS", 1)
    with pytest.raises(chunks.LimitError):
        chunks.plan([section("word " * 200)], len)


def test_mean_pool_ignores_pad_and_normalizes():
    matrix = np.zeros((1, 3, 384), dtype=np.float32)
    matrix[0, 0, 0], matrix[0, 1, 1] = 3, 4
    matrix[0, 2, 0] = 1000
    vec = encoder.normalized_mean(matrix, np.array([[1, 1, 0]]))[0]
    assert vec[:2] == pytest.approx([0.6, 0.8])
    assert math.hypot(*vec) == pytest.approx(1.0)


@pytest.mark.parametrize("fill", [0.0, math.nan, math.inf])
def test_invalid_hidden_states_rejected(fill):
    with pytest.raises(ValueError):
        encoder.normalized_mean(np.full((1, 2, 384), fill), np.ones((1, 2)))


def test_assets_wrong_digest_and_missing_file(tmp_path):
    with pytest.raises(OSError):
        assets.prepare(tmp_path)
    fake = tmp_path / "tokenizer.json"
    fake.write_bytes(b"bad")
    with pytest.raises(ValueError):
        assets.verify(fake, 3, "a" * 64)


@pytest.fixture(scope="module")
def local_model():
    root = assets.directory()
    if not all((root / file).is_file() for file in assets.FILES):
        pytest.skip("Run python -m app.indexing.assets --install for local inference")
    return encoder.LocalE5(root)


def test_real_local_multilingual_model(local_model):
    texts = ["Synthetic test passage.", "यह एक परीक्षण है।", "Ye ek test hai."]
    parts = encode([section(t, i) for i, t in enumerate(texts)], local_model)
    assert len(parts) == 3
    for n, p in enumerate(parts):
        assert len(p["vector"]) == 384
        assert math.hypot(*p["vector"]) == pytest.approx(1, abs=1e-5)
        assert p["tokens"] == local_model.count(texts[n])
        assert "body" not in p
    query = local_model.embed_query("परीक्षण")
    assert len(query) == 384 and math.hypot(*query) == pytest.approx(1, abs=1e-5)


def test_real_token_limits_no_silent_truncation(local_model):
    body = "यह एक अभ्यास है। Synthetic example for measuring token limits. " * 85
    result = chunks.plan([section(body)], local_model.count)
    assert len(result) > 1 and result[-1].end_char == len(body)
    assert all(p.tokens <= 512 for p in result)
    with pytest.raises(ValueError):
        local_model.embed_passages([body])


def test_worker_credentials_removed_timeout_hidden(monkeypatch):
    monkeypatch.setenv("SUPABASE_DB_PASSWORD", "private")
    monkeypatch.setenv("SUPABASE_STORAGE_KEY", "private")

    def run(args, **kwargs):
        assert "-I" in args and "private" not in str(args)
        assert all(not k.startswith("SUPABASE_") for k in kwargs["env"])
        assert kwargs["timeout"] == 300 and kwargs["stderr"] == subprocess.DEVNULL
        raise subprocess.TimeoutExpired(args, 300, output=b"private")

    monkeypatch.setattr(worker.subprocess, "run", run)
    with pytest.raises(worker.ProcessingError, match="^inference_timeout$"):
        worker.infer([section("private")])


@pytest.mark.parametrize("vec", [[0.0] * 384, [1.0] * 384, [math.nan] * 384, [1.0]])
def test_worker_rejects_corrupt_vector(monkeypatch, vec):
    result = SimpleNamespace(returncode=0, stdout=json.dumps([{"vector": vec}]).encode())
    monkeypatch.setattr(worker.subprocess, "run", lambda *a, **kw: result)
    with pytest.raises(worker.ProcessingError, match="invalid_output"):
        worker.infer([])


def test_idle_and_model_mismatch_do_not_encode(monkeypatch):
    engine = Mock()
    monkeypatch.setattr(worker, "claim", lambda *a: None)
    infer = Mock()
    monkeypatch.setattr(worker, "infer", infer)
    assert worker.process_one(engine) == "idle"
    lease = dict(
        provider="other", model_name=assets.MODEL, revision=assets.REVISION, dimensions=384
    )
    monkeypatch.setattr(worker, "claim", lambda *a: lease)
    fail = Mock(return_value="failed")
    monkeypatch.setattr(worker, "fail", fail)
    assert worker.process_one(engine) == "failed"
    fail.assert_called_once_with(engine, lease, "model_mismatch")
    infer.assert_not_called()


@pytest.mark.parametrize("role", ["postgres", "scholar_api.project", None])
def test_refuse_nonworker_login(role):
    assert worker.run(SimpleNamespace(supabase_db_user=role), check=True, once=False) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"sections": []},
        {"sections": [ITEM, ITEM]},
        {"sections": [ITEM | {"page_number": 2}, ITEM]},
        {"sections": [ITEM | {"end_char": 0}]},
        {"sections": [ITEM | {"body": "untrusted"}]},
        {"sections": [ITEM | {"start_char": True}]},
        {"sections": [ITEM | {"unit_id": None}]},
        {"sections": [ITEM | {"page_number": 501}]},
        {"sections": [ITEM | {"end_char": 200000}, ITEM | {"page_number": 2, "end_char": 200000}]},
        {"review_revision": -1},
        {"provider": "unknown"},
        {"vector": [1, 0]},
        {"outline_token": "bad"},
    ],
)
def test_admin_cannot_inject_content_or_unordered_spans(changes):
    with pytest.raises(ValidationError):
        indexing.IndexRequest.model_validate(DATA | changes)


def test_api_guard_bounds_and_redaction():
    app = create_app(Settings(app_env="test", _env_file=None))
    conn = Mock()
    app.dependency_overrides[admin_connection] = lambda: conn
    with TestClient(app) as browser:
        assert browser.post(URL, json=DATA).status_code == 403
        response = browser.post(
            URL, json=DATA | {"raw_text": "private"}, headers={"X-Scholar-Client": "web"}
        )
        assert response.status_code == 422 and "private" not in response.text
        assert response.headers["cache-control"] == "no-store"
        assert browser.get("/v1/admin/index-jobs?limit=101").status_code == 422
        assert not conn.mock_calls
