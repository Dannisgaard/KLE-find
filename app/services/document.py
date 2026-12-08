"""Text extraction from uploaded documents: .docx, .pdf, .txt and .md.

Only the text is taken out. Images, macros and metadata are ignored. The file
type is decided by the extension and checked against the allowed list. Old
Word files (.doc) are not supported and give 415.
"""

import io
import zipfile
from pathlib import PurePosixPath

import docx
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import Settings
from app.core.exceptions import TooLargeError, UnreadableDocumentError, UnsupportedFileTypeError

SUPPORTED_EXTENSIONS = frozenset({".docx", ".pdf", ".txt", ".md"})


def check_size(data: bytes, settings: Settings) -> None:
    if len(data) > settings.max_filesize_bytes:
        raise TooLargeError(
            f"Filen er større end {settings.max_filesize_mb} MB"
        )


def extract_text(filename: str, data: bytes) -> str:
    """Returns the text of the document. Raises for unsupported or unreadable files."""
    extension = PurePosixPath(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            "Filtypen understøttes ikke. Brug .docx, .pdf, .txt eller .md"
        )

    if extension == ".docx":
        return _docx_text(data)
    if extension == ".pdf":
        return _pdf_text(data)
    return _plain_text(data)


def _docx_text(data: bytes) -> str:
    try:
        document = docx.Document(io.BytesIO(data))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise UnreadableDocumentError("Filen kunne ikke læses som .docx") from exc

    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(part for part in parts if part.strip())


def _pdf_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UnreadableDocumentError("Krypterede pdf-filer kan ikke læses")
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except UnreadableDocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, IndexError) as exc:
        raise UnreadableDocumentError("Filen kunne ikke læses som pdf") from exc


def _plain_text(data: bytes) -> str:
    # UTF-8 first. Windows-1252 is common for files saved in Danish Windows programs.
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnreadableDocumentError("Teksten kunne ikke læses som UTF-8 eller Windows-1252")
