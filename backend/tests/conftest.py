from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

# Ensure backend root is on sys.path
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Use isolated test SQLite DB and disable live external LLM calls during deterministic unit/graph tests
os.environ["DATABASE_URL"] = "sqlite:///./test_talent_scout.db"
os.environ["CHECKPOINTER_TYPE"] = "memory"
os.environ["LLM_PROVIDER"] = "gemini"
os.environ["JOB_PROVIDER"] = "free"
os.environ["JOOBLE_API_KEY"] = ""
os.environ["ADZUNA_APP_ID"] = ""
os.environ["ADZUNA_APP_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["GOOGLE_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""


@pytest.fixture(autouse=True)
def clean_test_db():
    from app.config import get_settings
    from app.database.session import Base, engine

    get_settings.cache_clear()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def make_mock_posting(
    idx: int,
    title: str = "Senior React Developer",
    company: str = "Acme Tech",
    location: str = "Bangalore, India",
    salary_min: float | None = 2000000.0,
    salary_max: float | None = 3000000.0,
    salary_currency: str = "INR",
    salary_period: str = "annual",
    created_at: str | None = "2026-12-10T10:00:00Z",
    description: str = "Required: React, TypeScript, Next.js, Node.js, PostgreSQL. Preferred: Docker, AWS.",
    url: str | None = None,
) -> Dict[str, Any]:
    return {
        "posting_id": f"mock-{idx}",
        "external_id": f"ext-{idx}",
        "title": title,
        "normalized_title": title.lower(),
        "company": company,
        "normalized_company": company.lower(),
        "location": location,
        "normalized_location": location.lower(),
        "description": description,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": salary_currency if (salary_min or salary_max) else None,
        "salary_period": salary_period if (salary_min or salary_max) else None,
        "salary_is_predicted": False,
        "created_at": created_at,
        "url": url or f"https://jobs.example.com/posting/{idx}",
        "canonical_url": f"https://jobs.example.com/posting/{idx}",
        "source": "Adzuna (Mock Test)",
        "contract_type": "permanent / full_time",
        "category": "IT Jobs",
    }


def make_mock_postings(count: int) -> List[Dict[str, Any]]:
    companies = ["Razorpay", "Swiggy", "Flipkart", "Atlassian", "CRED", "PhonePe", "Zomato", "Freshworks"]
    return [
        make_mock_posting(
            idx=i,
            title="Senior React Developer" if i % 3 else "Lead Frontend Engineer (React)",
            company=f"{companies[i % len(companies)]}" if i <= len(companies) else f"{companies[i % len(companies)]} Team {i}",
            salary_min=1800000 + (i % 5) * 250000 if i % 4 != 0 else None,
            salary_max=2800000 + (i % 5) * 300000 if i % 4 != 0 else None,
            created_at=f"2026-12-{1 + (i % 12):02d}T09:00:00Z" if i % 7 != 0 else None,
            description=(
                "Required: React, TypeScript, JavaScript, Postgres, REST APIs. "
                "Preferred: Next.js, Node.js, Docker."
                if i % 2 == 0
                else "Must have: ReactJS, TypeScript, Redux, SQL, AWS. Nice to have: Kubernetes."
            ),
        )
        for i in range(1, count + 1)
    ]
