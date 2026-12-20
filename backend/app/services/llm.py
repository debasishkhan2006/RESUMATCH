"""Gemini structured analysis service with retries, safety checks, and exception shielding."""

import asyncio
import logging
import time
from functools import lru_cache
from typing import Literal

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import PROMPTS_DIR, get_settings
from app.errors import AppError, MSG_LLM_BUSY
from app.schemas import LLMReport

logger = logging.getLogger("resumefit.llm")

Audience = Literal["candidate", "recruiter"]

FORBIDDEN_PHRASES = (
    "can learn",
    "could learn",
    "will learn",
    "quick learner",
    "learn on the job",
    "learn after joining",
    "pick up",
    "with training",
    "has potential",
    "grow into",
)

FORBIDDEN_RETRY_NOTE = (
    'Your previous answer used forbidden "can learn / potential" wording. '
    "Rewrite the verdict following constraint 3."
)


@lru_cache
def load_analysis_system_prompt() -> str:
    return (PROMPTS_DIR / "analysis_system_prompt.md").read_text(encoding="utf-8").strip()


def build_user_message(
    *,
    audience: Audience,
    jd_text: str,
    resume_text: str,
    ocr_resume: bool,
    ocr_jd: bool,
    extra_note: str | None = None,
) -> str:
    """Build the tagged user message defined in 05-llm-prompt.md Part B."""
    lines = [f"<audience>{audience}</audience>"]
    if ocr_resume:
        lines.append("<notes>The resume text was extracted with OCR.</notes>")
    if ocr_jd:
        lines.append("<notes>The job description text was extracted with OCR.</notes>")
    if extra_note:
        lines.append(extra_note)
    lines.append("<job_description>")
    lines.append(jd_text)
    lines.append("</job_description>")
    lines.append("<resume>")
    lines.append(resume_text)
    lines.append("</resume>")
    return "\n".join(lines)


def _find_forbidden_phrase(report: LLMReport) -> str | None:
    parts = [report.verdict.summary, report.verdict.recommendation, *report.weaknesses]
    combined = " ".join(parts).lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in combined:
            return phrase
    return None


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


async def _call_gemini_structured(user_message: str) -> LLMReport:
    """Call Gemini with structured JSON output, transient retries, and Pydantic validation."""
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        logger.error("Analysis failed: GEMINI_API_KEY is not configured")
        raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)

    system_instruction = load_analysis_system_prompt()
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=settings.llm_timeout_seconds * 1000),
    )
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=settings.llm_temperature,
        top_k=settings.llm_top_k,
        top_p=1.0,
        seed=settings.llm_seed,
        response_mime_type="application/json",
        response_schema=LLMReport,
    )

    max_transient_attempts = 3  # initial call + up to 2 retries on transient errors
    validation_retried = False
    attempt = 0
    started = time.monotonic()

    while attempt < max_transient_attempts:
        attempt += 1
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=settings.gemini_model,
                    contents=user_message,
                    config=config,
                ),
                timeout=settings.llm_timeout_seconds,
            )

            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                # Treat empty/blocked LLM output cleanly as busy/unavailable.
                logger.warning("Gemini returned empty text attempt=%d", attempt)
                if attempt < max_transient_attempts:
                    await asyncio.sleep(1.0 * attempt)
                    continue
                raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)

            parsed = LLMReport.model_validate_json(raw_text)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            logger.info("Gemini analysis succeeded duration_ms=%d attempt=%d", elapsed_ms, attempt)
            return parsed

        except AppError:
            raise
        except ValidationError:
            logger.warning("Gemini output failed schema validation attempt=%d", attempt)
            if not validation_retried:
                validation_retried = True
                await asyncio.sleep(0.5)
                continue
            raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "Gemini call error duration_ms=%d attempt=%d error_type=%s",
                elapsed_ms,
                attempt,
                type(exc).__name__,
            )
            if attempt < max_transient_attempts and _is_transient_error(exc):
                await asyncio.sleep(1.2 * attempt)
                continue
            raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)

    raise AppError("LLM_FAILED", MSG_LLM_BUSY, status_code=503)


async def analyze_resume_vs_jd(
    *,
    audience: Audience,
    jd_text: str,
    resume_text: str,
    ocr_resume: bool,
    ocr_jd: bool,
) -> LLMReport:
    """Run Gemini analysis and apply the forbidden-phrase safety retry once if needed."""
    user_message = build_user_message(
        audience=audience,
        jd_text=jd_text,
        resume_text=resume_text,
        ocr_resume=ocr_resume,
        ocr_jd=ocr_jd,
    )
    report = await _call_gemini_structured(user_message)

    # Skip wording check for invalid / off-topic responses.
    if report.is_off_topic or not report.is_valid_resume or not report.is_valid_jd:
        return report

    flagged = _find_forbidden_phrase(report)
    if not flagged:
        return report

    logger.info("Forbidden phrase detected; retrying once phrase=%s", flagged)
    retry_message = build_user_message(
        audience=audience,
        jd_text=jd_text,
        resume_text=resume_text,
        ocr_resume=ocr_resume,
        ocr_jd=ocr_jd,
        extra_note=FORBIDDEN_RETRY_NOTE,
    )
    try:
        retried_report = await _call_gemini_structured(retry_message)
    except AppError:
        # Never fail an otherwise valid report just because the wording retry hit an error.
        logger.warning("Forbidden-phrase retry failed; returning initial report phrase=%s", flagged)
        return report

    still_flagged = _find_forbidden_phrase(retried_report)
    if still_flagged:
        logger.warning("Forbidden phrase remained after retry phrase=%s", still_flagged)
    return retried_report
