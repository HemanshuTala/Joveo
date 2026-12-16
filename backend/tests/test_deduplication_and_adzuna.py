from __future__ import annotations

import httpx
import pytest

from app.services.adzuna_service import (
    AdzunaJobProvider,
    SmartMultiJobsProvider,
    get_job_provider,
    normalize_adzuna_record,
)
from app.services.deduplication_service import deduplicate_and_filter_postings
from app.services.free_jobs_service import FreePublicJobsProvider, parse_salary_string
from app.services.jooble_service import JoobleJobProvider, normalize_jooble_record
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


def test_free_public_jobs_provider_and_salary_parser(monkeypatch):
    # Salary string parsing edge cases
    assert parse_salary_string("$35,3k- $52k") == (35300.0, 52000.0, "USD", "annual")
    assert parse_salary_string("€60k - €80k") == (60000.0, 80000.0, "EUR", "annual")
    assert parse_salary_string("$50/hr") == (50.0, 50.0, "USD", "hourly")
    assert parse_salary_string("12 - 18 LPA") == (1200000.0, 1800000.0, "INR", "annual")
    assert parse_salary_string("") == (None, None, None, None)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "remotive.com" in url:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 10,
                            "title": "Senior React Engineer",
                            "company_name": "RemoteCo",
                            "candidate_required_location": "Worldwide",
                            "salary": "$120k - $150k",
                            "tags": ["React", "TypeScript"],
                            "publication_date": "2026-12-10T10:00:00",
                            "url": "https://remotive.com/remote-jobs/10",
                            "description": "<p>Build React apps</p>",
                        }
                    ]
                },
            )
        if "jobicy.com" in url:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 20,
                            "jobTitle": "Frontend React Developer",
                            "companyName": "JobicyCo",
                            "jobGeo": "Anywhere",
                            "annualSalaryMin": 110000,
                            "annualSalaryMax": 140000,
                            "salaryCurrency": "USD",
                            "pubDate": "2026-12-11T10:00:00+00:00",
                            "url": "https://jobicy.com/jobs/20",
                            "jobDescription": "<p>React and Next.js</p>",
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "slug": "react-dev-30",
                        "title": "React Developer",
                        "company_name": "ArbeitCo",
                        "location": "Berlin",
                        "remote": True,
                        "tags": ["React", "Node.js"],
                        "created_at": 1765400000,
                        "url": "https://www.arbeitnow.com/jobs/30",
                        "description": "<p>TypeScript and React</p>",
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = FreePublicJobsProvider(http_client=client)
    res = provider.search_jobs(query="React Developer", location="Remote")
    assert len(res.postings) == 3
    sources = {p["source"] for p in res.postings}
    assert sources == {"Remotive", "Jobicy", "Arbeitnow"}

    # Auto provider selects FreePublicJobsProvider when Adzuna keys are unset
    from app.config import get_settings

    monkeypatch.setenv("JOB_PROVIDER", "auto")
    monkeypatch.setenv("JOOBLE_API_KEY", "")
    monkeypatch.setenv("ADZUNA_APP_ID", "")
    monkeypatch.setenv("ADZUNA_APP_KEY", "")
    get_settings.cache_clear()
    try:
        assert isinstance(get_job_provider(), FreePublicJobsProvider)
    finally:
        get_settings.cache_clear()


def test_jooble_provider_normalization_and_selection(monkeypatch):
    raw = {
        "id": 123456,
        "title": "<b>Senior</b> React Developer",
        "company": "Acme India",
        "location": "Bangalore, India",
        "snippet": "&nbsp;Looking for <b>React</b> &amp; TypeScript.",
        "salary": "INR 25L - 35L",
        "source": "naukri.com",
        "type": "Full-time",
        "link": "https://jooble.org/jdp/123456?utm_source=api",
        "updated": "2026-12-10T09:00:00",
    }
    norm = normalize_jooble_record(raw)
    assert norm is not None
    assert norm["title"] == "Senior React Developer"
    assert norm["salary_min"] == 2500000.0
    assert norm["salary_max"] == 3500000.0
    assert norm["salary_currency"] == "INR"
    assert norm["source"] == "Jooble (naukri.com)"
    assert norm["canonical_url"] == "https://jooble.org/jdp/123456"

    def jooble_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"totalCount": 1, "jobs": [raw]})

    client = httpx.Client(transport=httpx.MockTransport(jooble_handler))
    jp = JoobleJobProvider(api_key="test-jooble-key", http_client=client)
    res = jp.search_jobs(query="Senior React Developer", location="Bangalore", country="in")
    assert res.total_available == 1
    assert len(res.postings) == 1

    # Auth error
    client_403 = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    jp_bad = JoobleJobProvider(api_key="bad-key", http_client=client_403)
    with pytest.raises(JobProviderAuthError):
        jp_bad.search_jobs(query="UniqueJoobleAuthQuery", location="India")

    # Auto selection chooses SmartMultiJobsProvider when JOOBLE_API_KEY is set and Adzuna is unset
    from app.config import get_settings

    monkeypatch.setenv("JOB_PROVIDER", "auto")
    monkeypatch.setenv("JOOBLE_API_KEY", "dummy-jooble-key")
    monkeypatch.setenv("ADZUNA_APP_ID", "")
    monkeypatch.setenv("ADZUNA_APP_KEY", "")
    get_settings.cache_clear()
    try:
        assert isinstance(get_job_provider(), SmartMultiJobsProvider)
        monkeypatch.setenv("JOB_PROVIDER", "jooble")
        get_settings.cache_clear()
        assert isinstance(get_job_provider(), JoobleJobProvider)
    finally:
        get_settings.cache_clear()
