from __future__ import annotations

import logging
from typing import Any, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore

from app.agents.nodes import (
    analyse_market,
    analyze_batch_worker,
    approve_search_plan,
    broaden_search,
    check_request_clarity,
    clarify_request,
    deduplicate_postings,
    evaluate_posting_count,
    fetch_job_postings,
    finalize_report,
    generate_market_brief,
    intake_request,
    merge_analysis,
    plan_search,
    validate_output,
)
from app.agents.routing import (
    route_after_clarity,
    route_after_evaluation,
    route_after_plan,
)
from app.agents.state import MarketScoutState
from app.config import get_settings

logger = logging.getLogger(__name__)

_checkpointer_instance: Optional[Any] = None
_checkpointer_backend_name: str = "memory"
_store_instance: Optional[InMemoryStore] = None
_compiled_graph: Optional[Any] = None


def build_checkpointer() -> Any:
    """Create the configured LangGraph checkpointer (SqliteSaver durable default, MemorySaver, or Postgres)."""
    global _checkpointer_instance, _checkpointer_backend_name
    if _checkpointer_instance is not None:
        return _checkpointer_instance

    settings = get_settings()
    ctype = settings.checkpointer_type.lower()

    if ctype == "postgres" and settings.checkpointer_postgres_uri:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver  # type: ignore

            cm = PostgresSaver.from_conn_string(settings.checkpointer_postgres_uri)
            saver = cm.__enter__()
            saver.setup()
            _checkpointer_instance = saver
            _checkpointer_backend_name = "postgres"
            return _checkpointer_instance
        except Exception as exc:
            logger.warning("PostgresSaver unavailable (%s); falling back.", exc)

    if ctype in {"sqlite", "postgres"}:
        try:
            import sqlite3
            from langgraph.checkpoint.sqlite import SqliteSaver

            conn = sqlite3.connect(settings.checkpointer_sqlite_path, check_same_thread=False)
            saver = SqliteSaver(conn)
            saver.setup()
            _checkpointer_instance = saver
            _checkpointer_backend_name = "sqlite"
            return _checkpointer_instance
        except Exception as exc:
            logger.warning("SqliteSaver unavailable (%s); falling back to MemorySaver.", exc)

    _checkpointer_instance = MemorySaver()
    _checkpointer_backend_name = "memory"
    return _checkpointer_instance


def get_checkpointer_backend_name() -> str:
    build_checkpointer()
    return _checkpointer_backend_name


def get_graph_store() -> InMemoryStore:
    """LangGraph Store for long-term user preferences across runs."""
    global _store_instance
    if _store_instance is None:
        _store_instance = InMemoryStore()
    return _store_instance


def build_market_scout_graph(checkpointer: Optional[Any] = None, store: Optional[Any] = None):
    """
    Build and compile the explicit Talent Market Scout LangGraph StateGraph.
    """
    builder = StateGraph(MarketScoutState)

    # Register all 14+ explicit nodes
    builder.add_node("intake_request", intake_request)
    builder.add_node("check_request_clarity", check_request_clarity)
    builder.add_node("clarify_request", clarify_request)
    builder.add_node("plan_search", plan_search)
    builder.add_node("approve_search_plan", approve_search_plan)
    builder.add_node("fetch_job_postings", fetch_job_postings)
    builder.add_node("deduplicate_postings", deduplicate_postings)
    builder.add_node("evaluate_posting_count", evaluate_posting_count)
    builder.add_node("broaden_search", broaden_search)
    builder.add_node("analyse_market", analyse_market)
    builder.add_node("analyze_batch_worker", analyze_batch_worker)
    builder.add_node("merge_analysis", merge_analysis)
    builder.add_node("generate_market_brief", generate_market_brief)
    builder.add_node("validate_output", validate_output)
    builder.add_node("finalize_report", finalize_report)

    # Edges & Conditional Routing
    builder.add_edge(START, "intake_request")
    builder.add_edge("intake_request", "check_request_clarity")

    builder.add_conditional_edges(
        "check_request_clarity",
        route_after_clarity,
        {
            "clarify_request": "clarify_request",
            "plan_search": "plan_search",
        },
    )

    # After clarification resume, re-evaluate clarity to handle partial/vague/invalid answers
    builder.add_edge("clarify_request", "check_request_clarity")

    builder.add_conditional_edges(
        "plan_search",
        route_after_plan,
        {
            "approve_search_plan": "approve_search_plan",
            "fetch_job_postings": "fetch_job_postings",
        },
    )
    builder.add_edge("approve_search_plan", "fetch_job_postings")

    builder.add_edge("fetch_job_postings", "deduplicate_postings")
    builder.add_edge("deduplicate_postings", "evaluate_posting_count")

    builder.add_conditional_edges(
        "evaluate_posting_count",
        route_after_evaluation,
        ["broaden_search", "analyse_market", "analyze_batch_worker"],
    )
    builder.add_edge("broaden_search", "fetch_job_postings")

    builder.add_edge("analyse_market", "merge_analysis")
    builder.add_edge("analyze_batch_worker", "merge_analysis")

    builder.add_edge("merge_analysis", "generate_market_brief")
    builder.add_edge("generate_market_brief", "validate_output")
    builder.add_edge("validate_output", "finalize_report")
    builder.add_edge("finalize_report", END)

    active_checkpointer = checkpointer if checkpointer is not None else build_checkpointer()
    active_store = store if store is not None else get_graph_store()
    return builder.compile(checkpointer=active_checkpointer, store=active_store)


def get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_market_scout_graph()
    return _compiled_graph
