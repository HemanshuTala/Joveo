from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.market_brief import (
    Compensation,
    ConfidenceLevel,
    DemandAnalysis,
    HiringOutlookEnum,
    SkillInsight,
    SkillsAnalysis,
)
from app.services.compensation_service import analyze_compensation
from app.services.confidence_service import (
    score_compensation_confidence,
    score_demand_confidence,
    score_skills_confidence,
)
from app.services.skills_service import analyze_skills, extract_skills_from_posting
from app.utils.salary import convert_salary, summarize_salaries


def _parse_created_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def analyze_demand(postings: List[Dict[str, Any]]) -> DemandAnalysis:
    """Compute demand, recency, top employers, title and location distributions."""
    total = len(postings)
    now = datetime.now(timezone.utc)
    cutoff_7d = now - timedelta(days=7)
    cutoff_30d = now - timedelta(days=30)

    company_counts: Counter[str] = Counter()
    title_counts: Counter[str] = Counter()
    location_counts: Counter[str] = Counter()
    trend_counts: Counter[str] = Counter()

    recent_7d = 0
    recent_30d = 0
    dated_count = 0

    for p in postings:
        company = p.get("company") or "Undisclosed Employer"
        title = p.get("title") or "Untitled Role"
        location = p.get("location") or "Unspecified"
        company_counts[company] += 1
        title_counts[title] += 1
        location_counts[location] += 1

        dt = _parse_created_dt(p.get("created_at"))
        if dt is not None:
            dated_count += 1
            if dt >= cutoff_7d:
                recent_7d += 1
            if dt >= cutoff_30d:
                recent_30d += 1
            trend_counts[dt.strftime("%Y-%m-%d")] += 1

    unique_employers = len(
        {c for c in company_counts.keys() if c.lower() != "undisclosed employer"}
    )

    top_companies = [
        {
            "company": comp,
            "count": cnt,
            "share_pct": round((cnt / total) * 100.0, 1) if total else 0.0,
        }
        for comp, cnt in company_counts.most_common(10)
    ]
    title_dist = [
        {
            "title": t,
            "count": cnt,
            "share_pct": round((cnt / total) * 100.0, 1) if total else 0.0,
        }
        for t, cnt in title_counts.most_common(10)
    ]
    loc_dist = [
        {
            "location": loc,
            "count": cnt,
            "share_pct": round((cnt / total) * 100.0, 1) if total else 0.0,
        }
        for loc, cnt in location_counts.most_common(10)
    ]
    posting_trend = [
        {"date": d, "count": cnt}
        for d, cnt in sorted(trend_counts.items())
    ]

    confidence = score_demand_confidence(
        total_postings=total,
        unique_employers=unique_employers,
        dated_postings=dated_count,
    )

    return DemandAnalysis(
        total_postings=total,
        recent_7d_count=recent_7d,
        recent_30d_count=recent_30d,
        dated_postings_count=dated_count,
        unique_employers_count=unique_employers,
        top_companies=top_companies,
        title_distribution=title_dist,
        location_distribution=loc_dist,
        posting_trend=posting_trend,
        confidence=confidence,
    )


def analyze_posting_batch(
    batch_id: int,
    batch_postings: List[Dict[str, Any]],
    target_currency: str,
    target_period: str,
) -> Dict[str, Any]:
    """
    Analyze a single batch independently (used when >200 postings are collected
    via LangGraph Send API). Tracks posting_id per metric to guarantee zero double-counting.
    """
    enriched: List[Dict[str, Any]] = []
    for raw in batch_postings:
        p = dict(raw)
        # Skills per posting (once per posting)
        skill_info = extract_skills_from_posting(p)
        p["extracted_skills"] = skill_info["extracted_skills"]
        p["required_skills"] = skill_info["required_skills"]
        p["preferred_skills"] = skill_info["preferred_skills"]

        # Compensation normalization per posting
        s_min = p.get("salary_min")
        s_max = p.get("salary_max")
        src_cur = p.get("salary_currency") or target_currency
        src_period = p.get("salary_period") or "annual"

        norm_min = None
        norm_max = None
        assumptions: List[str] = []
        if s_min is not None:
            norm_min, notes = convert_salary(float(s_min), src_cur, src_period, target_currency, target_period)
            assumptions.extend(notes)
        if s_max is not None:
            norm_max, notes = convert_salary(float(s_max), src_cur, src_period, target_currency, target_period)
            assumptions.extend(notes)

        norm_mid = None
        if norm_min is not None and norm_max is not None:
            norm_mid = round((norm_min + norm_max) / 2.0, 2)
        elif norm_min is not None:
            norm_mid = norm_min
        elif norm_max is not None:
            norm_mid = norm_max

        p["normalized_salary_min"] = norm_min
        p["normalized_salary_max"] = norm_max
        p["normalized_salary_mid"] = norm_mid
        p["_batch_assumptions"] = assumptions
        enriched.append(p)

    return {
        "batch_id": batch_id,
        "count": len(enriched),
        "enriched_postings": enriched,
    }


def merge_batch_results(
    batch_outputs: List[Dict[str, Any]],
    target_currency: str,
    target_period: str,
) -> Tuple[DemandAnalysis, Compensation, SkillsAnalysis, List[Dict[str, Any]]]:
    """
    Merge parallel batch outputs cleanly, guaranteeing each posting_id is counted once.
    """
    seen_ids: set[str] = set()
    unique_enriched: List[Dict[str, Any]] = []
    assumptions: List[str] = []
    seen_assumptions: set[str] = set()

    for batch in sorted(batch_outputs, key=lambda b: b.get("batch_id", 0)):
        for p in batch.get("enriched_postings", []):
            pid = str(p.get("posting_id") or p.get("canonical_url") or id(p))
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            for note in p.pop("_batch_assumptions", []):
                if note not in seen_assumptions:
                    seen_assumptions.add(note)
                    assumptions.append(note)
            unique_enriched.append(p)

    # Now compute exact global stats on unique postings
    demand = analyze_demand(unique_enriched)
    comp, unique_enriched = analyze_compensation(
        unique_enriched,
        target_currency=target_currency,
        target_period=target_period,
    )
    for note in assumptions:
        if note not in comp.assumptions:
            comp.assumptions.append(note)

    # Re-aggregate skills without duplicating counts
    total = len(unique_enriched)
    skill_counts: Dict[str, int] = defaultdict(int)
    req_counts: Dict[str, int] = defaultdict(int)
    pref_counts: Dict[str, int] = defaultdict(int)
    postings_with_skills = 0

    for p in unique_enriched:
        skills_list = p.get("extracted_skills") or []
        if skills_list:
            postings_with_skills += 1
        req_set = set(p.get("required_skills") or [])
        pref_set = set(p.get("preferred_skills") or [])
        for sk in skills_list:
            skill_counts[sk] += 1
            if sk in req_set:
                req_counts[sk] += 1
            elif sk in pref_set:
                pref_counts[sk] += 1

    ranked = sorted(skill_counts.items(), key=lambda x: (-x[1], x[0].lower()))
    top_skills: List[SkillInsight] = []
    for sk, cnt in ranked[:15]:
        pct = round((cnt / total) * 100.0, 1) if total else 0.0
        rc = req_counts[sk]
        pc = pref_counts[sk]
        cls = "Required" if (rc > pc and rc > 0) else ("Preferred" if (pc > rc and pc > 0) else "General")
        top_skills.append(
            SkillInsight(
                skill=sk,
                posting_count=cnt,
                percentage=pct,
                classification=cls,
                required_count=rc,
                preferred_count=pc,
            )
        )

    skills = SkillsAnalysis(
        top_skills=top_skills,
        total_postings_with_skills=postings_with_skills,
        unique_skills_detected=len(skill_counts),
        confidence=score_skills_confidence(total, postings_with_skills),
    )
    return demand, comp, skills, unique_enriched


def run_standard_analysis(
    postings: List[Dict[str, Any]],
    target_currency: str,
    target_period: str,
) -> Tuple[DemandAnalysis, Compensation, SkillsAnalysis, List[Dict[str, Any]]]:
    """Run full single-pass market analysis for <=200 postings."""
    demand = analyze_demand(postings)
    comp, enriched = analyze_compensation(
        postings,
        target_currency=target_currency,
        target_period=target_period,
    )
    skills, enriched = analyze_skills(enriched)
    return demand, comp, skills, enriched


def determine_hiring_outlook(
    demand: DemandAnalysis,
    compensation: Compensation,
    skills: SkillsAnalysis,
    search_retries_used: int = 0,
) -> Tuple[HiringOutlookEnum, str, ConfidenceLevel]:
    """
    Deterministically evaluate market competitiveness and hiring outlook
    strictly from collected evidence.
    """
    total = demand.total_postings
    employers = demand.unique_employers_count
    recent_ratio = (demand.recent_7d_count / total) if total > 0 else 0.0
    skill_density = len(skills.top_skills)

    if total < 5:
        return (
            "Hard to fill",
            f"Only {total} relevant unique postings were found even after {search_retries_used} broadening attempts; market supply/activity appears thin or niche, so targeted sourcing is advised.",
            "LOW",
        )

    # High employer competition + active recent postings + specialized multi-skill stacks -> Competitive / Hard to fill
    if employers >= 15 and recent_ratio >= 0.35 and (compensation.salary_disclosure_percentage < 25.0 or skill_density >= 10):
        return (
            "Competitive",
            f"{employers} distinct employers are competing across {total} active postings ({demand.recent_7d_count} posted in the last 7 days), making pay transparency and differentiated JD positioning critical.",
            demand.confidence,
        )

    if total >= 35 and employers >= 18:
        return (
            "Competitive",
            f"High hiring velocity ({total} unique openings across {employers} employers) indicates active competition for qualified profiles.",
            demand.confidence,
        )

    if total <= 12 and search_retries_used >= 1:
        return (
            "Hard to fill",
            f"Limited posting volume ({total} unique openings across {employers} employers after search broadening) suggests specialized talent scarcity or narrow local demand.",
            "MEDIUM" if total >= 8 else "LOW",
        )

    if compensation.median_salary is not None and compensation.salary_disclosure_percentage >= 30.0:
        return (
            "Favourable",
            f"Healthy market depth ({total} openings across {employers} employers) with clear compensation benchmarks ({compensation.salary_disclosure_percentage}% disclosed) supports predictable recruiting.",
            demand.confidence,
        )

    return (
        "Competitive",
        f"Moderate market activity ({total} unique postings across {employers} employers) requires competitive compensation alignment and clear core skill requirements.",
        demand.confidence,
    )
