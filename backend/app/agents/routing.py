from __future__ import annotations

from typing import List, Union

from langgraph.types import Send

from app.agents.state import MarketScoutState
from app.config import get_settings


def route_after_clarity(state: MarketScoutState) -> str:
    """Route to clarification interrupt if ambiguous, or directly to search planning if clear."""
    if state.get("is_request_clear"):
        return "plan_search"
    return "clarify_request"


def route_after_plan(state: MarketScoutState) -> str:
    """Optionally pause for user approval/editing of the search plan before fetching."""
    settings = get_settings()
    if state.get("require_plan_approval", settings.require_plan_approval):
        return "approve_search_plan"
    return "fetch_job_postings"


def route_after_evaluation(state: MarketScoutState) -> Union[str, List[Send]]:
    """
    Route to search broadening if posting count is insufficient (max 2 retries),
    otherwise route to standard market analysis or parallel LangGraph Send() batches (>200 postings).
    """
    settings = get_settings()
    total = int(state.get("total_postings") or 0)
    attempt = int(state.get("search_attempt") or 0)
    max_retries = int(state.get("max_retries") or settings.max_search_retries)
    plan = state.get("search_plan") or {}
    target = int(plan.get("target_postings") or settings.target_min_postings)
    errors = state.get("errors") or []

    has_auth_error = any(
        "credentials" in e.lower() or "http 401" in e.lower() or "http 403" in e.lower()
        for e in errors
    )

    if total < target and attempt < max_retries and not has_auth_error:
        return "broaden_search"

    postings = list(state.get("deduplicated_postings") or [])
    if len(postings) > settings.batch_analysis_threshold:
        batch_size = max(10, settings.batch_size)
        chunks = [postings[i : i + batch_size] for i in range(0, len(postings), batch_size)]
        return [
            Send(
                "analyze_batch_worker",
                {
                    "batch_id": idx,
                    "batch_postings": chunk,
                    "currency": state.get("currency") or "INR",
                    "salary_period": state.get("salary_period") or "annual",
                },
            )
            for idx, chunk in enumerate(chunks)
        ]

    return "analyse_market"
