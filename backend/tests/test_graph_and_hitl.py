from __future__ import annotations

from typing import Any, Dict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agents.graph import build_market_scout_graph
from app.agents.prompts import IntakeExtraction
from app.schemas.market_brief import MarketBrief
from app.services.job_provider import JobProviderAuthError
from app.services.llm_service import invoke_structured_with_retry
from tests.conftest import make_mock_posting, make_mock_postings


def _is_interrupted(graph, config: Dict[str, Any]) -> bool:
    snap = graph.get_state(config)
    return any(bool(getattr(t, "interrupts", ())) for t in (snap.tasks or ()))


def test_clear_request_runs_without_interrupt(monkeypatch):
    mock_posts = make_mock_postings(18)

    def fake_search_invoke(args: Dict[str, Any]):
        return {
            "provider": "Adzuna",
            "total_available": len(mock_posts),
            "postings": mock_posts,
            "page": 1,
            "results_per_page": 25,
            "country": "in",
        }

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(fake_search_invoke)})())

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thr_clear_1"}}
    result = graph.invoke(
        {
            "request_id": "req-clear",
            "thread_id": "thr_clear_1",
            "raw_request": {
                "job_title": "Senior React Developer",
                "location": "Bangalore, India",
                "min_experience": 3,
                "max_experience": 5,
                "work_mode": "Hybrid",
                "currency": "INR",
                "additional_requirements": "React, TypeScript, Next.js",
            },
            "require_plan_approval": False,
        },
        config=config,
    )

    assert not _is_interrupted(graph, config)
    assert result["execution_status"] == "completed"
    assert result["is_request_clear"] is True
    assert result["search_attempt"] == 0
    assert result["total_postings"] == 18
    brief = MarketBrief.model_validate(result["market_brief"])
    assert brief.hiring_outlook in {"Favourable", "Competitive", "Hard to fill"}
    assert str(brief.demand.total_postings) in result["markdown_report"]


def test_ambiguous_request_triggers_hitl_and_resumes_same_thread(monkeypatch):
    mock_posts = make_mock_postings(16)

    def fake_search_invoke(args: Dict[str, Any]):
        return {
            "provider": "Adzuna",
            "total_available": len(mock_posts),
            "postings": mock_posts,
            "page": 1,
            "results_per_page": 25,
            "country": "in",
        }

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(fake_search_invoke)})())

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    thread_id = "thr_ambig_1"
    config = {"configurable": {"thread_id": thread_id}}

    # First invoke should pause at clarify_request interrupt()
    graph.invoke(
        {
            "request_id": "req-ambig",
            "thread_id": thread_id,
            "raw_request": {"prompt": "Hire a senior developer"},
            "require_plan_approval": False,
        },
        config=config,
    )
    assert _is_interrupted(graph, config)
    snapshot = graph.get_state(config)
    assert snapshot.values["is_request_clear"] is False
    assert len(snapshot.values["clarification_questions"]) >= 2

    # Vague/invalid answer for role should trigger re-clarification
    graph.invoke(
        Command(resume={"answers": {"q_role": "idk", "q_location": "Bangalore, India"}}),
        config=config,
    )
    assert _is_interrupted(graph, config)

    # Valid answer resumes same thread and completes
    final = graph.invoke(
        Command(resume={"answers": {"q_role": "Senior React Developer", "q_experience": "3-5 years"}}),
        config=config,
    )
    assert not _is_interrupted(graph, config)
    assert final["execution_status"] == "completed"
    assert final["role"] == "Senior React Developer"
    assert final["location"] == "Bangalore, India"
    assert final["total_postings"] == 16


def test_ambiguous_region_engineer_texas_triggers_clarification(monkeypatch):
    mock_posts = make_mock_postings(16)
    monkeypatch.setattr(
        "app.agents.nodes.search_jobs",
        type("T", (), {"invoke": staticmethod(lambda args: {"postings": mock_posts, "total_available": 16})})(),
    )
    graph = build_market_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thr_texas"}}
    graph.invoke(
        {
            "request_id": "req-tx",
            "thread_id": "thr_texas",
            "raw_request": {"job_title": "Engineer", "location": "Texas"},
            "require_plan_approval": False,
        },
        config=config,
    )
    assert _is_interrupted(graph, config)
    qs = graph.get_state(config).values["clarification_questions"]
    fields = {q["field"] for q in qs}
    assert "role" in fields
    assert "location" in fields


def test_optional_search_plan_approval_and_edit(monkeypatch):
    mock_posts = make_mock_postings(16)
    seen_queries = []

    def fake_search_invoke(args: Dict[str, Any]):
        seen_queries.append(args["query"])
        return {"postings": mock_posts, "total_available": 16}

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(fake_search_invoke)})())

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thr_plan_edit"}}
    graph.invoke(
        {
            "request_id": "req-plan",
            "thread_id": "thr_plan_edit",
            "raw_request": {
                "job_title": "Senior React Developer",
                "location": "Bangalore, India",
                "min_experience": 3,
            },
            "require_plan_approval": True,
        },
        config=config,
    )
    assert _is_interrupted(graph, config)
    snap = graph.get_state(config)
    assert snap.tasks[0].interrupts[0].value["type"] == "plan_approval"

    final = graph.invoke(
        Command(
            resume={
                "approved": True,
                "edited_search_plan": {"primary_queries": ["Principal React Engineer"]},
            }
        ),
        config=config,
    )
    assert final["execution_status"] == "completed"
    assert "Principal React Engineer" in seen_queries


def test_broadening_stops_at_max_two_retries(monkeypatch):
    few_posts = make_mock_postings(3)

    def fake_search_invoke(args: Dict[str, Any]):
        return {
            "provider": "Adzuna",
            "total_available": len(few_posts),
            "postings": few_posts,
            "page": 1,
            "results_per_page": 25,
            "country": "in",
        }

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(fake_search_invoke)})())

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    res = graph.invoke(
        {
            "request_id": "req-niche",
            "thread_id": "thr_niche_1",
            "raw_request": {
                "job_title": "Senior React Developer",
                "location": "Bangalore, India",
                "min_experience": 4,
            },
            "require_plan_approval": False,
        },
        config={"configurable": {"thread_id": "thr_niche_1"}},
    )
    assert res["execution_status"] == "completed"
    assert res["search_attempt"] == 2
    assert len(res["search_attempts_history"]) == 3
    assert any("limited sample size" in w.lower() for w in res["warnings"])


def test_large_dataset_over_200_uses_parallel_send_batches(monkeypatch):
    large_posts = make_mock_postings(230)

    def fake_search_invoke(args: Dict[str, Any]):
        return {
            "provider": "Adzuna",
            "total_available": len(large_posts),
            "postings": large_posts,
            "page": 1,
            "results_per_page": 50,
            "country": "in",
        }

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(fake_search_invoke)})())

    graph = build_market_scout_graph(checkpointer=MemorySaver())
    res = graph.invoke(
        {
            "request_id": "req-large",
            "thread_id": "thr_large_1",
            "raw_request": {
                "job_title": "Senior React Developer",
                "location": "Bangalore, India",
                "min_experience": 3,
            },
            "require_plan_approval": False,
        },
        config={"configurable": {"thread_id": "thr_large_1"}},
    )
    assert res["execution_status"] == "completed"
    assert res["batch_processing_used"] is True
    assert res["total_postings"] == 230
    brief = MarketBrief.model_validate(res["market_brief"])
    assert brief.demand.total_postings == 230
    assert brief.run_notes.batch_processing_used is True
    assert brief.run_notes.batches_processed == 5


def test_zero_salary_and_auth_error_graceful_handling(monkeypatch):
    # Case 1: Zero salaries disclosed across all postings
    no_sal_posts = [
        make_mock_posting(i, company=f"Co{i}", salary_min=None, salary_max=None)
        for i in range(1, 17)
    ]
    monkeypatch.setattr(
        "app.agents.nodes.search_jobs",
        type("T", (), {"invoke": staticmethod(lambda args: {"postings": no_sal_posts, "total_available": 16})})(),
    )
    graph = build_market_scout_graph(checkpointer=MemorySaver())
    res = graph.invoke(
        {
            "request_id": "req-nosal",
            "thread_id": "thr_nosal",
            "raw_request": {"job_title": "Senior React Developer", "location": "Bangalore, India", "min_experience": 3},
            "require_plan_approval": False,
        },
        config={"configurable": {"thread_id": "thr_nosal"}},
    )
    brief = MarketBrief.model_validate(res["market_brief"])
    assert brief.compensation.sample_size == 0
    assert brief.compensation.median_salary is None
    assert brief.compensation.salary_disclosure_percentage == 0.0

    # Case 2: Auth error from Adzuna -> completes cleanly with error disclosed rather than crashing
    def raise_auth(args: Dict[str, Any]):
        raise JobProviderAuthError("Invalid Adzuna credentials")

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(raise_auth)})())
    res_err = graph.invoke(
        {
            "request_id": "req-autherr",
            "thread_id": "thr_autherr",
            "raw_request": {"job_title": "Senior React Developer", "location": "Bangalore, India", "min_experience": 3},
            "require_plan_approval": False,
        },
        config={"configurable": {"thread_id": "thr_autherr"}},
    )
    assert res_err["execution_status"] == "completed"
    assert any("Invalid Adzuna credentials" in e for e in res_err["errors"])


def test_llm_malformed_output_retry_and_fallback(monkeypatch):
    class BrokenStructured:
        def invoke(self, _msgs):
            raise ValueError("Malformed JSON from model")

    class BrokenLLM:
        def with_structured_output(self, _schema):
            return BrokenStructured()

    monkeypatch.setattr("app.services.llm_service.get_chat_model", lambda: BrokenLLM())
    parsed, err = invoke_structured_with_retry(IntakeExtraction, ["hello"], max_attempts=2)
    assert parsed is None
    assert err is not None and "attempt 2/2" in err


def test_groq_provider_instantiation(monkeypatch):
    from app.config import get_settings
    from app.services.llm_service import get_chat_model

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_dummy_key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    get_settings.cache_clear()
    try:
        model = get_chat_model()
        assert model is not None
        assert model.__class__.__name__ == "ChatGroq"
        assert model.model_name == "openai/gpt-oss-120b"
    finally:
        get_settings.cache_clear()


def test_langgraph_store_remembers_currency_across_runs(monkeypatch):
    from langgraph.store.memory import InMemoryStore

    mock_posts = make_mock_postings(16)
    monkeypatch.setattr(
        "app.agents.nodes.search_jobs",
        type("T", (), {"invoke": staticmethod(lambda _args: {"postings": mock_posts, "total_available": 16})})(),
    )

    shared_store = InMemoryStore()
    graph = build_market_scout_graph(checkpointer=MemorySaver(), store=shared_store)

    # Run 1 specifies currency='EUR' explicitly -> stored in LangGraph Store
    res1 = graph.invoke(
        {
            "request_id": "req-s1",
            "thread_id": "thr_store_1",
            "raw_request": {
                "job_title": "Senior React Developer",
                "location": "Remote",
                "min_experience": 3,
                "currency": "EUR",
            },
            "require_plan_approval": False,
        },
        config={"configurable": {"thread_id": "thr_store_1"}},
    )
    assert res1["currency"] == "EUR"

    # Run 2 omits currency -> recalls 'EUR' from LangGraph Store
    res2 = graph.invoke(
        {
            "request_id": "req-s2",
            "thread_id": "thr_store_2",
            "raw_request": {
                "job_title": "Senior React Developer",
                "location": "Remote",
                "min_experience": 3,
            },
            "require_plan_approval": False,
        },
        config={"configurable": {"thread_id": "thr_store_2"}},
    )
    assert res2["currency"] == "EUR"


def test_sqlite_checkpointer_survives_graph_restart(monkeypatch, tmp_path):
    import sqlite3
    from langgraph.checkpoint.sqlite import SqliteSaver

    mock_posts = make_mock_postings(16)
    monkeypatch.setattr(
        "app.agents.nodes.search_jobs",
        type("T", (), {"invoke": staticmethod(lambda _args: {"postings": mock_posts, "total_available": 16})})(),
    )

    db_file = tmp_path / "checkpoints.db"
    thread_id = "thr_sqlite_restart"
    cfg = {"configurable": {"thread_id": thread_id}}

    # First graph instance pauses at interrupt()
    conn1 = sqlite3.connect(str(db_file), check_same_thread=False)
    saver1 = SqliteSaver(conn1)
    saver1.setup()
    g1 = build_market_scout_graph(checkpointer=saver1)
    g1.invoke(
        {
            "request_id": "req-sq1",
            "thread_id": thread_id,
            "raw_request": {"prompt": "Need a developer"},
            "require_plan_approval": False,
        },
        config=cfg,
    )
    assert _is_interrupted(g1, cfg)
    conn1.close()

    # Simulated server restart: brand new SqliteSaver & compiled graph on same SQLite file
    conn2 = sqlite3.connect(str(db_file), check_same_thread=False)
    saver2 = SqliteSaver(conn2)
    g2 = build_market_scout_graph(checkpointer=saver2)
    final = g2.invoke(
        Command(
            resume={
                "answers": {
                    "q_role": "Senior React Developer",
                    "q_location": "Bangalore, India",
                    "q_experience": "3-5 years",
                }
            }
        ),
        config=cfg,
    )
    conn2.close()
    assert final["execution_status"] == "completed"
    assert final["total_postings"] == 16
