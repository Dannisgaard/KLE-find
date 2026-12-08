"""Document upload: extraction for each format and the rules for rejected files."""

import io
from pathlib import Path

import docx
import httpx

from app.core.config import get_settings
from app.services.document import extract_text

DATA = Path(__file__).resolve().parent / "data"
CASE = "Ansøgning om byggetilladelse til carport"
FAKE_CPR = "010170-1234"


def _docx_bytes(text: str) -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


async def _upload(client: httpx.AsyncClient, filename: str, data: bytes, count: int = 3) -> httpx.Response:
    return await client.post(
        "/api/v1/suggestions/document",
        files={"file": (filename, data, "application/octet-stream")},
        data={"count": str(count)},
    )


def test_extracts_text_from_docx() -> None:
    assert extract_text("sag.docx", _docx_bytes(CASE)) == CASE


def test_extracts_text_from_pdf() -> None:
    text = extract_text("sag.pdf", (DATA / "sample.pdf").read_bytes())

    assert "byggetilladelse" in text


def test_extracts_text_from_txt_and_md() -> None:
    assert extract_text("sag.txt", CASE.encode("utf-8")) == CASE
    assert extract_text("sag.MD", CASE.encode("utf-8")) == CASE


def test_reads_windows_1252_text() -> None:
    assert extract_text("sag.txt", CASE.encode("cp1252")) == CASE


async def test_docx_upload_gives_suggestions(client: httpx.AsyncClient) -> None:
    response = await _upload(client, "sag.docx", _docx_bytes(CASE))

    assert response.status_code == 200
    assert "02.02.00" in [s["number"] for s in response.json()["suggestions"]]


async def test_pdf_upload_gives_suggestions(client: httpx.AsyncClient) -> None:
    response = await _upload(client, "sag.pdf", (DATA / "sample.pdf").read_bytes())

    assert response.status_code == 200
    assert "02.02.00" in [s["number"] for s in response.json()["suggestions"]]


async def test_txt_upload_gives_suggestions(client: httpx.AsyncClient) -> None:
    response = await _upload(client, "sag.txt", CASE.encode("utf-8"))

    assert response.status_code == 200
    assert response.json()["reranked"] is True


async def test_old_word_format_is_rejected_with_415(client: httpx.AsyncClient) -> None:
    response = await _upload(client, "sag.doc", b"\xd0\xcf\x11\xe0 not really a doc")

    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_file_type"


async def test_oversized_file_is_rejected_with_413(client: httpx.AsyncClient) -> None:
    too_large = b"a" * (get_settings().max_filesize_bytes + 1)

    response = await _upload(client, "sag.txt", too_large)

    assert response.status_code == 413
    assert response.json()["code"] == "too_large"


async def test_corrupt_docx_is_rejected_with_422(client: httpx.AsyncClient) -> None:
    response = await _upload(client, "sag.docx", b"this is not a zip file")

    assert response.status_code == 422
    assert response.json()["code"] == "unreadable_document"


async def test_cpr_in_document_is_rejected_without_the_number(client: httpx.AsyncClient) -> None:
    response = await _upload(client, "sag.txt", f"Sag vedr. {FAKE_CPR}".encode("utf-8"))

    assert response.status_code == 422
    assert response.json()["code"] == "cpr_found"
    assert "010170" not in response.text
