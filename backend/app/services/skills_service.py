from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Dict, List, Tuple

from app.schemas.market_brief import SkillInsight, SkillsAnalysis
from app.services.confidence_service import score_skills_confidence
from app.utils.normalization import COMPILED_SKILL_PATTERNS

REQUIRED_CUE_PATTERN = re.compile(
    r"(required|must[\s-]have|essential|mandatory|minimum\s+qualifications|requirements)",
    re.IGNORECASE,
)
PREFERRED_CUE_PATTERN = re.compile(
    r"(preferred|nice[\s-]to[\s-]have|bonus|plus|good\s+to\s+have|desired|optional)",
    re.IGNORECASE,
)


def _split_requirement_sections(description: str) -> Tuple[str, str, str]:
    """
    Heuristically split description into (required_text, preferred_text, general_text)
    so skills can be classified as Required vs Preferred when postings distinguish them.
    """
    if not description:
        return "", "", ""

    lines = re.split(r"[\n.;]+", description)
    req_chunks: List[str] = []
    pref_chunks: List[str] = []
    gen_chunks: List[str] = []
    mode = "general"

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if PREFERRED_CUE_PATTERN.search(stripped):
            mode = "preferred"
            pref_chunks.append(stripped)
        elif REQUIRED_CUE_PATTERN.search(stripped):
            mode = "required"
            req_chunks.append(stripped)
        elif mode == "preferred":
            pref_chunks.append(stripped)
        elif mode == "required":
            req_chunks.append(stripped)
        else:
            gen_chunks.append(stripped)

    return " ".join(req_chunks), " ".join(pref_chunks), " ".join(gen_chunks)


def extract_skills_from_posting(posting: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Extract canonical normalized skills from a single posting.
    Each skill is counted at most once per posting.
    """
    title = str(posting.get("title") or "")
    description = str(posting.get("description") or "")
    req_text, pref_text, gen_text = _split_requirement_sections(description)
    full_text = f"{title} {description}"

    extracted: set[str] = set()
    required_set: set[str] = set()
    preferred_set: set[str] = set()

    for canonical, patterns in COMPILED_SKILL_PATTERNS.items():
        matched_full = any(p.search(full_text) for p in patterns)
        if not matched_full:
            continue
        extracted.add(canonical)
        # Title skills or required-section skills count as required
        if any(p.search(f"{title} {req_text}") for p in patterns):
            required_set.add(canonical)
        elif any(p.search(pref_text) for p in patterns) and not any(p.search(gen_text) for p in patterns):
            preferred_set.add(canonical)

    return {
        "extracted_skills": sorted(extracted),
        "required_skills": sorted(required_set),
        "preferred_skills": sorted(preferred_set - required_set),
    }


def analyze_skills(
    postings: List[Dict[str, Any]],
    top_n: int = 15,
) -> Tuple[SkillsAnalysis, List[Dict[str, Any]]]:
    """
    Aggregate unique-posting skill frequencies across all unique postings.
    Guarantees each skill is counted once per unique posting.
    """
    total = len(postings)
    skill_posting_counts: Dict[str, int] = defaultdict(int)
    skill_req_counts: Dict[str, int] = defaultdict(int)
    skill_pref_counts: Dict[str, int] = defaultdict(int)
    postings_with_skills = 0
    enriched_postings: List[Dict[str, Any]] = []

    for posting in postings:
        p = dict(posting)
        skill_info = extract_skills_from_posting(p)
        p["extracted_skills"] = skill_info["extracted_skills"]
        p["required_skills"] = skill_info["required_skills"]
        p["preferred_skills"] = skill_info["preferred_skills"]
        enriched_postings.append(p)

        if skill_info["extracted_skills"]:
            postings_with_skills += 1

        req_set = set(skill_info["required_skills"])
        pref_set = set(skill_info["preferred_skills"])
        for sk in skill_info["extracted_skills"]:
            skill_posting_counts[sk] += 1
            if sk in req_set:
                skill_req_counts[sk] += 1
            elif sk in pref_set:
                skill_pref_counts[sk] += 1

    ranked = sorted(
        skill_posting_counts.items(),
        key=lambda item: (-item[1], item[0].lower()),
    )

    top_skills: List[SkillInsight] = []
    for skill, count in ranked[:top_n]:
        pct = round((count / total) * 100.0, 1) if total > 0 else 0.0
        req_c = skill_req_counts[skill]
        pref_c = skill_pref_counts[skill]
        if req_c > pref_c and req_c > 0:
            classification = "Required"
        elif pref_c > req_c and pref_c > 0:
            classification = "Preferred"
        else:
            classification = "General"
        top_skills.append(
            SkillInsight(
                skill=skill,
                posting_count=count,
                percentage=pct,
                classification=classification,
                required_count=req_c,
                preferred_count=pref_c,
            )
        )

    confidence = score_skills_confidence(
        total_postings=total,
        postings_with_skills=postings_with_skills,
    )

    return (
        SkillsAnalysis(
            top_skills=top_skills,
            total_postings_with_skills=postings_with_skills,
            unique_skills_detected=len(skill_posting_counts),
            confidence=confidence,
        ),
        enriched_postings,
    )
