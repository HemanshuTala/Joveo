from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.database.models import AnalysisRun, JobPostingRecord
from app.database.session import get_db
from app.schemas.market_brief import JobPostingNormalized, MarketBrief, SearchPlan
from app.schemas.request import AnalysisResumeRequest, AnalysisStartRequest
from app.schemas.responses import (
    AnalysisResultResponse,
    AnalysisStatusResponse,
    ClarificationQuestion,
    PostingsEvidenceResponse,
)
from app.services.execution_service import resume_analysis, start_analysis
from app.services.report_service import render_pdf_report
from app.utils.logging import generate_request_id

router = APIRouter(prefix="/api/analysis", tags=["Analysis"])


def _to_status_response(run: AnalysisRun) -> AnalysisStatusResponse:
    questions = [
        ClarificationQuestion(**q)
        for q in (run.clarification_questions_json or [])
        if isinstance(q, dict)
    ]
    plan = SearchPlan(**run.search_plan_json) if isinstance(run.search_plan_json, dict) else None
    return AnalysisStatusResponse(
        thread_id=run.thread_id,
        request_id=run.request_id,
        status=run.status,
        execution_stage=run.execution_stage,
        role=run.role,
        location=run.location,
        clarification_questions=questions,
        search_plan=plan,
        progress_notes=list(run.progress_notes_json or []),
        warnings=list(run.warnings_json or []),
        errors=list(run.errors_json or []),
        created_at=run.created_at.isoformat() if run.created_at else None,
        updated_at=run.updated_at.isoformat() if run.updated_at else None,
    )


@router.post("/start", response_model=AnalysisStatusResponse, status_code=status.HTTP_202_ACCEPTED)
def start_analysis_endpoint(
    payload: AnalysisStartRequest,
    request: Request,
    sync: bool = False,
    db: Session = Depends(get_db),
) -> AnalysisStatusResponse:
    """Start a new Talent Market Scout LangGraph execution."""
    req_id = getattr(request.state, "request_id", None) or generate_request_id()
    run = start_analysis(db, payload, request_id=req_id, run_async=not sync)
    return _to_status_response(run)


@router.post("/{thread_id}/resume", response_model=AnalysisStatusResponse)
def resume_analysis_endpoint(
    thread_id: str,
    payload: AnalysisResumeRequest,
    sync: bool = False,
    db: Session = Depends(get_db),
) -> AnalysisStatusResponse:
    """Resume an interrupted LangGraph execution with clarification answers or plan approval."""
    try:
        run = resume_analysis(db, thread_id=thread_id, req=payload, run_async=not sync)
        return _to_status_response(run)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{thread_id}/status", response_model=AnalysisStatusResponse)
def get_analysis_status(thread_id: str, db: Session = Depends(get_db)) -> AnalysisStatusResponse:
    """Poll the live execution status of an analysis thread."""
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Thread '{thread_id}' not found.")
    return _to_status_response(run)


@router.get("/{thread_id}/result", response_model=AnalysisResultResponse)
def get_analysis_result(thread_id: str, db: Session = Depends(get_db)) -> AnalysisResultResponse:
    """Retrieve the validated MarketBrief JSON and consistent Markdown report."""
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Thread '{thread_id}' not found.")
    if run.status != "completed" or not run.market_brief_json:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Analysis '{thread_id}' is not completed yet (current status: {run.status}).",
        )
    brief = MarketBrief.model_validate(run.market_brief_json)
    return AnalysisResultResponse(
        thread_id=run.thread_id,
        request_id=run.request_id,
        status=run.status,
        market_brief=brief,
        markdown_report=run.markdown_report or "",
    )


@router.get("/{thread_id}/postings", response_model=PostingsEvidenceResponse)
def get_analysis_postings(thread_id: str, db: Session = Depends(get_db)) -> PostingsEvidenceResponse:
    """Retrieve the deduplicated evidence postings used for the analysis."""
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Thread '{thread_id}' not found.")

    records = (
        db.query(JobPostingRecord)
        .filter(JobPostingRecord.thread_id == thread_id)
        .order_by(JobPostingRecord.id.asc())
        .all()
    )
    postings = [JobPostingNormalized(**r.payload_json) for r in records if isinstance(r.payload_json, dict)]
    return PostingsEvidenceResponse(
        thread_id=thread_id,
        total_count=len(postings),
        postings=postings,
    )


@router.post("/{thread_id}/save")
def toggle_save_report(thread_id: str, saved: bool = True, db: Session = Depends(get_db)) -> dict[str, Any]:
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Thread '{thread_id}' not found.")
    run.is_saved = saved
    db.commit()
    return {"thread_id": thread_id, "is_saved": run.is_saved}


@router.get("/{thread_id}/export/json")
def export_report_json(thread_id: str, db: Session = Depends(get_db)) -> Response:
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None or not run.market_brief_json:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Completed report not found.")
    payload = json.dumps(run.market_brief_json, indent=2)
    return Response(
        content=payload,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="market-brief-{thread_id}.json"'},
    )


@router.get("/{thread_id}/export/markdown")
def export_report_markdown(thread_id: str, db: Session = Depends(get_db)) -> Response:
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None or not run.markdown_report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Completed Markdown report not found.")
    return Response(
        content=run.markdown_report,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="market-brief-{thread_id}.md"'},
    )


@router.get("/{thread_id}/export/pdf")
def export_report_pdf(thread_id: str, db: Session = Depends(get_db)) -> Response:
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None or not run.market_brief_json:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Completed report not found.")
    brief = MarketBrief.model_validate(run.market_brief_json)
    pdf_bytes = render_pdf_report(brief)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="market-brief-{thread_id}.pdf"'},
    )
