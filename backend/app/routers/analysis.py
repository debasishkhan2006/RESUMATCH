"""Analysis API router: POST /api/analysis."""

import asyncio
import logging

from fastapi import APIRouter, File, Form, Request, UploadFile

from app.config import get_settings
from app.errors import (
    AppError,
    MSG_JD_MISSING,
    MSG_NOT_A_JD,
    MSG_NOT_A_RESUME,
    MSG_OFF_TOPIC,
    MSG_RESUME_MISSING,
)
from app.limits import daily_quota, get_client_ip, limiter
from app.schemas import AnalysisReport, AnalysisResponse, OcrUsed
from app.services.file_validation import validate_upload
from app.services.llm import Audience, analyze_resume_vs_jd
from app.services.scoring import (
    canonicalize_matched_skills,
    canonicalize_missing_skills,
    canonicalize_weaknesses,
    compute_score_and_label,
)
from app.services.text_extraction import ExtractedDocument, extract_document_text, normalize_text, truncate_text

logger = logging.getLogger("resumefit.router")

router = APIRouter(prefix="/api", tags=["analysis"])

_analysis_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _analysis_semaphore
    if _analysis_semaphore is None:
        _analysis_semaphore = asyncio.Semaphore(get_settings().max_concurrent_analyses)
    return _analysis_semaphore


def _rate_limit_rule() -> str:
    return f"{get_settings().rate_limit_per_minute}/minute"


@router.post("/analysis", response_model=AnalysisResponse)
@limiter.limit(_rate_limit_rule)
async def run_analysis(
    request: Request,
    audience: str = Form("candidate"),
    resume_file: UploadFile | None = File(None),
    jd_text: str | None = Form(None),
    jd_file: UploadFile | None = File(None),
) -> AnalysisResponse:
    """Validate uploaded files, extract text (with OCR fallback), run Gemini, and score."""
    client_ip = get_client_ip(request)
    normalized_audience: Audience = "recruiter" if audience.strip().lower() == "recruiter" else "candidate"

    if resume_file is None or not (resume_file.filename or "").strip():
        raise AppError("RESUME_MISSING", MSG_RESUME_MISSING, status_code=400)

    has_jd_file = jd_file is not None and bool((jd_file.filename or "").strip())
    raw_jd_text = (jd_text or "").strip()

    if not has_jd_file and not raw_jd_text:
        raise AppError("JD_MISSING", MSG_JD_MISSING, status_code=400)

    # Validate files purely in memory before acquiring the concurrency slot or daily quota.
    validated_resume = await validate_upload(resume_file, "resume")
    validated_jd = await validate_upload(jd_file, "jd") if has_jd_file and jd_file is not None else None

    # Enforce daily per-IP and global quotas before calling OCR/LLM.
    daily_quota.check_and_increment(client_ip)

    async with _get_semaphore():
        resume_doc = await extract_document_text(validated_resume)

        if validated_jd is not None:
            jd_doc = await extract_document_text(validated_jd)
        else:
            cleaned_jd = truncate_text(normalize_text(raw_jd_text))
            if not cleaned_jd:
                raise AppError("JD_MISSING", MSG_JD_MISSING, status_code=400)
            jd_doc = ExtractedDocument(text=cleaned_jd, ocr_used=False)

        llm_result = await analyze_resume_vs_jd(
            audience=normalized_audience,
            jd_text=jd_doc.text,
            resume_text=resume_doc.text,
            ocr_resume=resume_doc.ocr_used,
            ocr_jd=jd_doc.ocr_used,
        )

    # Check special responses in the required order from 05-llm-prompt.md Part D.
    if llm_result.is_off_topic:
        raise AppError("OFF_TOPIC", MSG_OFF_TOPIC, status_code=422)
    if not llm_result.is_valid_resume:
        raise AppError("NOT_A_RESUME", MSG_NOT_A_RESUME, status_code=422)
    if not llm_result.is_valid_jd:
        raise AppError("NOT_A_JD", MSG_NOT_A_JD, status_code=422)

    sub_scores, score, verdict_label = compute_score_and_label(llm_result.sub_scores)

    report = AnalysisReport(
        candidate_name=(llm_result.candidate_name or "").strip() or None,
        job_title=(llm_result.job_title or "").strip() or None,
        company=(llm_result.company or "").strip() or None,
        score=score,
        verdict_label=verdict_label,
        sub_scores=sub_scores,
        matched_skills=canonicalize_matched_skills(llm_result.matched_skills, limit=12),
        missing_skills=canonicalize_missing_skills(llm_result.missing_skills, limit=12),
        weaknesses=canonicalize_weaknesses(llm_result.weaknesses, limit=6),
        verdict=llm_result.verdict,
        ocr_used=OcrUsed(resume=resume_doc.ocr_used, jd=jd_doc.ocr_used),
    )

    return AnalysisResponse(report=report)
