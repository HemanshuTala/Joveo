from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import get_settings
from app.services.cache_service import get_cache_service
from app.services.job_provider import (
    JobProvider,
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

REMOTIVE_URL = "https://remotive.com/api/remote-jobs"
JOBICY_URL = "https://jobicy.com/api/v2/remote-jobs"
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"

CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
}


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_html)
    return clean_whitespace(html.unescape(text))


def parse_salary_string(raw: Optional[str]) -> Tuple[Optional[float], Optional[float], Optional[str], Optional[str]]:
    """
    Parse free-form salary strings like '$35,3k- $52k', '$120,000 - $150,000',
    '€60k - €80k', or '$50/hr' into (min, max, currency, period).
    """
    if not raw or not isinstance(raw, str):
        return None, None, None, None

    text = raw.strip()
    if not text:
        return None, None, None, None

    currency = "USD"
    for sym, code in CURRENCY_SYMBOLS.items():
        if sym in text:
            currency = code
            break
    for code in ("USD", "EUR", "GBP", "INR", "CAD", "AUD", "SGD"):
        if re.search(rf"\b{code}\b", text, re.IGNORECASE):
            currency = code
            break
    if re.search(r"\bLPA\b|\blakhs?\b|\blacs?\b", text, re.IGNORECASE):
        currency = "INR"

    period = "annual"
    lowered = text.lower()
    if any(tok in lowered for tok in ("/hr", "per hour", "hourly")):
        period = "hourly"
    elif any(tok in lowered for tok in ("/day", "per day", "daily")):
        period = "daily"
    elif any(tok in lowered for tok in ("/mo", "per month", "monthly")):
        period = "monthly"

    # Extract numeric tokens with optional k / l / lpa suffix
    matches = re.findall(r"(\d+(?:[.,]\d+)?)\s*(lpa|lakhs?|lacs?|[kKlL])?", text, re.IGNORECASE)
    values: List[float] = []
    has_global_lpa = bool(re.search(r"\b(lpa|lakhs?|lacs?)\b", text, re.IGNORECASE))
    for num_str, suffix in matches:
        # Handle European/Remotive comma decimals like "35,3k" -> 35.3k when followed by k and 1-2 digits after comma
        cleaned_num = num_str
        if suffix and "," in num_str and "." not in num_str:
            parts = num_str.split(",")
            if len(parts[-1]) <= 2:
                cleaned_num = num_str.replace(",", ".")
            else:
                cleaned_num = num_str.replace(",", "")
        else:
            cleaned_num = num_str.replace(",", "")

        try:
            val = float(cleaned_num)
        except ValueError:
            continue

        suf = (suffix or "").lower()
        if suf == "k":
            val *= 1000.0
        elif suf in {"l", "lpa", "lakh", "lakhs", "lac", "lacs"} or (has_global_lpa and val < 200):
            val *= 100000.0
        if val > 0:
            values.append(val)

    if not values:
        return None, None, None, None

    # Ignore tiny spurious numbers like "40" hrs if huge numbers also exist
    if len(values) >= 2:
        s_min, s_max = min(values[0], values[1]), max(values[0], values[1])
    else:
        s_min = s_max = values[0]

    return round(s_min, 2), round(s_max, 2), currency, period


def _matches_query(text: str, query: str) -> bool:
    tokens = [
        t for t in re.split(r"[\s,/-]+", (query or "").lower())
        if len(t) > 1 and t not in {"senior", "junior", "lead", "staff", "the", "and", "for"}
    ]
    if not tokens:
        return True
    lowered = text.lower()
    return any(tok in lowered for tok in tokens)


def _matches_location(posting_loc: str, target_loc: Optional[str]) -> bool:
    if not target_loc or not target_loc.strip():
        return True
    t = target_loc.strip().lower()
    if t in {"remote", "worldwide", "anywhere", "global"}:
        return True
    p = (posting_loc or "").lower()
    if any(w in p for w in ("worldwide", "anywhere", "global", "remote")):
        return True
    loc_tokens = [tok for tok in re.split(r"[\s,/-]+", t) if len(tok) > 2]
    return any(tok in p for tok in loc_tokens)


class FreePublicJobsProvider(JobProvider):
    """
    Zero-API-key public jobs aggregator combining official free JSON feeds:
      1. Jobicy Public Remote Jobs API (https://jobicy.com/api/v2/remote-jobs)
      2. Remotive Public Jobs API (https://remotive.com/api/remote-jobs)
      3. Arbeitnow Public Job Board API (https://www.arbeitnow.com/api/job-board-api)

    Preserves direct source attribution and original posting URLs as required by each API's terms.
    """

    provider_name = "Free Public APIs (Jobicy + Remotive + Arbeitnow)"

    def __init__(
        self,
        timeout_seconds: Optional[float] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        settings = get_settings()
        self.timeout_seconds = timeout_seconds or settings.adzuna_timeout_seconds
        self._client = http_client
        self._cache = get_cache_service()

    def _get_json(self, url: str, params: Optional[Dict[str, Any]] = None, cache_ttl: int = 1800) -> Dict[str, Any]:
        cache_key = self._cache.make_key("free_jobs_http", {"url": url, "params": params or {}})
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        headers = {"User-Agent": "TalentMarketScout/1.0 (Joveo Assessment)"}
        try:
            if self._client is not None:
                resp = self._client.get(url, params=params, headers=headers, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True) as client:
                    resp = client.get(url, params=params, headers=headers)
        except httpx.TimeoutException as exc:
            raise JobProviderTimeoutError(f"Timed out fetching {url}") from exc
        except httpx.RequestError as exc:
            raise JobProviderError(f"Network error fetching {url}: {exc}") from exc

        if resp.status_code == 429:
            raise JobProviderRateLimitError(f"Rate limit (429) from {url}")
        if resp.status_code >= 400:
            raise JobProviderError(f"HTTP {resp.status_code} from {url}")

        data = resp.json()
        if isinstance(data, dict):
            self._cache.set(cache_key, data, ttl_seconds=cache_ttl)
            return data
        return {}

    def _fetch_jobicy(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        # Pick the primary technical/role keyword as tag for Jobicy
        tokens = [
            t for t in re.split(r"[\s,/-]+", query.lower())
            if len(t) > 1 and t not in {"senior", "junior", "lead", "staff", "developer", "engineer"}
        ]
        params: Dict[str, Any] = {"count": min(50, limit)}
        if tokens:
            params["tag"] = tokens[0]

        data = self._get_json(JOBICY_URL, params=params, cache_ttl=1800)
        jobs = data.get("jobs") or []
        if not jobs and "tag" in params:
            # Fallback to general feed and filter locally
            data = self._get_json(JOBICY_URL, params={"count": 50}, cache_ttl=1800)
            jobs = data.get("jobs") or []

        results: List[Dict[str, Any]] = []
        for raw in jobs:
            if not isinstance(raw, dict):
                continue
            title = clean_whitespace(str(raw.get("jobTitle") or ""))
            if not title:
                continue
            desc = strip_html(str(raw.get("jobDescription") or raw.get("jobExcerpt") or ""))
            if not _matches_query(f"{title} {desc}", query):
                continue

            company = clean_whitespace(str(raw.get("companyName") or "Undisclosed Employer"))
            loc = clean_whitespace(str(raw.get("jobGeo") or "Remote / Anywhere"))
            url = str(raw.get("url") or "").strip()

            sal_min = raw.get("annualSalaryMin")
            sal_max = raw.get("annualSalaryMax")
            sal_cur = raw.get("salaryCurrency") or "USD"
            try:
                sal_min_f = float(sal_min) if sal_min else None
                sal_max_f = float(sal_max) if sal_max else None
            except (TypeError, ValueError):
                sal_min_f, sal_max_f = None, None

            job_types = raw.get("jobType") or []
            contract = ", ".join(str(x) for x in job_types) if isinstance(job_types, list) else str(job_types or "")
            industries = raw.get("jobIndustry") or []
            category = ", ".join(str(x) for x in industries) if isinstance(industries, list) else None

            results.append({
                "posting_id": f"jobicy-{raw.get('id') or abs(hash(url))}",
                "external_id": f"jobicy-{raw.get('id')}" if raw.get("id") else None,
                "title": title,
                "normalized_title": normalize_title(title),
                "company": company,
                "normalized_company": normalize_company(company),
                "location": loc,
                "normalized_location": normalize_location(loc),
                "description": desc,
                "salary_min": sal_min_f,
                "salary_max": sal_max_f,
                "salary_currency": sal_cur if (sal_min_f or sal_max_f) else None,
                "salary_period": "annual" if (sal_min_f or sal_max_f) else None,
                "salary_is_predicted": False,
                "created_at": str(raw.get("pubDate") or "") or None,
                "url": url,
                "canonical_url": canonicalize_url(url),
                "source": "Jobicy",
                "contract_type": contract or None,
                "category": category,
            })
        return results

    def _fetch_remotive(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        # Cache Remotive aggressively (3600s) to stay well under Remotive's polite rate recommendation
        data = self._get_json(REMOTIVE_URL, params={"search": query, "limit": min(50, limit)}, cache_ttl=3600)
        jobs = data.get("jobs") or []
        results: List[Dict[str, Any]] = []

        for raw in jobs:
            if not isinstance(raw, dict):
                continue
            title = clean_whitespace(str(raw.get("title") or ""))
            if not title:
                continue
            company = clean_whitespace(str(raw.get("company_name") or "Undisclosed Employer"))
            loc = clean_whitespace(str(raw.get("candidate_required_location") or "Worldwide"))
            tags = raw.get("tags") or []
            tags_str = ", ".join(str(t) for t in tags if t)
            desc = strip_html(str(raw.get("description") or ""))
            if tags_str:
                desc = f"Skills/Tags: {tags_str}. {desc}"
            url = str(raw.get("url") or "").strip()

            sal_min, sal_max, sal_cur, sal_period = parse_salary_string(raw.get("salary"))

            results.append({
                "posting_id": f"remotive-{raw.get('id') or abs(hash(url))}",
                "external_id": f"remotive-{raw.get('id')}" if raw.get("id") else None,
                "title": title,
                "normalized_title": normalize_title(title),
                "company": company,
                "normalized_company": normalize_company(company),
                "location": loc,
                "normalized_location": normalize_location(loc),
                "description": desc,
                "salary_min": sal_min,
                "salary_max": sal_max,
                "salary_currency": sal_cur,
                "salary_period": sal_period,
                "salary_is_predicted": False,
                "created_at": str(raw.get("publication_date") or "") or None,
                "url": url,
                "canonical_url": canonicalize_url(url),
                "source": "Remotive",
                "contract_type": str(raw.get("job_type") or "") or None,
                "category": str(raw.get("category") or "") or None,
            })
        return results

    def _fetch_arbeitnow(self, query: str, page: int = 1) -> List[Dict[str, Any]]:
        data = self._get_json(ARBEITNOW_URL, params={"page": max(1, page)}, cache_ttl=1800)
        jobs = data.get("data") or []
        results: List[Dict[str, Any]] = []

        for raw in jobs:
            if not isinstance(raw, dict):
                continue
            title = clean_whitespace(str(raw.get("title") or ""))
            if not title:
                continue
            desc = strip_html(str(raw.get("description") or ""))
            tags = raw.get("tags") or []
            tags_str = ", ".join(str(t) for t in tags if t)
            if tags_str:
                desc = f"Tags: {tags_str}. {desc}"

            if not _matches_query(f"{title} {desc}", query):
                continue

            company = clean_whitespace(str(raw.get("company_name") or "Undisclosed Employer"))
            loc = clean_whitespace(str(raw.get("location") or ("Remote" if raw.get("remote") else "Unspecified")))
            if raw.get("remote") and "remote" not in loc.lower():
                loc = f"{loc} (Remote)"
            url = str(raw.get("url") or "").strip()
            slug = str(raw.get("slug") or "")

            created_iso = None
            ts = raw.get("created_at")
            if isinstance(ts, (int, float)) and ts > 0:
                try:
                    # Guard against future/ms timestamps
                    if ts > 1e12:
                        ts = ts / 1000.0
                    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                    created_iso = dt.isoformat()
                except Exception:
                    created_iso = None

            job_types = raw.get("job_types") or []
            contract = ", ".join(str(x) for x in job_types) if isinstance(job_types, list) else None

            results.append({
                "posting_id": f"arbeitnow-{slug or abs(hash(url))}",
                "external_id": f"arbeitnow-{slug}" if slug else None,
                "title": title,
                "normalized_title": normalize_title(title),
                "company": company,
                "normalized_company": normalize_company(company),
                "location": loc,
                "normalized_location": normalize_location(loc),
                "description": desc,
                "salary_min": None,
                "salary_max": None,
                "salary_currency": None,
                "salary_period": None,
                "salary_is_predicted": False,
                "created_at": created_iso,
                "url": url,
                "canonical_url": canonicalize_url(url),
                "source": "Arbeitnow",
                "contract_type": contract,
                "category": tags[0] if tags else None,
            })
        return results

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
        cache_key = self._cache.make_key(
            "free_agg_search",
            {
                "query": query.strip().lower(),
                "location": (location or "").strip().lower(),
                "page": page,
                "rpp": results_per_page,
            },
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return JobSearchResult(**cached, cached=True)

        combined: List[Dict[str, Any]] = []
        source_errors: List[str] = []

        # On page 1 query Remotive + Jobicy + Arbeitnow; on page >= 2 paginate Arbeitnow
        if page == 1:
            for fetcher in (
                lambda: self._fetch_remotive(query, limit=results_per_page),
                lambda: self._fetch_jobicy(query, limit=results_per_page),
                lambda: self._fetch_arbeitnow(query, page=1),
            ):
                try:
                    combined.extend(fetcher())
                except JobProviderError as exc:
                    source_errors.append(str(exc))
                    logger.warning("Free jobs sub-source error: %s", exc)
                except Exception as exc:
                    source_errors.append(str(exc))
                    logger.warning("Unexpected free jobs sub-source error: %s", exc)
        else:
            try:
                combined.extend(self._fetch_arbeitnow(query, page=page))
            except JobProviderError as exc:
                source_errors.append(str(exc))

        if not combined and len(source_errors) >= 3:
            raise JobProviderError("; ".join(source_errors))

        # Prefer location-matched postings first; keep global/remote if local matches are scarce
        loc_matched = [p for p in combined if _matches_location(p.get("location", ""), location)]
        final_postings = loc_matched if loc_matched else combined

        result = JobSearchResult(
            provider=self.provider_name,
            total_available=len(final_postings),
            postings=final_postings[: max(results_per_page, 40)],
            page=page,
            results_per_page=results_per_page,
            country=country or "global",
            cached=False,
        )
        self._cache.set(cache_key, result.model_dump(exclude={"cached"}), ttl_seconds=900)
        return result
