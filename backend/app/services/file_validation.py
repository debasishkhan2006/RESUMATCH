"""In-memory file validation: extension, magic bytes, size, and DOCX zip-bomb guards."""

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastapi import UploadFile

from app.config import get_settings
from app.errors import (
    AppError,
    MSG_FILE_TOO_LARGE,
    MSG_INVALID_JD_FORMAT,
    MSG_INVALID_RESUME_FORMAT,
)

FileKind = Literal["resume", "jd"]
FileFormat = Literal["pdf", "docx", "txt"]

ALLOWED_EXTENSIONS: dict[FileKind, set[str]] = {
    "resume": {".pdf", ".docx"},
    "jd": {".pdf", ".docx", ".txt"},
}

READ_CHUNK_SIZE = 64 * 1024  # 64 KB
MAX_DOCX_TOTAL_UNCOMPRESSED = 50 * 1024 * 1024  # 50 MB
MAX_DOCX_MEMBER_UNCOMPRESSED = 20 * 1024 * 1024  # 20 MB


@dataclass(frozen=True)
class ValidatedFile:
    data: bytes
    format: FileFormat
    filename: str


def _format_error(kind: FileKind) -> AppError:
    if kind == "resume":
        return AppError("INVALID_RESUME_FORMAT", MSG_INVALID_RESUME_FORMAT, status_code=400)
    return AppError("INVALID_JD_FORMAT", MSG_INVALID_JD_FORMAT, status_code=400)


async def read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an uploaded file in memory chunks, stopping immediately above max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError("FILE_TOO_LARGE", MSG_FILE_TOO_LARGE, status_code=413)
        chunks.append(chunk)
    return b"".join(chunks)


def _validate_pdf_bytes(data: bytes, kind: FileKind) -> None:
    if not data.startswith(b"%PDF-"):
        raise _format_error(kind)


def _validate_docx_bytes(data: bytes, kind: FileKind) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise _format_error(kind)
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            infos = zf.infolist()
            total_uncompressed = 0
            names: set[str] = set()
            for info in infos:
                if info.file_size > MAX_DOCX_MEMBER_UNCOMPRESSED:
                    raise _format_error(kind)
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_DOCX_TOTAL_UNCOMPRESSED:
                    raise _format_error(kind)
                names.add(info.filename)
            if "word/document.xml" not in names:
                raise _format_error(kind)
    except AppError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError, RuntimeError):
        raise _format_error(kind)


def decode_txt_bytes(data: bytes, kind: FileKind = "jd") -> str:
    """Decode plain text bytes (UTF-8 -> UTF-8-SIG -> Latin-1) rejecting NUL bytes."""
    if not data or b"\x00" in data:
        raise _format_error(kind)
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise _format_error(kind)


async def validate_upload(upload: UploadFile, kind: FileKind) -> ValidatedFile:
    """Validate extension, size, magic bytes, and archive safety purely in memory."""
    settings = get_settings()
    filename = (upload.filename or "").strip()
    ext = Path(filename).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS[kind]:
        raise _format_error(kind)

    data = await read_upload_limited(upload, settings.max_upload_bytes)
    if not data:
        raise _format_error(kind)

    if ext == ".pdf":
        _validate_pdf_bytes(data, kind)
        fmt: FileFormat = "pdf"
    elif ext == ".docx":
        _validate_docx_bytes(data, kind)
        fmt = "docx"
    elif ext == ".txt":
        # Verify decodability and no NUL bytes right away.
        decode_txt_bytes(data, kind)
        fmt = "txt"
    else:
        raise _format_error(kind)

    return ValidatedFile(data=data, format=fmt, filename=filename)
