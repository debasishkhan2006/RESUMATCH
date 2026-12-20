"""Pydantic schemas for Gemini structured output and API responses."""

from typing import Literal

from pydantic import BaseModel, Field


class SubScores(BaseModel):
    skills_match: int = Field(default=0, description="0 to 100")
    experience_relevance: int = Field(default=0, description="0 to 100")
    education_certifications: int = Field(default=0, description="0 to 100")
    projects_achievements: int = Field(default=0, description="0 to 100")


class MatchedSkill(BaseModel):
    skill: str
    evidence: str


class MissingSkill(BaseModel):
    skill: str
    importance: Literal["required", "preferred"]


class Verdict(BaseModel):
    summary: str = ""
    recommendation: str = ""


class LLMReport(BaseModel):
    is_off_topic: bool = False
    refusal_message: str | None = None
    is_valid_resume: bool = True
    is_valid_jd: bool = True
    invalid_reason: str | None = None
    candidate_name: str | None = None
    job_title: str | None = None
    company: str | None = None
    sub_scores: SubScores = Field(default_factory=SubScores)
    matched_skills: list[MatchedSkill] = Field(default_factory=list)
    missing_skills: list[MissingSkill] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    verdict: Verdict = Field(default_factory=Verdict)


class OcrUsed(BaseModel):
    resume: bool = False
    jd: bool = False


class AnalysisReport(BaseModel):
    candidate_name: str | None = None
    job_title: str | None = None
    company: str | None = None
    score: int
    verdict_label: Literal["Strong Fit", "Good Fit", "Partial Fit", "Not a Fit"]
    sub_scores: SubScores
    matched_skills: list[MatchedSkill]
    missing_skills: list[MissingSkill]
    weaknesses: list[str]
    verdict: Verdict
    ocr_used: OcrUsed


class AnalysisResponse(BaseModel):
    report: AnalysisReport


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
