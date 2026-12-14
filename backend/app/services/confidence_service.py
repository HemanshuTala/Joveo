from __future__ import annotations

from typing import Any, Dict, Tuple

from app.schemas.market_brief import ConfidenceLevel


def score_demand_confidence(
    total_postings: int,
    unique_employers: int,
    dated_postings: int,
) -> ConfidenceLevel:
    if total_postings >= 20 and unique_employers >= 5:
        return "HIGH"
    if total_postings >= 8 and unique_employers >= 2 and dated_postings >= 3:
        return "MEDIUM"
    if total_postings >= 10:
        return "MEDIUM"
    return "LOW"


def score_compensation_confidence(
    total_postings: int,
    salary_sample_size: int,
    disclosure_pct: float,
) -> ConfidenceLevel:
    if salary_sample_size >= 15 and disclosure_pct >= 35.0:
        return "HIGH"
    if salary_sample_size >= 5 and disclosure_pct >= 15.0:
        return "MEDIUM"
    if total_postings >= 10 and salary_sample_size >= 4:
        return "MEDIUM"
    return "LOW"


def score_skills_confidence(
    total_postings: int,
    postings_with_skills: int,
) -> ConfidenceLevel:
    if total_postings == 0:
        return "LOW"
    coverage = (postings_with_skills / total_postings) * 100.0
    if total_postings >= 20 and coverage >= 60.0:
        return "HIGH"
    if total_postings >= 8 and coverage >= 40.0:
        return "MEDIUM"
    return "LOW"


def compute_overall_confidence(
    total_postings: int,
    unique_employers: int,
    salary_sample_size: int,
    disclosure_pct: float,
    dated_postings: int,
    postings_with_skills: int,
    search_retries_used: int = 0,
) -> Tuple[ConfidenceLevel, Dict[str, Any]]:
    """
    Deterministic, transparent confidence scoring engine.
    Scoring rubric (max 10 points):
      - Sample size: >=25 (3 pts), >=12 (2 pts), >=5 (1 pt), <5 (0 pts)
      - Employer diversity: >=8 (2 pts), >=3 (1 pt)
      - Salary completeness: >=10 salaries & >=30% disclosure (2 pts), >=4 salaries (1 pt)
      - Skills/description coverage: >=60% postings with skills (2 pts), >=30% (1 pt)
      - Date metadata completeness: >=50% dated postings (1 pt)
    Thresholds:
      - HIGH: >= 7 points AND total_postings >= 15
      - MEDIUM: 4..6 points OR (total_postings >= 8)
      - LOW: <= 3 points OR total_postings < 5
    """
    score = 0
    factors: Dict[str, Any] = {}

    if total_postings >= 25:
        s_pts = 3
    elif total_postings >= 12:
        s_pts = 2
    elif total_postings >= 5:
        s_pts = 1
    else:
        s_pts = 0
    score += s_pts
    factors["sample_size_points"] = f"{s_pts}/3 ({total_postings} unique postings)"

    if unique_employers >= 8:
        e_pts = 2
    elif unique_employers >= 3:
        e_pts = 1
    else:
        e_pts = 0
    score += e_pts
    factors["employer_diversity_points"] = f"{e_pts}/2 ({unique_employers} unique employers)"

    if salary_sample_size >= 10 and disclosure_pct >= 30.0:
        c_pts = 2
    elif salary_sample_size >= 4:
        c_pts = 1
    else:
        c_pts = 0
    score += c_pts
    factors["salary_completeness_points"] = (
        f"{c_pts}/2 ({salary_sample_size} disclosed, {disclosure_pct}%)"
    )

    skill_cov = (postings_with_skills / total_postings * 100.0) if total_postings else 0.0
    if skill_cov >= 60.0 and total_postings >= 5:
        sk_pts = 2
    elif skill_cov >= 30.0 and total_postings >= 3:
        sk_pts = 1
    else:
        sk_pts = 0
    score += sk_pts
    factors["skill_coverage_points"] = f"{sk_pts}/2 ({round(skill_cov, 1)}% postings)"

    date_cov = (dated_postings / total_postings * 100.0) if total_postings else 0.0
    d_pts = 1 if (date_cov >= 50.0 and total_postings >= 3) else 0
    score += d_pts
    factors["recency_metadata_points"] = f"{d_pts}/1 ({round(date_cov, 1)}% dated)"

    if total_postings < 5:
        level: ConfidenceLevel = "LOW"
    elif score >= 7 and total_postings >= 15:
        level = "HIGH"
    elif score >= 4 or total_postings >= 8:
        level = "MEDIUM"
    else:
        level = "LOW"

    breakdown = {
        "overall": level,
        "numeric_score": score,
        "max_score": 10,
        "thresholds": {
            "HIGH": "Score >= 7/10 and >= 15 unique postings",
            "MEDIUM": "Score 4-6/10 or >= 8 unique postings",
            "LOW": "Score <= 3/10 or < 5 unique postings",
        },
        "factors": factors,
        "search_retries_used": search_retries_used,
    }
    return level, breakdown
