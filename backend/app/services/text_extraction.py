"""Text extraction for PDF, DOCX, and TXT with sufficiency test and OCR fallback."""

import io
import logging
import posixpath
import re
import zipfile
from dataclasses import dataclass

from docx import Document
from pypdf import PdfReader
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.errors import AppError, MSG_UNREADABLE_FILE
from app.services.file_validation import ValidatedFile, decode_txt_bytes
from app.services.ocr import SUPPORTED_RASTER_EXTS, ocr_docx, ocr_pdf

logger = logging.getLogger("resumefit.extract")

_MULTI_SPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    ocr_used: bool


def normalize_text(text: str) -> str:
    """Normalise whitespace and strip control characters (preserving newlines/tabs)."""
    if not text:
        return ""
    cleaned_chars: list[str] = []
    for ch in text:
        code = ord(ch)
        if ch in ("\n", "\r", "\t"):
            cleaned_chars.append(ch)
        elif code < 32 or code == 127:
            cleaned_chars.append(" ")
        else:
            cleaned_chars.append(ch)
    cleaned = "".join(cleaned_chars).replace("\r\n", "\n").replace("\r", "\n")
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in cleaned.split("\n")]
    normalized = "\n".join(lines)
    return _MULTI_NEWLINE_RE.sub("\n\n", normalized).strip()


def _readable_char_count(text: str) -> int:
    return sum(1 for ch in text if ch.isalnum())


def _is_garbage_char(ch: str) -> bool:
    code = ord(ch)
    if ch == "\ufffd":
        return True
    # Private-use areas
    if 0xE000 <= code <= 0xF8FF or 0xF0000 <= code <= 0xFFFFD or 0x100000 <= code <= 0x10FFFD:
        return True
    if not ch.isspace() and not ch.isprintable():
        return True
    return False


def _garbage_ratio(text: str) -> float:
    non_ws = [ch for ch in text if not ch.isspace()]
    if not non_ws:
        return 1.0
    garbage = sum(1 for ch in non_ws if _is_garbage_char(ch))
    return garbage / len(non_ws)


def _docx_has_images(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            for name in zf.namelist():
                if name.startswith("word/media/"):
                    ext = posixpath.splitext(name)[1].lower()
                    if ext in SUPPORTED_RASTER_EXTS:
                        return True
    except (zipfile.BadZipFile, OSError):
        return False
    return False


def _is_text_sufficient(
    text: str,
    *,
    is_pdf: bool = False,
    page_count: int = 0,
    has_docx_images: bool = False,
) -> bool:
    settings = get_settings()
    readable = _readable_char_count(text)
    if readable < settings.ocr_min_chars:
        return False
    if is_pdf and page_count > 0 and (readable / page_count) < 40:
        return False
    if _garbage_ratio(text) > 0.20:
        return False
    if has_docx_images and readable < settings.ocr_min_chars:
        return False
    return True


def _extract_pdf_sync(data: bytes) -> tuple[str, int]:
    """Extract text page-by-page from a PDF and enforce max page count."""
    settings = get_settings()
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            # Try empty password (some PDFs are owner-locked only).
            try:
                reader.decrypt("")
            except Exception:
                raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)
        page_count = len(reader.pages)
    except AppError:
        raise
    except Exception:
        return "", 0

    if page_count > settings.max_pdf_pages:
        raise AppError(
            "PAGE_LIMIT_EXCEEDED",
            f"This PDF has more than {settings.max_pdf_pages} pages. Please upload a shorter file.",
            status_code=422,
        )

    parts: list[str] = []
    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
            if page_text.strip():
                parts.append(page_text)
        except Exception:
            continue

    return normalize_text("\n\n".join(parts)), page_count


def _extract_docx_table_lines(table) -> list[str]:
    lines: list[str] = []
    for row in table.rows:
        cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
        if cells:
            # Deduplicate adjacent identical merged cells while preserving order.
            deduped: list[str] = []
            for c in cells:
                if not deduped or deduped[-1] != c:
                    deduped.append(c)
            lines.append(" | ".join(deduped))
    return lines


def _extract_docx_sync(data: bytes) -> tuple[str, bool]:
    """Extract text from DOCX paragraphs, tables, headers, and footers."""
    has_images = _docx_has_images(data)
    parts: list[str] = []
    try:
        doc = Document(io.BytesIO(data))
        for section in doc.sections:
            for header_footer in (section.header, section.footer):
                if header_footer is None:
                    continue
                for p in header_footer.paragraphs:
                    if p.text.strip():
                        parts.append(p.text.strip())
                for tbl in header_footer.tables:
                    parts.extend(_extract_docx_table_lines(tbl))

        for p in doc.paragraphs:
            if p.text.strip():
                parts.append(p.text.strip())

        for tbl in doc.tables:
            parts.extend(_extract_docx_table_lines(tbl))
    except Exception:
        return "", has_images

    return normalize_text("\n".join(parts)), has_images


def truncate_text(text: str) -> str:
    settings = get_settings()
    if len(text) <= settings.max_text_chars:
        return text
    return text[: settings.max_text_chars]


async def extract_document_text(validated: ValidatedFile) -> ExtractedDocument:
    """Extract normalized text from a validated file, invoking Gemini OCR only if needed."""
    settings = get_settings()

    if validated.format == "txt":
        raw = decode_txt_bytes(validated.data, "jd")
        text = truncate_text(normalize_text(raw))
        if not text.strip():
            raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)
        return ExtractedDocument(text=text, ocr_used=False)

    if validated.format == "pdf":
        direct_text, page_count = await run_in_threadpool(_extract_pdf_sync, validated.data)
        if _is_text_sufficient(direct_text, is_pdf=True, page_count=page_count):
            return ExtractedDocument(text=truncate_text(direct_text), ocr_used=False)

        if not settings.ocr_enabled:
            raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)

        logger.info("Running OCR fallback for PDF pages=%d", page_count)
        ocr_text = normalize_text(await ocr_pdf(validated.data))
        best_text = (
            ocr_text
            if _readable_char_count(ocr_text) >= _readable_char_count(direct_text)
            else direct_text
        )
        ocr_used = bool(ocr_text) and best_text == ocr_text

        if not _is_text_sufficient(best_text, is_pdf=True, page_count=page_count):
            raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)

        return ExtractedDocument(text=truncate_text(best_text), ocr_used=ocr_used)

    # DOCX
    direct_text, has_images = await run_in_threadpool(_extract_docx_sync, validated.data)
    if _is_text_sufficient(direct_text, has_docx_images=has_images):
        return ExtractedDocument(text=truncate_text(direct_text), ocr_used=False)

    if not settings.ocr_enabled:
        raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)

    logger.info("Running OCR fallback for DOCX has_images=%s", has_images)
    ocr_text = normalize_text(await ocr_docx(validated.data))
    best_text = (
        ocr_text
        if _readable_char_count(ocr_text) >= _readable_char_count(direct_text)
        else direct_text
    )
    ocr_used = bool(ocr_text) and best_text == ocr_text

    if not _is_text_sufficient(best_text, has_docx_images=has_images):
        raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)

    return ExtractedDocument(text=truncate_text(best_text), ocr_used=ocr_used)
