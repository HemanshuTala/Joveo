from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.services.cache_service import get_cache_service
from app.services.free_jobs_service import parse_salary_string, strip_html
from app.services.job_provider import (
    JobProvider,
    JobProviderAuthError,
    JobProviderError,
    JobProviderRateLimitError,
    JobProviderTimeoutError,
    JobSearchResult,
)
from app.utils.normalization import (
    canonicalize_url,
    clean_whitespace,
    normalize_company,
    normalize_location,
    normalize_title,
)

logger = logging.getLogger(__name__)

JOOBLE_API_BASE = "https://jooble.org/api"

COUNTRY_NAME_BY_CODE = {
    "in": "India",
    "us": "USA",
    "gb": "UK",
    "uk": "UK",
    "ca": "Canada",
    "au": "Australia",
    "sg": "Singapore",
    "de": "Germany",
    "fr": "France",
    "nl": "Netherlands",
}


def _qualify_jooble_location(location: Optional[str], country_code: Optional[str]) -> str:
    """
    Jooble's global REST endpoint expects country-qualified locations (e.g. 'Bangalore, India'
    or 'India', rather than bare 'Bangalore').
    """
    loc = clean_whitespace(location or "")
    if not loc:
        return COUNTRY_NAME_BY_CODE.get((country_code or "in").lower(), "India")

    lowered = loc.lower()
    if lowered in {"remote", "anywhere", "worldwide", "global"}:
        return ""

    known_countries = {
        "india", "usa", "united states", "uk", "united kingdom",
        "canada", "australia", "singapore", "germany", "france", "netherlands",
    }
    if any(re.search(rf"\b{re.escape(c)}\b", lowered) for c in known_countries):
        return loc

    country_name = COUNTRY_NAME_BY_CODE.get((country_code or "").lower())
    if country_name and country_name.lower() not in lowered:
        return f"{loc}, {country_name}"
    return loc


def normalize_jooble_record(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None

    title = clean_whitespace(strip_html(str(raw.get("title") or "")))
    if not title:
        return None

    company = clean_whitespace(str(raw.get("company") or "")) or "Undisclosed Employer"
    location = clean_whitespace(str(raw.get("location") or "")) or "Unspecified"
    snippet = strip_html(str(raw.get("snippet") or ""))
    url = str(raw.get("link") or "").strip()
    ext_id = str(raw.get("id") or "").strip() or None
    raw_source = clean_whitespace(str(raw.get("source") or ""))
    source_label = f"Jooble ({raw_source})" if raw_source else "Jooble"

    sal_min, sal_max, sal_cur, sal_period = parse_salary_string(raw.get("salary"))
    if (sal_min or sal_max) and sal_cur == "USD" and "india" in location.lower() and "$" not in str(raw.get("salary") or ""):
        sal_cur = "INR"

    updated = str(raw.get("updated") or "").strip() or None
    contract_type = clean_whitespace(str(raw.get("type") or "")) or None

    return {
        "posting_id": f"jooble-{ext_id}" if ext_id else f"jooble-{abs(hash((title, company, url)))}",
        "external_id": f"jooble-{ext_id}" if ext_id else None,
        "title": title,
        "normalized_title": normalize_title(title),
        "company": company,
        "normalized_company": normalize_company(company),
        "location": location,
        "normalized_location": normalize_location(location),
        "description": snippet,
        "salary_min": sal_min,
        "salary_max": sal_max,
        "salary_currency": sal_cur,
        "salary_period": sal_period,
        "salary_is_predicted": False,
        "created_at": updated,
        "url": url,
        "canonical_url": canonicalize_url(url),
        "source": source_label,
        "contract_type": contract_type,
        "category": None,
    }


class JoobleJobProvider(JobProvider):
    """Official Jooble REST API integration (https://jooble.org/api/{key})."""

    provider_name = "Jooble Jobs API"

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.jooble_api_key
        self.default_country = settings.adzuna_default_country
        self.timeout_seconds = timeout_seconds or settings.adzuna_timeout_seconds
        self._client = http_client
        self._cache = get_cache_service()

    def _call_jooble(self, keywords: str, location: str, page: int) -> Dict[str, Any]:
        endpoint = f"{JOOBLE_API_BASE}/{self.api_key}"
        body: Dict[str, Any] = {
            "keywords": keywords.strip(),
            "page": max(1, int(page)),
        }
        if location:
            body["location"] = location

        try:
            if self._client is not None:
                resp = self._client.post(endpoint, json=body, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(endpoint, json=body)
        except httpx.TimeoutException as exc:
            raise JobProviderTimeoutError(
                f"Jooble API timed out after {self.timeout_seconds}s while searching '{keywords}'."
            ) from exc
        except httpx.RequestError as exc:
            raise JobProviderError(f"Network error contacting Jooble API: {exc}") from exc

        if resp.status_code in (401, 403):
            raise JobProviderAuthError(
                f"Jooble API rejected credentials (HTTP {resp.status_code}). Check JOOBLE_API_KEY."
            )
        if resp.status_code == 429:
            raise JobProviderRateLimitError("Jooble API daily/rate limit exceeded (HTTP 429).")
        if resp.status_code >= 400:
            raise JobProviderError(f"Jooble API returned HTTP {resp.status_code}: {resp.text[:300]}")

        try:
            data = resp.json()
        except Exception as exc:
            raise JobProviderError(f"Jooble API returned invalid JSON: {exc}") from exc

        return data if isinstance(data, dict) else {}

    def search_jobs(
        self,
        query: str,
        location: Optional[str] = None,
        page: int = 1,
        results_per_page: int = 25,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        country: Optional[str] = None,
    ) -> JobSearchResult:
        if not self.api_key:
            raise JobProviderAuthError(
                "Jooble API key (JOOBLE_API_KEY) is not configured."
            )

        resolved_country = (country or self.default_country or "in").lower()
        qualified_loc = _qualify_jooble_location(location, resolved_country)
        safe_page = max(1, int(page))

        cache_key = self._cache.make_key(
            "jooble_jobs",
            {
                "keywords": query.strip().lower(),
                "location": qualified_loc.lower(),
                "page": safe_page,
            },
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return JobSearchResult(**cached, cached=True)

        payload = self._call_jooble(query, qualified_loc, safe_page)
        raw_jobs = payload.get("jobs") or []

        # If a city-qualified location returned 0 results on page 1, try broader country level once
        if not raw_jobs and safe_page == 1 and "," in qualified_loc:
            fallback_loc = qualified_loc.split(",")[-1].strip()
            if fallback_loc:
                payload = self._call_jooble(query, fallback_loc, 1)
                raw_jobs = payload.get("jobs") or []

        normalized: List[Dict[str, Any]] = []
        for item in raw_jobs:
            rec = normalize_jooble_record(item)
            if rec is not None:
                normalized.append(rec)

        result = JobSearchResult(
            provider=self.provider_name,
            total_available=int(payload.get("totalCount") or len(normalized)),
            postings=normalized,
            page=safe_page,
            results_per_page=len(normalized) or results_per_page,
            country=resolved_country,
            cached=False,
        )
        # Cache 30 minutes to conserve Jooble's 100/day default request allowance
        self._cache.set(cache_key, result.model_dump(exclude={"cached"}), ttl_seconds=1800)
        return result
