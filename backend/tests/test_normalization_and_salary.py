from __future__ import annotations

from app.services.compensation_service import analyze_compensation
from app.services.confidence_service import compute_overall_confidence
from app.services.skills_service import analyze_skills
from app.utils.normalization import canonicalize_url, normalize_company, normalize_skill_name
from app.utils.salary import compute_percentile, convert_salary
from tests.conftest import make_mock_posting


def test_skill_normalization_merges_variants():
    assert normalize_skill_name("Postgres") == "PostgreSQL"
    assert normalize_skill_name("PostgreSQL") == "PostgreSQL"
    assert normalize_skill_name("ReactJS") == "React"
    assert normalize_skill_name("NodeJS") == "Node.js"
    assert normalize_skill_name("k8s") == "Kubernetes"


def test_company_and_url_normalization():
    assert normalize_company("Acme Technologies Pvt. Ltd.") == "acme technologies"
    assert canonicalize_url("https://Example.COM/jobs/123/?utm_source=x&ref=abc") == "https://example.com/jobs/123"


def test_salary_conversion_mixed_periods_and_currencies():
    # Hourly USD -> Annual USD (50 * 2080 = 104,000)
    annual_from_hourly, notes = convert_salary(50.0, "USD", "hourly", "USD", "annual")
    assert annual_from_hourly == 104000.0
    assert any("hourly" in n.lower() for n in notes)

    # Monthly INR -> Annual INR (100,000 * 12 = 1,200,000)
    annual_from_monthly, _ = convert_salary(100000.0, "INR", "monthly", "INR", "annual")
    assert annual_from_monthly == 1200000.0

    # Daily USD -> Annual USD (500 * 260 = 130,000)
    annual_from_daily, _ = convert_salary(500.0, "USD", "daily", "USD", "annual")
    assert annual_from_daily == 130000.0

    # Invalid / zero excluded
    invalid_val, _ = convert_salary(0.0, "USD", "annual", "USD", "annual")
    assert invalid_val is None


def test_percentile_calculations_and_mixed_scale_compensation():
    vals = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert compute_percentile(vals, 25.0) == 20.0
    assert compute_percentile(vals, 50.0) == 30.0
    assert compute_percentile(vals, 75.0) == 40.0

    postings = [
        make_mock_posting(1, salary_min=50.0, salary_max=60.0, salary_currency="USD", salary_period="hourly"),
        make_mock_posting(2, salary_min=100000.0, salary_max=120000.0, salary_currency="USD", salary_period="annual"),
        make_mock_posting(3, salary_min=None, salary_max=None),
    ]
    comp, enriched = analyze_compensation(postings, target_currency="USD", target_period="annual")
    assert comp.sample_size == 2
    assert comp.salary_disclosure_percentage == 66.7
    assert comp.minimum_salary == 110000.0
    assert comp.maximum_salary == 114400.0
    assert enriched[2]["normalized_salary_mid"] is None


def test_skills_counted_once_per_posting_and_classified():
    postings = [
        make_mock_posting(
            1,
            description="Required: React, ReactJS, Postgres, PostgreSQL. Preferred: Docker.",
        ),
        make_mock_posting(
            2,
            description="Must have: React, TypeScript. Nice to have: Docker.",
        ),
    ]
    skills, _ = analyze_skills(postings)
    by_name = {s.skill: s for s in skills.top_skills}
    assert by_name["React"].posting_count == 2
    assert by_name["React"].percentage == 100.0
    assert by_name["React"].classification == "Required"
    assert by_name["PostgreSQL"].posting_count == 1
    assert by_name["Docker"].classification == "Preferred"


def test_confidence_scoring_rubric():
    high, breakdown_high = compute_overall_confidence(
        total_postings=30,
        unique_employers=12,
        salary_sample_size=15,
        disclosure_pct=50.0,
        dated_postings=28,
        postings_with_skills=28,
    )
    assert high == "HIGH"
    assert breakdown_high["numeric_score"] >= 7

    low, _ = compute_overall_confidence(
        total_postings=3,
        unique_employers=2,
        salary_sample_size=0,
        disclosure_pct=0.0,
        dated_postings=1,
        postings_with_skills=2,
    )
    assert low == "LOW"
