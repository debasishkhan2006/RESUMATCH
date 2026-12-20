"""Deterministic score computation and verdict band mapping."""

from typing import Literal

from app.schemas import MatchedSkill, MissingSkill, SubScores

VerdictLabel = Literal["Strong Fit", "Good Fit", "Partial Fit", "Not a Fit"]


def _clamp(value: int) -> int:
    return max(0, min(100, int(value)))


def canonicalize_matched_skills(skills: list[MatchedSkill], limit: int = 12) -> list[MatchedSkill]:
    """Deduplicate case-insensitively and sort alphabetically for stable output order."""
    deduped: dict[str, MatchedSkill] = {}
    for item in skills:
        skill = item.skill.strip()
        if not skill:
            continue
        key = skill.lower()
        if key not in deduped:
            deduped[key] = MatchedSkill(skill=skill, evidence=item.evidence.strip())
    return sorted(deduped.values(), key=lambda s: s.skill.lower())[:limit]


def canonicalize_missing_skills(skills: list[MissingSkill], limit: int = 12) -> list[MissingSkill]:
    """Deduplicate case-insensitively; place required before preferred, then alphabetical."""
    deduped: dict[str, MissingSkill] = {}
    for item in skills:
        skill = item.skill.strip()
        if not skill:
            continue
        key = skill.lower()
        existing = deduped.get(key)
        if existing is None:
            deduped[key] = MissingSkill(skill=skill, importance=item.importance)
        elif existing.importance == "preferred" and item.importance == "required":
            deduped[key] = MissingSkill(skill=existing.skill, importance="required")
    return sorted(
        deduped.values(),
        key=lambda s: (0 if s.importance == "required" else 1, s.skill.lower()),
    )[:limit]


def canonicalize_weaknesses(weaknesses: list[str], limit: int = 6) -> list[str]:
    """Trim whitespace and remove exact case-insensitive duplicates while preserving order."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in weaknesses:
        text = (item or "").strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
        if len(cleaned) >= limit:
            break
    return cleaned


def compute_score_and_label(sub_scores: SubScores) -> tuple[SubScores, int, VerdictLabel]:
    """Clamp sub-scores, calculate weighted overall score, and derive verdict label."""
    clamped = SubScores(
        skills_match=_clamp(sub_scores.skills_match),
        experience_relevance=_clamp(sub_scores.experience_relevance),
        education_certifications=_clamp(sub_scores.education_certifications),
        projects_achievements=_clamp(sub_scores.projects_achievements),
    )

    weighted = (
        0.50 * clamped.skills_match
        + 0.25 * clamped.experience_relevance
        + 0.10 * clamped.education_certifications
        + 0.15 * clamped.projects_achievements
    )
    score = _clamp(round(weighted))

    if score >= 80:
        label: VerdictLabel = "Strong Fit"
    elif score >= 60:
        label = "Good Fit"
    elif score >= 40:
        label = "Partial Fit"
    else:
        label = "Not a Fit"

    return clamped, score, label
