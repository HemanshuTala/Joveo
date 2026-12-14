from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.schemas.market_brief import Compensation
from app.services.confidence_service import score_compensation_confidence
from app.utils.salary import convert_salary, summarize_salaries


def _format_currency_compact(amount: Optional[float], currency: str) -> str:
    if amount is None:
        return "N/A"
    if currency == "INR":
        if amount >= 100000:
            return f"INR {amount / 100000:.2f}L"
        return f"INR {amount:,.0f}"
    return f"{currency} {amount:,.0f}"


def _build_salary_histogram(values: List[float], currency: str, bins: int = 5) -> List[Dict[str, Any]]:
    if len(values) < 3:
        return []
    min_v = min(values)
    max_v = max(values)
    if min_v == max_v:
        return [{"range": _format_currency_compact(min_v, currency), "count": len(values)}]

    step = (max_v - min_v) / bins
    buckets: List[Dict[str, Any]] = []
    for i in range(bins):
        low = min_v + i * step
        high = max_v if i == bins - 1 else min_v + (i + 1) * step
        if i == bins - 1:
            count = sum(1 for v in values if low <= v <= high)
        else:
            count = sum(1 for v in values if low <= v < high)
        label = f"{_format_currency_compact(low, currency)} - {_format_currency_compact(high, currency)}"
        buckets.append({"range": label, "count": count, "low": round(low, 2), "high": round(high, 2)})
    return buckets


def analyze_compensation(
    postings: List[Dict[str, Any]],
    target_currency: str = "INR",
    target_period: str = "annual",
) -> Tuple[Compensation, List[Dict[str, Any]]]:
    """
    Normalize salaries across unique postings into target_currency & target_period.
    Returns (Compensation model, postings_with_normalized_salaries).
    """
    total = len(postings)
    midpoints: List[float] = []
    assumptions_set: list[str] = []
    seen_assumptions: set[str] = set()
    enriched_postings: List[Dict[str, Any]] = []
    predicted_count = 0

    for posting in postings:
        p = dict(posting)
        s_min = p.get("salary_min")
        s_max = p.get("salary_max")
        src_cur = p.get("salary_currency") or target_currency
        src_period = p.get("salary_period") or "annual"

        norm_min = None
        norm_max = None
        if s_min is not None:
            norm_min, notes = convert_salary(float(s_min), src_cur, src_period, target_currency, target_period)
            for n in notes:
                if n not in seen_assumptions:
                    seen_assumptions.add(n)
                    assumptions_set.append(n)
        if s_max is not None:
            norm_max, notes = convert_salary(float(s_max), src_cur, src_period, target_currency, target_period)
            for n in notes:
                if n not in seen_assumptions:
                    seen_assumptions.add(n)
                    assumptions_set.append(n)

        norm_mid = None
        if norm_min is not None and norm_max is not None:
            norm_mid = round((norm_min + norm_max) / 2.0, 2)
        elif norm_min is not None:
            norm_mid = norm_min
        elif norm_max is not None:
            norm_mid = norm_max

        if norm_mid is not None and norm_mid > 0:
            midpoints.append(norm_mid)
            if p.get("salary_is_predicted"):
                predicted_count += 1

        p["normalized_salary_min"] = norm_min
        p["normalized_salary_max"] = norm_max
        p["normalized_salary_mid"] = norm_mid
        enriched_postings.append(p)

    sample_size = len(midpoints)
    disclosure_pct = round((sample_size / total) * 100.0, 1) if total > 0 else 0.0
    stats = summarize_salaries(midpoints)

    if predicted_count > 0:
        msg = f"{predicted_count} of {sample_size} salary records are provider-estimated/predicted rather than employer-disclosed."
        assumptions_set.append(msg)

    if sample_size == 0:
        assumptions_set.append(
            "No postings in this sample disclosed valid compensation data; salary benchmarks are omitted rather than fabricated."
        )

    middle_50 = None
    if stats["percentile_25"] is not None and stats["percentile_75"] is not None:
        middle_50 = (
            f"{_format_currency_compact(stats['percentile_25'], target_currency)} – "
            f"{_format_currency_compact(stats['percentile_75'], target_currency)}"
        )

    confidence = score_compensation_confidence(
        total_postings=total,
        salary_sample_size=sample_size,
        disclosure_pct=disclosure_pct,
    )

    comp = Compensation(
        currency=target_currency.upper(),
        period=target_period.lower(),
        minimum_salary=stats["minimum_salary"],
        percentile_25=stats["percentile_25"],
        median_salary=stats["median_salary"],
        percentile_75=stats["percentile_75"],
        maximum_salary=stats["maximum_salary"],
        middle_50_range=middle_50,
        salary_disclosure_percentage=disclosure_pct,
        sample_size=sample_size,
        salary_distribution=_build_salary_histogram(midpoints, target_currency.upper()),
        assumptions=assumptions_set,
        confidence=confidence,
    )
    return comp, enriched_postings
