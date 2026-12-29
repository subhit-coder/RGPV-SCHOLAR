"""Private PDF contracts. Provider requests are intercepted in offline tests."""

from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx2
import pymupdf
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.api import admin as admin_api
from app.api import review as review_api
from app.api.auth import current_account, identity
from app.auth.provider import Identity
from app.core.config import Settings
from app.main import create_app
from app.storage import service, validation
from app.storage.client import BUCKET, LIMIT, PDF, Storage, StorageError, object_key
from app.storage.repository import DocumentInfo
from app.storage.validation import Metadata, check_file, page_count

PATH = "/v1/admin/documents"
HDR = {"X-Scholar-Client": "web"}
META = {"kind": "exam", "title": "Synthetic", "rights": "Created for isolated tests only"}
TICKET = uuid4()
DATA = b"%PDF-1.7\nfixture\n%%EOF"


def generated(*, attachment=False, protected=False):
    with pymupdf.open() as doc:
        doc.new_page()
        if attachment:
            doc.embfile_add("fixture.txt", b"fixture")
        if protected:
            return doc.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="test-owner", user_pw="test-user"
            )
        return doc.tobytes()


def test_parser_validates_without_credentials(monkeypatch):
    monkeypatch.setenv("SUPABASE_STORAGE_KEY", "test-only")
    original = validation.subprocess.run

    def run(*args, **kwargs):
        assert "SUPABASE_STORAGE_KEY" not in kwargs["env"]
        assert kwargs["timeout"] == 15
        return original(*args, **kwargs)

    monkeypatch.setattr(validation.subprocess, "run", run)
    assert page_count(generated()) == 1
    for data in (DATA, generated(attachment=True), generated(protected=True)):
        with pytest.raises(HTTPException) as exc:
            page_count(data)
        assert exc.value.status_code == 422


@pytest.mark.parametrize(
    ("name", "mime", "body", "status"),
    [
        ("../private.pdf", PDF, DATA, 415),
        ("fake.txt", PDF, DATA, 415),
        ("bad.pdf", "image/png", DATA, 415),
        ("bad.pdf", PDF, b"fake", 422),
        ("large.pdf", PDF, b"x" * (LIMIT + 1), 413),
        ("bad.pdf", PDF, DATA + b"trailing", 422),
    ],
    ids=["invalid-path", "extension", "mime", "invalid-header", "oversize", "trailing-data"],
)
def test_reject_unsafe_files(name, mime, body, status):
    with pytest.raises(HTTPException) as exc:
        check_file(name, mime, body)
    assert exc.value.status_code == status


@pytest.mark.parametrize(
    "fields",
    [
        {"rights": ""},
        {"status": "published"},
        {"source_url": "http://example.com/a.pdf"},
        {"source_url": "https://example.com/a?token=private"},
        {"kind": "other"},
        {"source_url": "https://a:b@example.com/"},
    ],
)
def test_metadata_validation(fields):
    with pytest.raises(ValidationError):
        Metadata.model_validate(META | fields)


@pytest.fixture
def admin():
    app = create_app(Settings(app_env="test", _env_file=None))
    user = Identity(uuid4(), uuid4())
    app.dependency_overrides[identity] = lambda: user
    app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["admin"])
    app.state.storage = object()
    with TestClient(app) as browser:
        yield browser


def test_storage_requires_authorized_user(admin):
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["student"])
    assert admin.post(PATH, headers=HDR, content=b"not parsed").status_code == 403
    assert admin.get(f"{PATH}/{TICKET}/download").status_code == 403


def test_authorized_uploader(admin, monkeypatch):
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["uploader"])
    save = Mock(
        return_value=DocumentInfo(
            id=TICKET,
            document_id=uuid4(),
            title="Synthetic",
            kind="exam",
            revision=1,
            review_status="draft",
            publication_status="unpublished",
            created_at=datetime.now(UTC),
            byte_size=len(DATA),
            page_count=1,
        )
    )
    monkeypatch.setattr(service, "upload", save)
    files = {"file": ("unit.pdf", DATA, PDF)}
    assert admin.post(PATH, files=files, data=META).status_code == 403
    assert admin.post(PATH, headers=HDR, files=files, data={"title": "test"}).status_code == 422
    assert admin.post(PATH, headers=HDR, files=files, data=META | {"extra": "x"}).status_code == 422
    result = admin.post(PATH, headers=HDR, files=files, data=META)
    assert result.status_code == 201 and result.json()["id"] == str(TICKET)
    assert save.call_count == 1
    assert "file" not in result.json() and "storage_key" not in result.text
    assert (
        "multipart/form-data"
        in admin.get("/openapi.json").json()["paths"][PATH]["post"]["requestBody"]["content"]
    )


def test_uploader_can_only_submit_new_documents(admin, monkeypatch):
    @contextmanager
    def unauthorized_connection(*_):
        yield Mock(scalar=lambda _: None)

    monkeypatch.setattr(admin_api, "request_connection", unauthorized_connection)
    monkeypatch.setattr(review_api, "request_connection", unauthorized_connection)
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["uploader"])
    save = Mock(
        return_value=DocumentInfo(
            id=TICKET,
            document_id=uuid4(),
            title="Synthetic",
            kind="exam",
            revision=1,
            review_status="draft",
            publication_status="unpublished",
            created_at=datetime.now(UTC),
            byte_size=len(DATA),
            page_count=1,
        )
    )
    monkeypatch.setattr(service, "upload", save)
    files = {"file": ("unit.pdf", DATA, PDF)}
    assert admin.post(PATH, headers=HDR, files=files, data=META).status_code == 201
    assert (
        admin.post(
            PATH, headers=HDR, files=files, data=META | {"document_id": str(uuid4())}
        ).status_code
        == 403
    )
    assert save.call_count == 1
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["admin"])
    assert admin.post(PATH, headers=HDR, files=files, data=META).status_code == 403
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["uploader"])
    assert admin.get(PATH).status_code == 403
    assert admin.get(f"{PATH}/{TICKET}/download").status_code == 403
    assert admin.get("/v1/admin/branches").status_code == 403
    assert admin.get("/v1/review/documents").status_code == 403
    assert admin.post(f"{PATH}/{TICKET}/publish", headers=HDR, json={}).status_code == 403


def test_limits_and_missing_storage(admin):
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["uploader"])
    assert admin.post(PATH, headers=HDR, content=b"bad").status_code == 415
    headers = HDR | {
        "Content-Type": "multipart/form-data; boundary=x",
        "Content-Length": str(LIMIT + 70000),
    }
    assert admin.post(PATH, headers=headers, content=b"").status_code == 413
    admin.app.state.storage = None
    assert admin.post(PATH, headers=HDR).status_code == 503


def test_download_attachment_and_redaction(admin, monkeypatch):
    path = f"{PATH}/{TICKET}/download"
    monkeypatch.setattr(service, "download", lambda *_: DATA)
    response = admin.get(path)
    assert response.content == DATA and "attachment" in response.headers["Content-Disposition"]
    assert "no-store" in response.headers["Cache-Control"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    monkeypatch.setattr(
        service, "download", Mock(side_effect=StorageError("internal-provider-detail"))
    )
    failure = admin.get(path)
    assert failure.status_code == 503 and "internal-provider-detail" not in failure.text


@pytest.fixture
def storage():
    return Storage(
        SimpleNamespace(
            auth_url="https://fixture.invalid/auth/v1",
            supabase_storage_key=SecretStr("synthetic-only"),
        )
    )


def test_storage_pins_object_key_and_never_upserts(storage, monkeypatch):
    call = Mock(return_value=httpx2.Response(409))
    monkeypatch.setattr(httpx2, "request", call)
    assert not storage.put_once(TICKET, DATA)
    assert (
        call.call_args.args[1]
        == f"https://fixture.invalid/storage/v1/object/{BUCKET}/pdf/{TICKET}.pdf"
    )
    kwargs = call.call_args.kwargs
    assert kwargs["follow_redirects"] is False and kwargs["trust_env"] is False
    assert kwargs["headers"]["x-upsert"] == "false"
    with pytest.raises(ValueError):
        object_key("../test.pdf")


@pytest.mark.parametrize(
    "diff",
    [{"public": True}, {"file_size_limit": LIMIT * 2}, {"allowed_mime_types": [PDF, "text/html"]}],
)
def test_refuses_changed_bucket(storage, monkeypatch, diff):
    settings = {
        "id": BUCKET,
        "public": False,
        "file_size_limit": LIMIT,
        "allowed_mime_types": [PDF],
    }
    monkeypatch.setattr(storage, "_request", lambda *_: httpx2.Response(200, json=settings | diff))
    with pytest.raises(StorageError):
        storage.ensure_bucket()


def test_integrity_and_length_guard(storage, monkeypatch):
    class Stream:
        def __enter__(self):
            return SimpleNamespace(
                status_code=200,
                headers={"content-type": PDF},
                iter_raw=lambda **kwargs: iter([DATA]),
            )

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(httpx2, "stream", lambda *_args, **_kwargs: Stream())
    digest = sha256(DATA).hexdigest()
    assert storage.download(TICKET, digest, len(DATA)) == DATA
    with pytest.raises(StorageError):
        storage.download(TICKET, "0" * 64, len(DATA))
    with pytest.raises(StorageError):
        storage.download(TICKET, digest, len(DATA) - 1)


def test_failed_download_leaves_reservation_for_retry(monkeypatch):
    commands = Mock(return_value=TICKET)
    monkeypatch.setattr(service.repo, "command", commands)
    monkeypatch.setattr(service, "page_count", lambda _: 1)
    store = Mock()
    store.download.side_effect = StorageError("mismatch")
    with pytest.raises(StorageError):
        service.upload(None, None, store, Metadata(**META), DATA)
    assert commands.call_count == 1 and commands.call_args.args[2] is service.repo.RESERVE


def test_invalid_bucket_response_is_sanitized(storage, monkeypatch):
    monkeypatch.setattr(storage, "_request", lambda *_: httpx2.Response(200, content=b"private"))
    with pytest.raises(StorageError, match="Invalid bucket metadata"):
        storage.ensure_bucket()


@pytest.mark.parametrize(
    "change",
    [
        {"title": "Hidden\x00value"},
        {"source_url": "https://public.example:bad/file.pdf"},
        {"source_url": "https://public.example:8443/file.pdf"},
    ],
)
def test_invalid_metadata_values(change):
    with pytest.raises(ValidationError):
        Metadata.model_validate(META | change)


def test_server_secrets_are_masked_and_not_interchangeable():
    sample = "sb_secret_" + "x" * 32
    settings = Settings(_env_file=None, supabase_storage_key=sample)
    assert sample not in str(settings)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, supabase_publishable_key=sample)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, supabase_storage_key="sb_publishable_example")


def test_intake_hides_provider_error(admin, monkeypatch):
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["uploader"])
    save = Mock(side_effect=StorageError("provider-private"))
    monkeypatch.setattr(service, "upload", save)
    response = admin.post(
        PATH,
        headers=HDR,
        data=META,
        files={"file": ("test.pdf", DATA, PDF)},
    )
    assert save.call_args.args[3].document_id is None
    assert response.status_code == 503 and "provider-private" not in response.text


def test_overlapping_uploads_are_bounded(admin):
    admin.app.dependency_overrides[current_account] = lambda: SimpleNamespace(roles=["uploader"])
    slots = admin.app.state.upload_slots
    with slots, slots:
        result = admin.post(PATH, headers=HDR)
        assert result.status_code == 429 and result.headers["Retry-After"] == "10"
