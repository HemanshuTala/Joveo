from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from langgraph.types import Command
from sqlalchemy.orm import Session

from app.agents.graph import get_compiled_graph, get_graph_store
from app.config import get_settings
from app.database.models import AnalysisRun, JobPostingRecord, UserPreferenceRecord
from app.database.session import SessionLocal
from app.schemas.request import AnalysisResumeRequest, AnalysisStartRequest

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=4)
_thread_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _get_thread_lock(thread_id: str) -> threading.Lock:
    with _locks_guard:
        if thread_id not in _thread_locks:
            _thread_locks[thread_id] = threading.Lock()
        return _thread_locks[thread_id]


def get_user_preferences(db: Session) -> Dict[str, Any]:
    settings = get_settings()
    defaults: Dict[str, Any] = {
        "default_currency": "",
        "default_country": settings.adzuna_default_country,
        "default_work_mode": "",
        "require_plan_approval": settings.require_plan_approval,
    }
    rec = db.query(UserPreferenceRecord).filter(UserPreferenceRecord.key == "defaults").first()
    if rec and isinstance(rec.value_json, dict):
        defaults.update({k: v for k, v in rec.value_json.items() if v is not None})
    return defaults


def save_user_preferences(db: Session, updates: Dict[str, Any]) -> Dict[str, Any]:
    current = get_user_preferences(db)
    for k, v in updates.items():
        if v is not None:
            current[k] = v
    rec = db.query(UserPreferenceRecord).filter(UserPreferenceRecord.key == "defaults").first()
    if rec is None:
        rec = UserPreferenceRecord(key="defaults", value_json=current)
        db.add(rec)
    else:
        rec.value_json = current
        rec.updated_at = datetime.now(timezone.utc)
    db.commit()

    # Also persist into LangGraph Store for cross-run agent memory
    try:
        store = get_graph_store()
        store.put(("user", "preferences"), "defaults", current)
    except Exception as exc:
        logger.warning("Failed to sync preferences to LangGraph Store: %s", exc)
    return current


def _sync_snapshot_to_db(thread_id: str) -> None:
    """Inspect the latest LangGraph checkpoint snapshot and persist it to SQLAlchemy."""
    graph = get_compiled_graph()
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config)
    values = dict(snapshot.values or {})

    # Check if graph is currently paused on a LangGraph interrupt()
    interrupt_payload: Optional[Dict[str, Any]] = None
    for task in getattr(snapshot, "tasks", ()) or ():
        interrupts = getattr(task, "interrupts", ()) or ()
        if interrupts:
            val = getattr(interrupts[0], "value", None)
            if isinstance(val, dict):
                interrupt_payload = val
                break

    status = values.get("execution_status") or "running"
    stage = values.get("execution_stage") or "Understanding request"
    clarification_questions = list(values.get("clarification_questions") or [])
    search_plan = values.get("search_plan")

    if interrupt_payload is not None:
        itype = interrupt_payload.get("type")
        if itype == "clarification":
            status = "waiting_for_clarification"
            stage = "Waiting for clarification"
            clarification_questions = list(interrupt_payload.get("questions") or clarification_questions)
        elif itype == "plan_approval":
            status = "waiting_for_approval"
            stage = "Waiting for plan approval"
            search_plan = interrupt_payload.get("search_plan") or search_plan
    elif not snapshot.next:
        # Graph reached END
        if values.get("market_brief"):
            status = "completed"
            stage = "Completed"
        elif values.get("errors"):
            status = "failed"
            stage = "Failed"

    db = SessionLocal()
    try:
        run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
        if run is None:
            return
        run.role = values.get("role") or run.role
        run.location = values.get("location") or run.location
        run.status = status
        run.execution_stage = stage
        run.clarification_questions_json = clarification_questions
        run.clarification_answers_json = dict(values.get("clarification_answers") or {})
        run.search_plan_json = search_plan
        run.progress_notes_json = list(values.get("run_notes") or [])
        run.warnings_json = list(values.get("warnings") or [])
        run.errors_json = list(values.get("errors") or [])
        run.updated_at = datetime.now(timezone.utc)

        brief = values.get("market_brief")
        if isinstance(brief, dict) and brief:
            run.market_brief_json = brief
            run.markdown_report = values.get("markdown_report") or ""
            run.postings_count = int((brief.get("demand") or {}).get("total_postings") or 0)
            run.hiring_outlook = brief.get("hiring_outlook")
            run.confidence = brief.get("confidence")
            comp = brief.get("compensation") or {}
            run.median_salary = comp.get("median_salary")
            run.currency = comp.get("currency")

            # Replace evidence postings idempotently
            db.query(JobPostingRecord).filter(JobPostingRecord.thread_id == thread_id).delete()
            for p in values.get("deduplicated_postings") or []:
                db.add(
                    JobPostingRecord(
                        thread_id=thread_id,
                        posting_id=str(p.get("posting_id") or ""),
                        title=str(p.get("title") or "")[:290],
                        company=str(p.get("company") or "")[:240],
                        location=str(p.get("location") or "")[:240],
                        salary_min=p.get("normalized_salary_min") or p.get("salary_min"),
                        salary_max=p.get("normalized_salary_max") or p.get("salary_max"),
                        currency=comp.get("currency") or p.get("salary_currency"),
                        created_at_str=p.get("created_at"),
                        source=str(p.get("source") or "Adzuna"),
                        url=str(p.get("url") or ""),
                        payload_json=p,
                    )
                )
        db.commit()
    finally:
        db.close()


def _run_graph_stream(thread_id: str, input_or_command: Any) -> None:
    lock = _get_thread_lock(thread_id)
    with lock:
        graph = get_compiled_graph()
        config = {"configurable": {"thread_id": thread_id}}
        try:
            for _chunk in graph.stream(input_or_command, config=config, stream_mode="updates"):
                _sync_snapshot_to_db(thread_id)
            _sync_snapshot_to_db(thread_id)
        except Exception as exc:
            logger.exception("Graph execution failed for thread %s: %s", thread_id, exc)
            db = SessionLocal()
            try:
                run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
                if run:
                    run.status = "failed"
                    run.execution_stage = "Failed"
                    errors = list(run.errors_json or [])
                    errors.append(str(exc))
                    run.errors_json = errors
                    run.updated_at = datetime.now(timezone.utc)
                    db.commit()
            finally:
                db.close()


def start_analysis(
    db: Session,
    req: AnalysisStartRequest,
    request_id: str,
    run_async: bool = True,
) -> AnalysisRun:
    """Create a new AnalysisRun record and launch the LangGraph workflow."""
    thread_id = f"thr_{uuid.uuid4().hex[:16]}"
    prefs = get_user_preferences(db)

    raw_dict = req.model_dump()
    if not raw_dict.get("currency") and prefs.get("default_currency"):
        raw_dict["currency"] = prefs["default_currency"]
    if not raw_dict.get("work_mode") and prefs.get("default_work_mode"):
        raw_dict["work_mode"] = prefs["default_work_mode"]

    require_approval = (
        req.require_plan_approval
        if req.require_plan_approval is not None
        else bool(prefs.get("require_plan_approval", False))
    )

    initial_role = (req.job_title or "").strip() or (req.prompt or "").strip()[:120]
    initial_location = (req.location or "").strip()

    run = AnalysisRun(
        thread_id=thread_id,
        request_id=request_id,
        role=initial_role,
        location=initial_location,
        status="running",
        execution_stage="Understanding request",
        raw_request_json=raw_dict,
        progress_notes_json=["Analysis initialized."],
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Remember user's chosen currency for future runs if explicitly supplied
    if req.currency:
        save_user_preferences(db, {"default_currency": req.currency.upper()})

    initial_state = {
        "request_id": request_id,
        "thread_id": thread_id,
        "raw_request": raw_dict,
        "require_plan_approval": require_approval,
        "currency": raw_dict.get("currency") or "",
        "work_mode": raw_dict.get("work_mode"),
    }

    if run_async:
        _executor.submit(_run_graph_stream, thread_id, initial_state)
    else:
        _run_graph_stream(thread_id, initial_state)
        db.refresh(run)

    return run


def resume_analysis(
    db: Session,
    thread_id: str,
    req: AnalysisResumeRequest,
    run_async: bool = True,
) -> AnalysisRun:
    """Resume a paused LangGraph execution using the exact same thread_id and Command(resume=...)."""
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None:
        raise KeyError(f"Unknown or expired analysis thread: {thread_id}")

    if run.status not in {"waiting_for_clarification", "waiting_for_approval"}:
        raise ValueError(
            f"Thread '{thread_id}' is currently '{run.status}' and is not waiting for input."
        )

    # Ensure checkpointer actually holds state for this thread_id
    graph = get_compiled_graph()
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    if not snapshot.values:
        raise KeyError(
            f"Checkpoint state for thread '{thread_id}' is no longer available in memory (server may have restarted). Please start a new analysis."
        )

    run.status = "running"
    run.execution_stage = (
        "Planning search" if run.status == "waiting_for_clarification" else "Fetching job postings"
    )
    run.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)

    command = Command(resume=req.model_dump())
    if run_async:
        _executor.submit(_run_graph_stream, thread_id, command)
    else:
        _run_graph_stream(thread_id, command)
        db.refresh(run)

    return run
