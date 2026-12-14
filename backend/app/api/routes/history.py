from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import AnalysisRun, JobPostingRecord
from app.database.session import get_db
from app.schemas.request import UserPreferencesUpdate
from app.schemas.responses import DashboardOverviewResponse, HistoryItemResponse
from app.services.execution_service import get_user_preferences, save_user_preferences

router = APIRouter(prefix="/api", tags=["History & Overview"])


def _to_history_item(run: AnalysisRun) -> HistoryItemResponse:
    return HistoryItemResponse(
        thread_id=run.thread_id,
        request_id=run.request_id,
        role=run.role or "Untitled Role",
        location=run.location or "Unspecified",
        postings_count=run.postings_count or 0,
        hiring_outlook=run.hiring_outlook,
        confidence=run.confidence,
        median_salary=run.median_salary,
        currency=run.currency,
        status=run.status,
        execution_stage=run.execution_stage,
        is_saved=bool(run.is_saved),
        created_at=run.created_at.isoformat() if run.created_at else "",
        updated_at=run.updated_at.isoformat() if run.updated_at else "",
    )


@router.get("/analysis/history", response_model=List[HistoryItemResponse])
def list_analysis_history(
    saved_only: bool = False,
    limit: int = 50,
    db: Session = Depends(get_db),
) -> List[HistoryItemResponse]:
    """Retrieve persisted analysis runs ordered by newest first."""
    q = db.query(AnalysisRun)
    if saved_only:
        q = q.filter(AnalysisRun.is_saved.is_(True))
    runs = q.order_by(AnalysisRun.created_at.desc()).limit(min(limit, 200)).all()
    return [_to_history_item(r) for r in runs]


@router.get("/analysis/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(db: Session = Depends(get_db)) -> DashboardOverviewResponse:
    """Compute overview metrics strictly from actual completed analyses in the database."""
    all_runs = db.query(AnalysisRun).order_by(AnalysisRun.created_at.desc()).all()
    completed = [r for r in all_runs if r.status == "completed"]

    total_postings = sum(r.postings_count or 0 for r in completed)
    unique_roles = len({(r.role or "").strip().lower() for r in completed if r.role})

    salaries = [r.median_salary for r in completed if r.median_salary is not None and r.median_salary > 0]
    avg_salary: Optional[float] = round(sum(salaries) / len(salaries), 2) if salaries else None
    avg_currency: Optional[str] = None
    if salaries:
        currencies = [r.currency for r in completed if r.median_salary is not None and r.currency]
        avg_currency = currencies[0] if currencies else "INR"

    return DashboardOverviewResponse(
        total_analyses=len(all_runs),
        completed_analyses=len(completed),
        job_postings_analysed=total_postings,
        average_salary=avg_salary,
        average_salary_currency=avg_currency,
        roles_analysed=unique_roles,
        recent_analyses=[_to_history_item(r) for r in all_runs[:10]],
    )


@router.delete("/analysis/{thread_id}")
def delete_analysis_run(thread_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    run = db.query(AnalysisRun).filter(AnalysisRun.thread_id == thread_id).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Thread '{thread_id}' not found.")
    db.query(JobPostingRecord).filter(JobPostingRecord.thread_id == thread_id).delete()
    db.delete(run)
    db.commit()
    return {"status": "deleted", "thread_id": thread_id}


@router.get("/preferences")
def get_preferences(db: Session = Depends(get_db)) -> dict:
    return get_user_preferences(db)


@router.put("/preferences")
def update_preferences(payload: UserPreferencesUpdate, db: Session = Depends(get_db)) -> dict:
    return save_user_preferences(db, payload.model_dump())
