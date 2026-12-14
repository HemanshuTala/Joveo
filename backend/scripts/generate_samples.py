"""Generate sample runs in samples/clear_request and samples/ambiguous_request.

Usage:
    python scripts/generate_samples.py          # offline fixture mode (no Adzuna key needed)
    python scripts/generate_samples.py --live   # live Adzuna API + configured LLM
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agents import nodes as agent_nodes
from app.agents.graph import build_market_scout_graph


def _sample_postings_data_analyst() -> List[Dict[str, Any]]:
    companies = [
        "Flipkart", "Swiggy", "Razorpay", "Target India", "Walmart Global Tech",
        "PhonePe", "CRED", "Meesho", "Myntra", "Zomato",
        "JPMorgan Chase", "Goldman Sachs", "Amazon", "Uber", "Freshworks", "Paytm",
    ]
    rows: List[Dict[str, Any]] = []
    for i, comp in enumerate(companies, start=1):
        rows.append({
            "posting_id": f"sample-da-{i}",
            "external_id": f"ext-da-{i}",
            "title": "Data Analyst" if i % 3 else "Senior Business Data Analyst",
            "normalized_title": "data analyst" if i % 3 else "senior business data analyst",
            "company": comp,
            "normalized_company": comp.lower(),
            "location": "Bangalore, Karnataka",
            "normalized_location": "bangalore karnataka",
            "description": (
                "Required: SQL, Python, Tableau, Excel, PostgreSQL, Data Modeling. "
                "Preferred: Power BI, dbt, Snowflake, AWS."
                if i % 2 == 0
                else "Must have: SQL, Python, Looker, Statistics, A/B Testing. Nice to have: Airflow, GCP."
            ),
            "salary_min": 900000 + (i % 6) * 150000 if i % 3 != 0 else None,
            "salary_max": 1500000 + (i % 6) * 200000 if i % 3 != 0 else None,
            "salary_currency": "INR" if i % 3 != 0 else None,
            "salary_period": "annual" if i % 3 != 0 else None,
            "salary_is_predicted": False,
            "created_at": f"2026-12-{1 + (i % 12):02d}T09:30:00Z",
            "url": f"https://example.com/jobs/sample-da-{i}",
            "canonical_url": f"https://example.com/jobs/sample-da-{i}",
            "source": "Adzuna (Offline Sample Fixture)",
            "contract_type": "permanent / full_time",
            "category": "IT & Analytics Jobs",
        })
    return rows


def _sample_postings_backend_austin() -> List[Dict[str, Any]]:
    companies = [
        "Indeed", "Oracle", "Atlassian", "Visa", "CrowdStrike", "Dell Technologies",
        "IBM", "Toast", "Shopify", "Stripe", "Cloudflare", "Datadog",
        "DoorDash", "HubSpot", "Twilio", "Snowflake",
    ]
    rows: List[Dict[str, Any]] = []
    for i, comp in enumerate(companies, start=1):
        rows.append({
            "posting_id": f"sample-tx-{i}",
            "external_id": f"ext-tx-{i}",
            "title": "Senior Backend Software Engineer" if i % 2 else "Staff Software Engineer (Platform)",
            "normalized_title": "senior backend software engineer",
            "company": comp,
            "normalized_company": comp.lower(),
            "location": "Austin, Texas",
            "normalized_location": "austin texas",
            "description": (
                "Required: Python, Go, PostgreSQL, AWS, Docker, Kubernetes, Microservices. "
                "Preferred: Apache Kafka, Terraform, CI/CD."
                if i % 2 == 0
                else "Must have: Java, Spring Boot, SQL, AWS, Distributed Systems, REST APIs. Nice to have: Redis, Docker."
            ),
            "salary_min": 145000 + (i % 5) * 12000 if i % 4 != 0 else None,
            "salary_max": 185000 + (i % 5) * 15000 if i % 4 != 0 else None,
            "salary_currency": "USD" if i % 4 != 0 else None,
            "salary_period": "annual" if i % 4 != 0 else None,
            "salary_is_predicted": False,
            "created_at": f"2026-12-{1 + (i % 12):02d}T14:00:00Z",
            "url": f"https://example.com/jobs/sample-tx-{i}",
            "canonical_url": f"https://example.com/jobs/sample-tx-{i}",
            "source": "Adzuna (Offline Sample Fixture)",
            "contract_type": "permanent / full_time",
            "category": "Engineering Jobs",
        })
    return rows


def main(live: bool) -> None:
    samples_dir = REPO_ROOT / "samples"
    clear_dir = samples_dir / "clear_request"
    ambig_dir = samples_dir / "ambiguous_request"
    clear_dir.mkdir(parents=True, exist_ok=True)
    ambig_dir.mkdir(parents=True, exist_ok=True)

    original_tool = agent_nodes.search_jobs

    try:
        # 1. Clear request: "Data Analyst, Bangalore"
        if not live:
            da_posts = _sample_postings_data_analyst()
            agent_nodes.search_jobs = type(
                "MockTool",
                (),
                {"invoke": staticmethod(lambda _args: {"provider": "Adzuna", "total_available": len(da_posts), "postings": da_posts})},
            )()

        graph = build_market_scout_graph(checkpointer=MemorySaver())
        clear_cfg = {"configurable": {"thread_id": "sample_clear_da_blr"}}
        clear_res = graph.invoke(
            {
                "request_id": "sample-clear-001",
                "thread_id": "sample_clear_da_blr",
                "raw_request": {
                    "job_title": "Data Analyst",
                    "location": "Bangalore, India",
                    "min_experience": 2,
                    "max_experience": 4,
                    "work_mode": "Hybrid",
                    "currency": "INR",
                    "additional_requirements": "SQL, Python, Tableau",
                },
                "require_plan_approval": False,
            },
            config=clear_cfg,
        )
        (clear_dir / "questions.json").write_text(
            json.dumps(clear_res.get("clarification_questions") or [], indent=2),
            encoding="utf-8",
        )
        (clear_dir / "brief.json").write_text(
            json.dumps(clear_res["market_brief"], indent=2),
            encoding="utf-8",
        )
        (clear_dir / "brief.md").write_text(
            clear_res["markdown_report"],
            encoding="utf-8",
        )

        # 2. Ambiguous request: "Engineer, Texas"
        if not live:
            tx_posts = _sample_postings_backend_austin()
            agent_nodes.search_jobs = type(
                "MockTool",
                (),
                {"invoke": staticmethod(lambda _args: {"provider": "Adzuna", "total_available": len(tx_posts), "postings": tx_posts})},
            )()

        ambig_cfg = {"configurable": {"thread_id": "sample_ambig_eng_tx"}}
        graph.invoke(
            {
                "request_id": "sample-ambig-001",
                "thread_id": "sample_ambig_eng_tx",
                "raw_request": {
                    "job_title": "Engineer",
                    "location": "Texas",
                    "currency": "USD",
                },
                "require_plan_approval": False,
            },
            config=ambig_cfg,
        )
        snap = graph.get_state(ambig_cfg)
        questions_asked = snap.values.get("clarification_questions") or []
        (ambig_dir / "questions.json").write_text(
            json.dumps(
                {
                    "initial_request": {"job_title": "Engineer", "location": "Texas"},
                    "questions_asked": questions_asked,
                    "answers_submitted": {
                        "q_role": "Senior Backend Software Engineer",
                        "q_location": "Austin, Texas",
                        "q_experience": "Senior (5-8 years)",
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        ambig_final = graph.invoke(
            Command(
                resume={
                    "answers": {
                        "q_role": "Senior Backend Software Engineer",
                        "q_location": "Austin, Texas",
                        "q_experience": "Senior (5-8 years)",
                    }
                }
            ),
            config=ambig_cfg,
        )
        (ambig_dir / "brief.json").write_text(
            json.dumps(ambig_final["market_brief"], indent=2),
            encoding="utf-8",
        )
        (ambig_dir / "brief.md").write_text(
            ambig_final["markdown_report"],
            encoding="utf-8",
        )
        print("Generated sample runs in samples/clear_request and samples/ambiguous_request")
    finally:
        agent_nodes.search_jobs = original_tool


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Use live Adzuna API instead of offline fixtures")
    args = parser.parse_args()
    main(live=args.live)
