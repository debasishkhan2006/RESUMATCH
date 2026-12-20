"""Gemini-based OCR fallback for scanned PDFs and image-based DOCX files."""

import asyncio
import io
import logging
import posixpath
import xml.etree.ElementTree as ET
import zipfile
from functools import lru_cache

from google import genai
from google.genai import types
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from starlette.concurrency import run_in_threadpool

from app.config import PROMPTS_DIR, get_settings
from app.errors import AppError, MSG_LLM_BUSY, MSG_UNREADABLE_FILE

logger = logging.getLogger("resumefit.ocr")

# Guard against image decompression bombs.
Image.MAX_IMAGE_PIXELS = 50_000_000

SUPPORTED_RASTER_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
SKIPPED_IMAGE_EXTS = {".emf", ".wmf"}
MIN_IMAGE_DIMENSION = 150
MAX_IMAGE_SIDE = 2000


@lru_cache
def _load_ocr_prompt() -> str:
    return (PROMPTS_DIR / "ocr_prompt.md").read_text(encoding="utf-8").strip()


def _is_transient_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    transient_markers = (
        "timeout",
        "deadline",
        "unavailable",
        "resourceexhausted",
        "rate limit",
        "429",
        "500",
        "502",
        "503",
        "504",
        "connection",
        "reset",
    )
    return any(m in name or m in msg for m in transient_markers)


def _slice_pdf_pages(pdf_bytes: bytes, max_pages: int) -> bytes:
    """Return in-memory PDF bytes trimmed to the first max_pages pages."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    if len(reader.pages) <= max_pages:
        return pdf_bytes
    writer = PdfWriter()
    for page in reader.pages[:max_pages]:
        writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _ordered_docx_media_paths(zf: zipfile.ZipFile) -> list[str]:
    """Return raster image member paths in document reading order."""
    all_names = set(zf.namelist())
    ordered: list[str] = []
    seen: set[str] = set()

    # Map relationship IDs from word/_rels/document.xml.rels to normalized zip paths.
    rels_map: dict[str, str] = {}
    if "word/_rels/document.xml.rels" in all_names:
        try:
            rels_xml = zf.read("word/_rels/document.xml.rels")
            rels_root = ET.fromstring(rels_xml)
            for rel in rels_root.iter():
                if not rel.tag.endswith("Relationship"):
                    continue
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "")
                if not rid or not target:
                    continue
                # Normalize relative target against "word/".
                if target.startswith("/"):
                    norm = target.lstrip("/")
                else:
                    norm = posixpath.normpath(posixpath.join("word", target))
                if norm.startswith("word/media/"):
                    rels_map[rid] = norm
        except (ET.ParseError, KeyError):
            rels_map = {}

    # Walk word/document.xml to preserve appearance order of embedded images.
    if "word/document.xml" in all_names and rels_map:
        try:
            doc_xml = zf.read("word/document.xml")
            doc_root = ET.fromstring(doc_xml)
            for elem in doc_root.iter():
                for attr_name, attr_val in elem.attrib.items():
                    if attr_name.endswith("}embed") or attr_name.endswith("}id") or attr_name == "r:id":
                        path = rels_map.get(attr_val)
                        if path and path in all_names and path not in seen:
                            ordered.append(path)
                            seen.add(path)
        except (ET.ParseError, KeyError):
            pass

    # Append any remaining media files (e.g., images in headers/footers) deterministically.
    for name in sorted(all_names):
        if name.startswith("word/media/") and name not in seen:
            ordered.append(name)
            seen.add(name)

    return ordered


def _prepare_docx_images(docx_bytes: bytes, max_images: int) -> list[tuple[bytes, str]]:
    """Extract, orient, filter, resize, and re-encode raster images from a DOCX in memory."""
    prepared: list[tuple[bytes, str]] = []
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zf:
            media_paths = _ordered_docx_media_paths(zf)
            for path in media_paths:
                if len(prepared) >= max_images:
                    break
                ext = posixpath.splitext(path)[1].lower()
                if ext in SKIPPED_IMAGE_EXTS or ext not in SUPPORTED_RASTER_EXTS:
                    continue
                raw = zf.read(path)
                try:
                    with Image.open(io.BytesIO(raw)) as img:
                        width, height = img.size
                        if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
                            continue
                        img = ImageOps.exif_transpose(img)
                        # Flatten alpha onto white so dark text stays legible.
                        if img.mode in ("RGBA", "LA") or (
                            img.mode == "P" and "transparency" in img.info
                        ):
                            rgba = img.convert("RGBA")
                            bg = Image.new("RGB", rgba.size, (255, 255, 255))
                            bg.paste(rgba, mask=rgba.split()[-1])
                            img = bg
                        elif img.mode != "RGB":
                            img = img.convert("RGB")

                        if max(img.size) > MAX_IMAGE_SIDE:
                            img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)

                        out = io.BytesIO()
                        img.save(out, format="JPEG", quality=85, optimize=True)
                        prepared.append((out.getvalue(), "image/jpeg"))
                except Image.DecompressionBombError:
                    raise AppError("UNREADABLE_FILE", MSG_UNREADABLE_FILE, status_code=422)
                except (UnidentifiedImageError, OSError, ValueError):
                    continue
    except AppError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError):
        return []
    return prepared


async def _run_gemini_ocr(parts: list[types.Part]) -> str:
    """Send document/image parts to Gemini and return plain transcribed text."""
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        logger.error("OCR skipped: GEMINI_API_KEY is not configured")
        raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)

    prompt = _load_ocr_prompt()
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=settings.ocr_timeout_seconds * 1000),
    )

    config = types.GenerateContentConfig(
        temperature=0.0,
        top_k=1,
        top_p=1.0,
        seed=settings.llm_seed,
    )

    contents: list[types.Part] = [types.Part.from_text(text=prompt), *parts]

    max_attempts = 2  # initial attempt + 1 retry on transient errors
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=settings.effective_ocr_model,
                    contents=contents,
                    config=config,
                ),
                timeout=settings.ocr_timeout_seconds,
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                logger.warning("OCR returned empty response on attempt=%d", attempt)
                last_error = ValueError("Empty OCR response")
                if attempt < max_attempts:
                    await asyncio.sleep(1.0)
                    continue
                raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)

            if text == "NO_TEXT":
                return ""
            return text
        except AppError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(
                "OCR Gemini call failed attempt=%d error_type=%s",
                attempt,
                type(exc).__name__,
            )
            if attempt < max_attempts and _is_transient_error(exc):
                await asyncio.sleep(1.5)
                continue
            raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)

    logger.error("OCR exhausted retries error_type=%s", type(last_error).__name__ if last_error else "unknown")
    raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)


async def ocr_pdf(pdf_bytes: bytes) -> str:
    settings = get_settings()
    sliced = await run_in_threadpool(_slice_pdf_pages, pdf_bytes, settings.ocr_max_pages)
    part = types.Part.from_bytes(data=sliced, mime_type="application/pdf")
    return await _run_gemini_ocr([part])


async def ocr_docx(docx_bytes: bytes) -> str:
    settings = get_settings()
    images = await run_in_threadpool(_prepare_docx_images, docx_bytes, settings.ocr_max_images)
    if not images:
        return ""
    parts = [types.Part.from_bytes(data=img_bytes, mime_type=mime) for img_bytes, mime in images]
    return await _run_gemini_ocr(parts)
