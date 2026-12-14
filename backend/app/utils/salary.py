from __future__ import annotations

import math
from typing import Iterable, List, Optional, Tuple

# Reference FX rates to USD (explicitly documented as static reference rates when cross-currency conversion is needed)
FX_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "INR": 0.0118,  # ~84.7 INR = 1 USD
    "GBP": 1.27,
    "EUR": 1.08,
    "CAD": 0.71,
    "AUD": 0.64,
    "SGD": 0.74,
}

PERIOD_TO_ANNUAL_MULTIPLIER: dict[str, float] = {
    "hourly": 2080.0,   # 40 hrs/week * 52 weeks
    "daily": 260.0,     # 5 days/week * 52 weeks
    "weekly": 52.0,
    "monthly": 12.0,
    "annual": 1.0,
    "yearly": 1.0,
}

COUNTRY_DEFAULT_CURRENCY: dict[str, str] = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "uk": "GBP",
    "ca": "CAD",
    "au": "AUD",
    "sg": "SGD",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
}


def detect_period_from_amount(
    amount: float,
    declared_period: Optional[str],
    currency: str,
) -> Tuple[str, Optional[str]]:
    """
    Validate or infer salary period from declared period and numeric magnitude.
    Returns (resolved_period, assumption_note).
    """
    period = (declared_period or "annual").lower().strip()
    if period == "yearly":
        period = "annual"

    # Guard against obvious mislabeling (e.g., hourly rate tagged as annual, or annual tagged as hourly)
    if currency == "INR":
        if period == "annual" and 0 < amount < 5000:
            return "hourly", "Amount < 5,000 INR flagged as hourly rather than annual."
        if period == "annual" and 5000 <= amount < 150000:
            return "monthly", "Amount between 5,000 and 150,000 INR interpreted as monthly compensation."
        if period == "hourly" and amount > 15000:
            return "annual", "Amount > 15,000 INR/hr interpreted as annual compensation."
    else:
        if period == "annual" and 0 < amount < 400:
            return "hourly", f"Amount < 400 {currency} interpreted as hourly rate."
        if period == "annual" and 400 <= amount < 12000:
            return "monthly", f"Amount between 400 and 12,000 {currency} interpreted as monthly rate."
        if period == "hourly" and amount > 1000:
            return "annual", f"Amount > 1,000 {currency}/hr interpreted as annual compensation."

    if not declared_period:
        return period, f"Missing pay period defaulted to {period} based on magnitude."
    return period, None


def convert_salary(
    amount: Optional[float],
    from_currency: str,
    from_period: str,
    to_currency: str,
    to_period: str = "annual",
) -> Tuple[Optional[float], List[str]]:
    """
    Normalize a salary value into target currency and period.
    Returns (converted_amount, list_of_assumptions).
    """
    if amount is None or amount <= 0 or math.isnan(amount) or math.isinf(amount):
        return None, []

    assumptions: List[str] = []
    src_cur = (from_currency or "USD").upper()
    dst_cur = (to_currency or src_cur).upper()

    resolved_period, period_note = detect_period_from_amount(amount, from_period, src_cur)
    if period_note:
        assumptions.append(period_note)

    # Convert to annual first
    annual_mult = PERIOD_TO_ANNUAL_MULTIPLIER.get(resolved_period, 1.0)
    annual_amount = amount * annual_mult
    if resolved_period != to_period:
        assumptions.append(
            f"Normalized {resolved_period} compensation to {to_period} using standard work-year multipliers (2,080 hrs/yr, 260 days/yr, 12 mos/yr)."
        )

    # Convert annual to target period
    target_mult = PERIOD_TO_ANNUAL_MULTIPLIER.get(to_period.lower(), 1.0)
    target_period_amount = annual_amount / target_mult

    # Currency conversion if needed
    if src_cur != dst_cur:
        src_rate = FX_TO_USD.get(src_cur)
        dst_rate = FX_TO_USD.get(dst_cur)
        if src_rate and dst_rate:
            usd_val = target_period_amount * src_rate
            converted = usd_val / dst_rate
            assumptions.append(
                f"Converted {src_cur} to {dst_cur} using static reference FX rates (1 USD = {round(1/dst_rate, 2)} {dst_cur})."
            )
            return round(converted, 2), assumptions
        return None, [f"Unsupported currency conversion from {src_cur} to {dst_cur}."]

    return round(target_period_amount, 2), assumptions


def compute_percentile(sorted_values: List[float], percentile: float) -> Optional[float]:
    """Compute linear-interpolated percentile (0..100) from a sorted non-empty list."""
    if not sorted_values:
        return None
    n = len(sorted_values)
    if n == 1:
        return round(sorted_values[0], 2)
    k = (n - 1) * (percentile / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_values[int(k)], 2)
    d0 = sorted_values[f] * (c - k)
    d1 = sorted_values[c] * (k - f)
    return round(d0 + d1, 2)


def summarize_salaries(values: Iterable[float]) -> dict[str, Optional[float]]:
    clean = sorted(v for v in values if v is not None and v > 0 and not math.isnan(v))
    if not clean:
        return {
            "minimum_salary": None,
            "percentile_25": None,
            "median_salary": None,
            "percentile_75": None,
            "maximum_salary": None,
        }
    return {
        "minimum_salary": round(clean[0], 2),
        "percentile_25": compute_percentile(clean, 25.0),
        "median_salary": compute_percentile(clean, 50.0),
        "percentile_75": compute_percentile(clean, 75.0),
        "maximum_salary": round(clean[-1], 2),
    }
