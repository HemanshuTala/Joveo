from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class JobProviderError(Exception):
    """Base error for external jobs API failures."""


class JobProviderAuthError(JobProviderError):
    """Raised when API credentials are missing or rejected."""


class JobProviderRateLimitError(JobProviderError):
    """Raised when the provider throttles or rate-limits requests."""


class JobProviderTimeoutError(JobProviderError):
    """Raised when the provider request times out."""


class JobSearchResult(BaseModel):
    """Standardized response returned by any JobProvider implementation."""

    provider: str
    total_available: int = 0
    postings: List[Dict[str, Any]] = Field(default_factory=list)
    page: int = 1
    results_per_page: int = 25
    country: str = "in"
    cached: bool = False


class JobProvider(ABC):
    """Replaceable adapter interface for job data providers."""

    provider_name: str = "base"

    @abstractmethod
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
        """Fetch and normalize job postings from the backing provider."""
        raise NotImplementedError
