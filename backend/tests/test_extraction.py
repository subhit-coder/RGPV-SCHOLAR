"""Local synthetic documents, isolated parser, job and API contracts."""

import json
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.admin import admin_connection
from app.core.config import Settings
from app.db.verify_extraction import DIGITAL, SCAN, sample_pdf
from app.extraction import languages, parse_pdf, worker
from app.main import create_app
from app.storage.client import StorageError
from app.storage.validation import page_count


@pytest.fixture
def models():
    folder = languages.directory()
    if not all((folder / f"{code}.traineddata").exists() for code in languages.DATA):
        pytest.skip("Install OCR packs with python -m app.extraction.languages --install")
    languages.verify_models(folder)
    return folder


def test_digital_blank_and_raw_text_without_models(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHOLAR_TESSDATA", str(tmp_path))
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 80), "Page one")
        doc.new_page()
        doc.new_page().insert_text((50, 80), "Last page")
        result = worker.extract(doc.tobytes(), 3)
    assert [x["cleaned_text"] for x in result] == ["Page one", "", "Last page"]
    assert result[0]["raw_text"].endswith("\n")
    assert [x["page_number"] for x in result] == [1, 2, 3]
    assert not any(x["used_ocr"] for x in result)


def test_clean_preserves_meaningful_characters():
    assert parse_pdf.clean("  e\u0301  \r\n\n\nx = 2  \x00\u200b\n") == "é\n\nx = 2"
    assert parse_pdf.clean("भारत परीक्षा विज्ञान") == "भारत परीक्षा विज्ञान"


def test_live_parser_on_generated_mixed_pdf(models):
    data = sample_pdf()
    digital, scan = worker.extract(data, page_count(data))
    assert not digital["used_ocr"] and DIGITAL in digital["cleaned_text"]
    assert scan["used_ocr"] and SCAN in scan["cleaned_text"]
    assert [digital["page_number"], scan["page_number"]] == [1, 2]


def test_hindi_scan_preserves_conjuncts(models):
    with pymupdf.open() as source, pymupdf.open() as doc:
        paper = source.new_page(width=580, height=160)
        paper.insert_htmlbox(
            (25, 30, 564, 140), "भारत परीक्षा विज्ञान 12345", css="*{font-size:36pt;}"
        )
        page = doc.new_page(width=580, height=160)
        page.insert_image(page.rect, pixmap=paper.get_pixmap(dpi=180))
        assert not page.get_text().strip()
        result = worker.extract(doc.tobytes(deflate=True), 1)[0]
    # Tesseract may merge adjacent Devanagari words.
    assert result["used_ocr"]
    assert "भारतपरीक्षाविज्ञान12345" in "".join(result["cleaned_text"].split())


def test_embedded_image_with_selectable_header(models):
    with pymupdf.open() as source, pymupdf.open() as doc:
        paper = source.new_page(width=500, height=160)
        paper.insert_text((30, 70), SCAN, fontsize=22)
        page = doc.new_page(width=500, height=220)
        page.insert_text((30, 30), "Selectable header", fontsize=15)
        page.insert_image((0, 60, 500, 220), pixmap=paper.get_pixmap(dpi=180))
        result = worker.extract(doc.tobytes(deflate=True), 1)[0]
    assert result["used_ocr"]
    assert "Selectable header" in result["cleaned_text"]
    assert SCAN in result["cleaned_text"]


def test_no_ocr_models_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHOLAR_TESSDATA", str(tmp_path))
    with pytest.raises(worker.ExtractionError, match="ocr_unavailable"):
        worker.extract(sample_pdf(), 2)


def test_invalid_models_are_never_used(tmp_path):
    (tmp_path / "eng.traineddata").write_bytes(b"incorrect")
    with pytest.raises(ValueError, match="Invalid OCR data"):
        languages.verify_models(tmp_path)


def test_invalid_download_not_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(
        languages.httpx2,
        "get",
        lambda *args, **kwargs: SimpleNamespace(status_code=200, content=b"wrong"),
    )
    with pytest.raises(ValueError):
        languages.verify_models(tmp_path, install=True)
    assert not list(tmp_path.iterdir())


def test_rejects_unreadable_and_encrypted_document():
    with pymupdf.open() as doc:
        doc.new_page()
        with pytest.raises(worker.ExtractionError, match="no_text"):
            worker.extract(doc.tobytes(), 1)
        data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="test")
        with pytest.raises(worker.ExtractionError, match="invalid_pdf"):
            worker.extract(data, 1)


def test_render_limit_on_unreasonable_physical_size(tmp_path):
    with pymupdf.open() as doc:
        page = doc.new_page(width=10000, height=10000)
        page.draw_line((10, 10), (200, 200))
        with pytest.raises(parse_pdf.Rejected, match="render_limit"):
            parse_pdf.parse(doc.tobytes(), tmp_path)


@pytest.mark.parametrize("limit", ["MAX_PAGE", "MAX_OUTPUT"])
def test_limits_block_partial_results(limit, tmp_path, monkeypatch):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 50), "Private text")
        monkeypatch.setattr(parse_pdf, limit, 5)
        with pytest.raises(parse_pdf.Rejected, match="text_limit"):
            parse_pdf.parse(doc.tobytes(), tmp_path)


def test_worker_subprocess_strips_secrets_and_timeout_details(monkeypatch):
    names = ("SUPABASE_STORAGE_KEY", "SUPABASE_DB_PASSWORD", "RGPV_NEW_WORKER_PASSWORD")
    for name in names:
        monkeypatch.setenv(name, "private")

    def timed_out(args, **options):
        assert all(name not in options["env"] for name in names)
        assert "-I" in args and options["stderr"] == subprocess.DEVNULL
        assert options["timeout"] == 300 and "private" not in " ".join(args)
        raise subprocess.TimeoutExpired(args, 300, output=b"private")

    monkeypatch.setattr(worker.subprocess, "run", timed_out)
    with pytest.raises(worker.ExtractionError, match="^parser_timeout$"):
        worker.extract(b"private", 1)


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"error": "private error text"}, "worker_error"),
        ([], "invalid_pages"),
        ([{"page_number": 2}], "invalid_pages"),
        ([{"page_number": 1, "raw_text": "", "cleaned_text": "", "used_ocr": False}], "no_text"),
        (
            [{"page_number": 1, "raw_text": "raw", "cleaned_text": "x", "used_ocr": "false"}],
            "invalid_pages",
        ),
    ],
)
def test_invalid_parser_results_are_redacted(monkeypatch, payload, code):
    result = SimpleNamespace(returncode=0, stdout=json.dumps(payload).encode())
    monkeypatch.setattr(worker.subprocess, "run", lambda *args, **kwargs: result)
    with pytest.raises(worker.ExtractionError, match=f"^{code}$"):
        worker.extract(b"sample", 1)


def test_idle_does_not_download(monkeypatch):
    storage = Mock()
    monkeypatch.setattr(worker, "claim", lambda *args: None)
    assert worker.process_one(Mock(), storage) == "idle"
    assert not storage.mock_calls


def test_download_failure_does_not_save(monkeypatch):
    storage = Mock()
    storage.download.side_effect = StorageError("private")
    lease = worker.Lease(uuid4(), uuid4(), 1, uuid4(), "sha", 20, 2)
    monkeypatch.setattr(worker, "claim", lambda *args: lease)
    engine = Mock()
    fail = Mock(return_value="queued")
    monkeypatch.setattr(worker, "fail", fail)
    assert worker.process_one(engine, storage) == "queued"
    storage.download.assert_called_once_with(lease.ticket_id, "sha", 20)
    fail.assert_called_once_with(engine, lease, "storage_error")
    assert not engine.mock_calls


@pytest.mark.parametrize("role", ["scholar_api.project", "postgres", None])
def test_refuse_non_worker_credentials(role):
    assert worker.run(SimpleNamespace(supabase_db_user=role), check=True, once=False) == 2


def test_admin_retry_and_query_validation():
    app = create_app(Settings(app_env="test", _env_file=None))
    conn = Mock()
    app.dependency_overrides[admin_connection] = lambda: conn
    job = uuid4()
    path = f"/v1/admin/ingestion-jobs/{job}/retry"
    headers = {"X-Scholar-Client": "web"}
    with TestClient(app) as browser:
        assert browser.post(path).status_code == 403
        assert browser.get("/v1/admin/ingestion-jobs?state=madeup").status_code == 422
        for query in ("page_number=0", "page_number=501", "limit=11", "extra=1"):
            response = browser.get(f"/v1/admin/documents/{job}/pages?{query}")
            assert response.status_code == 422
        assert not conn.mock_calls
        conn.scalar.return_value = False
        assert browser.post(path, headers=headers).status_code == 409
        conn.scalar.return_value = True
        response = browser.post(path, headers=headers)
        assert response.status_code == 202
        assert response.json() == {"id": str(job), "state": "queued"}
        assert response.headers["cache-control"] == "no-store"
