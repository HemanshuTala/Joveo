from __future__ import annotations

import httpx
import pytest

from app.services.adzuna_service import AdzunaJobProvider, normalize_adzuna_record
from app.services.deduplication_service import deduplicate_and_filter_postings
from app.services.job_provider import (
    JobProviderAuthError,
    JobProviderRateLimitError,
    JobProviderTimeoutError,
)
from tests.conftest import make_mock_posting


def test_adzuna_record_normalization_and_malformed_handling():
    raw = {
        "id": "999111",
        "title": "  Senior   React Developer  ",
        "description": "Looking for React and TypeScript. 2000000 per year.",
        "company": {"display_name": "Razorpay"},
        "location": {"display_name": "Bangalore, Karnataka"},
        "salary_min": 2000000,
        "salary_max": 3000000,
        "salary_is_predicted": "0",
        "created": "2026-12-10T08:00:00Z",
        "redirect_url": "https://adzuna.in/land/ad/999111?utm_source=api",
    }
    norm = normalize_adzuna_record(raw, country="in")
    assert norm is not None
    assert norm["title"] == "Senior React Developer"
    assert norm["company"] == "Razorpay"
    assert norm["salary_currency"] == "INR"
    assert norm["canonical_url"] == "https://adzuna.in/land/ad/999111"

    # Malformed record without title returns None gracefully
    assert normalize_adzuna_record({"id": "bad"}, country="in") is None


def test_adzuna_provider_handles_success_empty_auth_ratelimit_timeout():
    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "count": 1,
                "results": [
                    {
                        "id": "101",
                        "title": "React Developer",
                        "company": {"display_name": "Flipkart"},
                        "location": {"display_name": "Bangalore"},
                        "description": "React and TypeScript",
                        "redirect_url": "https://example.com/101",
                    }
                ],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(ok_handler))
    provider = AdzunaJobProvider(app_id="test-id", app_key="test-key", http_client=client)
    res = provider.search_jobs(query="React Developer", location="Bangalore, India")
    assert res.total_available == 1
    assert len(res.postings) == 1

    # 401 Auth Error
    client_401 = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "bad"})))
    p_401 = AdzunaJobProvider(app_id="bad", app_key="bad", http_client=client_401)
    with pytest.raises(JobProviderAuthError):
        p_401.search_jobs(query="UniqueAuthQuery", location="Bangalore")

    # 429 Rate Limit
    client_429 = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429)))
    p_429 = AdzunaJobProvider(app_id="id", app_key="key", http_client=client_429)
    with pytest.raises(JobProviderRateLimitError):
        p_429.search_jobs(query="UniqueRateLimitQuery", location="Bangalore")

    # Timeout
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client_to = httpx.Client(transport=httpx.MockTransport(timeout_handler))
    p_to = AdzunaJobProvider(app_id="id", app_key="key", http_client=client_to)
    with pytest.raises(JobProviderTimeoutError):
        p_to.search_jobs(query="UniqueTimeoutQuery", location="Bangalore")

    # Empty response
    client_empty = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"count": 0, "results": []})))
    p_empty = AdzunaJobProvider(app_id="id", app_key="key", http_client=client_empty)
    empty_res = p_empty.search_jobs(query="UniqueEmptyQuery", location="Bangalore")
    assert empty_res.postings == []


def test_deduplication_preserves_different_roles_at_same_company():
    p1 = make_mock_posting(1, title="Senior React Developer", company="Swiggy", url="https://jobs.ex/1")
    # Exact duplicate by URL (with tracking query)
    p2 = make_mock_posting(2, title="Senior React Developer", company="Swiggy", url="https://jobs.ex/1?utm_source=feed")
    p2["external_id"] = "ext-999"
    # Duplicate by composite company+title+location
    p3 = make_mock_posting(3, title="Sr. React Developer", company="Swiggy Pvt Ltd", url="https://jobs.ex/different")
    # Genuinely different role at same company -> MUST be preserved!
    p4 = make_mock_posting(
        4,
        title="Staff Backend React Platform Architect",
        company="Swiggy",
        url="https://jobs.ex/4",
        description="Build distributed microservices, Kubernetes infrastructure, and React SSR platforms.",
    )
    # Clearly irrelevant role -> filtered
    p5 = make_mock_posting(
        5,
        title="Warehouse Logistics Coordinator",
        company="LogisticsCo",
        url="https://jobs.ex/5",
        description="Manage inventory pallets and freight shipping schedules.",
    )

    unique, stats = deduplicate_and_filter_postings(
        [p1, p2, p3, p4, p5],
        target_role="Senior React Developer",
        target_skills=["React", "TypeScript"],
    )
    assert stats["total_fetched"] == 5
    assert stats["duplicates_removed"] == 2
    assert stats["irrelevant_filtered"] == 1
    assert len(unique) == 2
    assert {u["posting_id"] for u in unique} == {"mock-1", "mock-4"}
