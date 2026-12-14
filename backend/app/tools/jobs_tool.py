from __future__ import annotations

from typing import Any, Dict, Optional

from langchain_core.tools import tool

from app.services.adzuna_service import get_job_provider


@tool
def search_jobs(
    query: str,
    location: Optional[str] = None,
    page: int = 1,
    results_per_page: int = 25,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    """Search live job postings from the Adzuna Jobs API.

    Args:
        query: Role title and key technical keywords (e.g. 'Senior React Developer').
        location: Target city or region (e.g. 'Bangalore, India' or 'Austin, US').
        page: 1-indexed pagination page number.
        results_per_page: Number of postings per page (1-50).
        date_from: Optional ISO date string (YYYY-MM-DD) for minimum posting age filter.
        date_to: Optional ISO date string (YYYY-MM-DD).
        country: Optional 2-letter Adzuna country code (e.g. 'in', 'us', 'gb').
    """
    provider = get_job_provider()
    result = provider.search_jobs(
        query=query,
        location=location,
        page=page,
        results_per_page=results_per_page,
        date_from=date_from,
        date_to=date_to,
        country=country,
    )
    return result.model_dump()
