from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from app.utils.normalization import (
    canonicalize_url,
    jaccard_similarity,
    normalize_company,
    normalize_location,
    normalize_title,
)


STOP_ROLE_WORDS = {
    "developer", "engineer", "specialist", "lead", "senior", "junior",
    "associate", "staff", "principal", "manager", "architect", "consultant",
    "remote", "hybrid", "onsite", "on-site", "india", "usa", "uk", "the", "and",
    "with", "for", "years", "experience",
}


def compute_relevance_score(
    posting: Dict[str, Any],
    target_role: str,
    target_skills: List[str],
) -> float:
    """
    Score posting relevance (0.0 - 1.0) against requested role keywords and skills.
    Preserves reasonable breadth while catching clearly off-topic results.
    """
    title = (posting.get("normalized_title") or posting.get("title") or "").lower()
    desc = (posting.get("description") or "").lower()
    combined = f"{title} {desc}"

    role_tokens = [
        tok
        for tok in re.split(r"[\s,/()-]+", (target_role or "").lower())
        if len(tok) > 1 and tok not in STOP_ROLE_WORDS
    ]
    skill_tokens = [s.lower() for s in target_skills if s]

    if not role_tokens and not skill_tokens:
        return 1.0

    title_hits = sum(1 for tok in role_tokens if tok in title)
    combined_hits = sum(1 for tok in role_tokens if tok in combined)
    skill_hits = sum(1 for sk in skill_tokens if sk in combined)

    role_score = (combined_hits / len(role_tokens)) if role_tokens else 0.5
    title_bonus = 0.25 if title_hits > 0 else 0.0
    skill_bonus = min(0.35, 0.15 * skill_hits) if skill_tokens else 0.15

    # Prevent completely unrelated titles (e.g. 'Manager, AI Ops' for 'Data Analyst')
    # from passing solely because a generic word or skill appeared once in the description.
    if role_tokens and title_hits == 0 and combined_hits < len(role_tokens):
        return 0.15

    return round(min(1.0, (role_score * 0.65) + title_bonus + skill_bonus), 3)


def deduplicate_and_filter_postings(
    postings: List[Dict[str, Any]],
    target_role: str,
    target_skills: List[str] | None = None,
    min_relevance: float = 0.2,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Deduplicate postings across IDs, canonical URLs, (company, title, location),
    and high-similarity descriptions at the same employer.
    Also filters clearly irrelevant postings while tracking all counts.
    """
    target_skills = target_skills or []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_composite: set[tuple[str, str, str]] = set()
    by_company: Dict[str, List[Dict[str, Any]]] = {}

    unique_postings: List[Dict[str, Any]] = []
    duplicate_reasons: Dict[str, int] = {
        "external_id": 0,
        "canonical_url": 0,
        "company_title_location": 0,
        "description_similarity": 0,
    }
    duplicates_removed = 0
    irrelevant_filtered = 0

    for raw in postings:
        if not isinstance(raw, dict):
            continue

        ext_id = str(raw.get("external_id") or "").strip()
        url = canonicalize_url(str(raw.get("canonical_url") or raw.get("url") or ""))
        norm_company = normalize_company(str(raw.get("company") or ""))
        norm_title = normalize_title(str(raw.get("title") or ""))
        norm_location = normalize_location(str(raw.get("location") or ""))
        desc = str(raw.get("description") or "")

        # 1. External ID dedup
        if ext_id and ext_id in seen_ids:
            duplicates_removed += 1
            duplicate_reasons["external_id"] += 1
            continue

        # 2. Canonical URL dedup
        if url and url in seen_urls:
            duplicates_removed += 1
            duplicate_reasons["canonical_url"] += 1
            continue

        # 3. Composite (company, title, location) dedup
        composite_key = (norm_company, norm_title, norm_location)
        if norm_company and norm_title and composite_key in seen_composite:
            duplicates_removed += 1
            duplicate_reasons["company_title_location"] += 1
            continue

        # 4. Same company + near-identical title & description similarity (>= 0.80)
        # Avoids removing genuinely different jobs from the same employer.
        is_near_dup = False
        if norm_company and norm_company in by_company:
            for existing in by_company[norm_company]:
                existing_title = existing.get("normalized_title", "")
                title_sim = jaccard_similarity(norm_title, existing_title)
                if title_sim >= 0.75:
                    desc_sim = jaccard_similarity(desc, existing.get("description", ""))
                    if desc_sim >= 0.80:
                        is_near_dup = True
                        break
        if is_near_dup:
            duplicates_removed += 1
            duplicate_reasons["description_similarity"] += 1
            continue

        # Relevance check
        rel_score = compute_relevance_score(raw, target_role=target_role, target_skills=target_skills)
        if rel_score < min_relevance:
            irrelevant_filtered += 1
            continue

        enriched = dict(raw)
        enriched["canonical_url"] = url
        enriched["normalized_company"] = norm_company
        enriched["normalized_title"] = norm_title
        enriched["normalized_location"] = norm_location
        enriched["relevance_score"] = rel_score

        if ext_id:
            seen_ids.add(ext_id)
        if url:
            seen_urls.add(url)
        if norm_company and norm_title:
            seen_composite.add(composite_key)
        by_company.setdefault(norm_company, []).append(enriched)
        unique_postings.append(enriched)

    stats = {
        "total_fetched": len(postings),
        "unique_postings": len(unique_postings),
        "duplicates_removed": duplicates_removed,
        "irrelevant_filtered": irrelevant_filtered,
        "duplicate_reasons": duplicate_reasons,
    }
    return unique_postings, stats
