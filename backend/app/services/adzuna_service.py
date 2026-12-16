from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.services.cache_service import get_cache_service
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
from app.utils.salary import COUNTRY_DEFAULT_CURRENCY

logger = logging.getLogger(__name__)

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs"

SUPPORTED_ADZUNA_COUNTRIES = {
    "gb", "us", "in", "au", "ca", "de", "fr", "nl", "sg",
    "nz", "za", "br", "pl", "at", "ch", "it", "es", "mx", "be",
}

LOCATION_TO_COUNTRY = {
    "india": "in",
    "bangalore": "in",
    "bengaluru": "in",
    "mumbai": "in",
    "hyderabad": "in",
    "pune": "in",
    "chennai": "in",
    "delhi": "in",
    "gurgaon": "in",
    "gurugram": "in",
    "noida": "in",
    "kolkata": "in",
    "ahmedabad": "in",
    "united states": "us",
    "usa": "us",
    "new york": "us",
    "san francisco": "us",
    "seattle": "us",
    "austin": "us",
    "boston": "us",
    "chicago": "us",
    "los angeles": "us",
    "california": "us",
    "texas": "us",
    "united kingdom": "gb",
    "uk": "gb",
    "london": "gb",
    "manchester": "gb",
    "birmingham": "gb",
    "edinburgh": "gb",
    "canada": "ca",
    "toronto": "ca",
    "vancouver": "ca",
    "montreal": "ca",
    "australia": "au",
    "sydney": "au",
    "melbourne": "au",
    "brisbane": "au",
    "singapore": "sg",
    "germany": "de",
    "berlin": "de",
    "munich": "de",
    "france": "fr",
    "paris": "fr",
    "netherlands": "nl",
    "amsterdam": "nl",
}


def infer_country_code(location: Optional[str], fallback: str = "in") -> str:
    if not location:
        return fallback if fallback in SUPPORTED_ADZUNA_COUNTRIES else "in"
    lowered = location.lower()
    for keyword, code in LOCATION_TO_COUNTRY.items():
        if re.search(rf"\b{re.escape(keyword)}\b", lowered):
            return code
    return fallback if fallback in SUPPORTED_ADZUNA_COUNTRIES else "in"


def _compute_max_days_old(date_from: Optional[str]) -> Optional[int]:
    if not date_from:
        return None
    try:
        dt = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (datetime.now(timezone.utc) - dt).days
        return max(1, min(delta, 90))
    except Exception:
        return None


def _detect_salary_period_in_text(description: str, title: str) -> str:
    text = f"{title} {description}".lower()
    if re.search(r"(/hr|\bper\s+hour\b|\bhourly\b)", text):
        return "hourly"
    if re.search(r"(/day|\bper\s+day\b|\bdaily\b)", text):
        return "daily"
    if re.search(r"(/month|\bper\s+month\b|\bmonthly\b|\bp\.?m\.?\b)", text):
        return "monthly"
    return "annual"


def normalize_adzuna_record(raw: Dict[str, Any], country: str) -> Optional[Dict[str, Any]]:
    """Convert a raw Adzuna job dict into a safe normalized posting dict."""
    if not isinstance(raw, dict):
        return None

    title = clean_whitespace(str(raw.get("title") or ""))
    if not title:
        return None

    company_obj = raw.get("company")
    if isinstance(company_obj, dict):
        company = clean_whitespace(str(company_obj.get("display_name") or "Undisclosed Employer"))
    elif isinstance(company_obj, str):
        company = clean_whitespace(company_obj) or "Undisclosed Employer"
    else:
        company = "Undisclosed Employer"

    loc_obj = raw.get("location")
    if isinstance(loc_obj, dict):
        location = clean_whitespace(str(loc_obj.get("display_name") or ""))
        if not location and isinstance(loc_obj.get("area"), list):
            location = ", ".join(str(x) for x in loc_obj["area"] if x)
    elif isinstance(loc_obj, str):
        location = clean_whitespace(loc_obj)
    else:
        location = ""
    if not location:
        location = country.upper()

    description = clean_whitespace(str(raw.get("description") or ""))
    url = str(raw.get("redirect_url") or raw.get("url") or "").strip()
    external_id = str(raw.get("id") or "").strip() or None

    salary_min = None
    salary_max = None
    try:
        if raw.get("salary_min") is not None:
            val = float(raw["salary_min"])
            if val > 0:
                salary_min = val
    except (TypeError, ValueError):
        salary_min = None

    try:
        if raw.get("salary_max") is not None:
            val = float(raw["salary_max"])
            if val > 0:
                salary_max = val
    except (TypeError, ValueError):
        salary_max = None

    if salary_min and salary_max and salary_min > salary_max:
        salary_min, salary_max = salary_max, salary_min

    salary_is_predicted = str(raw.get("salary_is_predicted", "0")) == "1"
    default_currency = COUNTRY_DEFAULT_CURRENCY.get(country.lower(), "USD")
    detected_period = _detect_salary_period_in_text(description, title)

    cat_obj = raw.get("category")
    category = cat_obj.get("label") if isinstance(cat_obj, dict) else None

    contract_parts = [
        str(raw.get("contract_type") or "").strip(),
        str(raw.get("contract_time") or "").strip(),
    ]
    contract_type = " / ".join(p for p in contract_parts if p) or None

    created_raw = raw.get("created")
    created_at = str(created_raw).strip() if created_raw else None

    posting_id = external_id or f"adzuna-{abs(hash((title, company, url)))}"

    return {
        "posting_id": posting_id,
        "external_id": external_id,
        "title": title,
        "normalized_title": normalize_title(title),
        "company": company,
        "normalized_company": normalize_company(company),
        "location": location,
        "normalized_location": normalize_location(location),
        "description": description,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": default_currency if (salary_min or salary_max) else None,
        "salary_period": detected_period if (salary_min or salary_max) else None,
        "salary_is_predicted": salary_is_predicted,
        "created_at": created_at,
        "url": url,
        "canonical_url": canonicalize_url(url),
        "source": "Adzuna",
        "contract_type": contract_type,
        "category": category,
    }


class AdzunaJobProvider(JobProvider):
    """Production integration with the Adzuna Jobs REST API."""

    provider_name = "Adzuna"

    def __init__(
        self,
        app_id: Optional[str] = None,
        app_key: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        settings = get_settings()
        self.app_id = app_id if app_id is not None else settings.adzuna_app_id
        self.app_key = app_key if app_key is not None else settings.adzuna_app_key
        self.default_country = settings.adzuna_default_country
        self.timeout_seconds = timeout_seconds or settings.adzuna_timeout_seconds
        self._client = http_client
        self._cache = get_cache_service()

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
        if not self.app_id or not self.app_key:
            raise JobProviderAuthError(
                "Adzuna API credentials (ADZUNA_APP_ID and ADZUNA_APP_KEY) are not configured. "
                "Add them to backend/.env to fetch live job postings."
            )

        resolved_country = (
            country.lower()
            if country and country.lower() in SUPPORTED_ADZUNA_COUNTRIES
            else infer_country_code(location, fallback=self.default_country)
        )
        safe_page = max(1, int(page))
        safe_rpp = max(1, min(int(results_per_page), 50))

        cache_payload = {
            "provider": "adzuna",
            "query": query.strip().lower(),
            "location": (location or "").strip().lower(),
            "page": safe_page,
            "rpp": safe_rpp,
            "date_from": date_from,
            "date_to": date_to,
            "country": resolved_country,
        }
        cache_key = self._cache.make_key("jobs", cache_payload)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return JobSearchResult(**cached, cached=True)

        params: Dict[str, Any] = {
            "app_id": self.app_id,
            "app_key": self.app_key,
            "what": query.strip(),
            "results_per_page": safe_rpp,
            "content-type": "application/json",
        }
        if location and location.strip():
            # Strip country suffix if already matched, or pass city/region cleanly
            cleaned_loc = re.sub(r",?\s*\b(india|usa|united states|uk|united kingdom|canada|australia)\b", "", location, flags=re.IGNORECASE).strip(" ,")
            if cleaned_loc and cleaned_loc.lower() not in {"remote", "anywhere"}:
                params["where"] = cleaned_loc
            elif "remote" in location.lower():
                params["what"] = f"{params['what']} remote".strip()

        max_days = _compute_max_days_old(date_from)
        if max_days is not None:
            params["max_days_old"] = max_days

        endpoint = f"{ADZUNA_BASE_URL}/{resolved_country}/search/{safe_page}"

        try:
            if self._client is not None:
                response = self._client.get(endpoint, params=params, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    response = client.get(endpoint, params=params)
        except httpx.TimeoutException as exc:
            raise JobProviderTimeoutError(
                f"Adzuna API timed out after {self.timeout_seconds}s while searching '{query}'."
            ) from exc
        except httpx.RequestError as exc:
            raise JobProviderError(f"Network error contacting Adzuna API: {exc}") from exc

        if response.status_code in (401, 403):
            raise JobProviderAuthError(
                "Adzuna API rejected the configured credentials (HTTP "
                f"{response.status_code}). Verify ADZUNA_APP_ID and ADZUNA_APP_KEY."
            )
        if response.status_code == 429:
            raise JobProviderRateLimitError(
                "Adzuna API rate limit exceeded (HTTP 429). Please wait before retrying."
            )
        if response.status_code >= 400:
            raise JobProviderError(
                f"Adzuna API returned HTTP {response.status_code}: {response.text[:300]}"
            )

        try:
            payload = response.json()
        except Exception as exc:
            raise JobProviderError(f"Adzuna API returned invalid JSON: {exc}") from exc

        if not isinstance(payload, dict):
            raise JobProviderError("Unexpected Adzuna API payload format.")

        raw_results = payload.get("results") or []
        if not isinstance(raw_results, list):
            raw_results = []

        normalized: List[Dict[str, Any]] = []
        for item in raw_results:
            rec = normalize_adzuna_record(item, country=resolved_country)
            if rec is not None:
                normalized.append(rec)

        result = JobSearchResult(
            provider="Adzuna",
            total_available=int(payload.get("count") or len(normalized)),
            postings=normalized,
            page=safe_page,
            results_per_page=safe_rpp,
            country=resolved_country,
            cached=False,
        )
        self._cache.set(cache_key, result.model_dump(exclude={"cached"}))
        return result


class SmartMultiJobsProvider(JobProvider):
    """
    Combines Jooble REST API (local city/country coverage) with FreePublicJobsProvider
    (Jobicy + Remotive + Arbeitnow) when location is remote/global or Jooble returns <15 results.
    """

    provider_name = "Jooble + Free Public APIs (Jobicy + Remotive + Arbeitnow)"

    def __init__(self, jooble: JobProvider, free_pub: JobProvider) -> None:
        self._jooble = jooble
        self._free = free_pub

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
        postings: List[Dict[str, Any]] = []
        total_avail = 0
        errors: List[str] = []

        try:
            j_res = self._jooble.search_jobs(
                query=query,
                location=location,
                page=page,
                results_per_page=results_per_page,
                date_from=date_from,
                date_to=date_to,
                country=country,
            )
            postings.extend(j_res.postings)
            total_avail += j_res.total_available
        except JobProviderError as exc:
            errors.append(str(exc))

        is_remote = bool(location and any(w in location.lower() for w in ("remote", "worldwide", "anywhere")))
        if page == 1 and (is_remote or len(postings) < 15):
            try:
                f_res = self._free.search_jobs(
                    query=query,
                    location=location,
                    page=1,
                    results_per_page=results_per_page,
                    date_from=date_from,
                    date_to=date_to,
                    country=country,
                )
                postings.extend(f_res.postings)
                total_avail += f_res.total_available
            except JobProviderError as exc:
                errors.append(str(exc))

        if not postings and errors:
            raise JobProviderError("; ".join(errors))

        return JobSearchResult(
            provider=self.provider_name,
            total_available=total_avail,
            postings=postings,
            page=page,
            results_per_page=results_per_page,
            country=country or "global",
            cached=False,
        )


def get_job_provider() -> JobProvider:
    """Factory returning the active JobProvider adapter (Adzuna, Jooble+Free, Jooble, or Free)."""
    settings = get_settings()
    mode = settings.job_provider.lower()
    if mode == "adzuna" or (mode == "auto" and settings.has_adzuna_credentials):
        return AdzunaJobProvider()
    if mode == "jooble":
        from app.services.jooble_service import JoobleJobProvider

        return JoobleJobProvider()
    if mode == "auto" and settings.has_jooble_credentials:
        from app.services.free_jobs_service import FreePublicJobsProvider
        from app.services.jooble_service import JoobleJobProvider

        return SmartMultiJobsProvider(JoobleJobProvider(), FreePublicJobsProvider())
    from app.services.free_jobs_service import FreePublicJobsProvider

    return FreePublicJobsProvider()
