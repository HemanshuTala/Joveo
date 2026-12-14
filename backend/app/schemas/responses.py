from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.market_brief import JobPostingNormalized, MarketBrief, SearchPlan


class ClarificationQuestion(BaseModel):
    """Targeted clarification question raised by the LangGraph HITL interrupt."""

    id: str
    field: str
    question: str
    options: List[str] = Field(default_factory=list)
    required: bool = True
    placeholder: Optional[str] = None


class AnalysisStatusResponse(BaseModel):
    """Live execution status of a LangGraph analysis thread."""

    thread_id: str
    request_id: str
    status: str  # running | waiting_for_clarification | waiting_for_approval | completed | failed
    execution_stage: str
    role: Optional[str] = None
    location: Optional[str] = None
    clarification_questions: List[ClarificationQuestion] = Field(default_factory=list)
    search_plan: Optional[SearchPlan] = None
    progress_notes: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AnalysisResultResponse(BaseModel):
    """Final analysis response containing validated JSON brief and Markdown export."""

    thread_id: str
    request_id: str
    status: str
    market_brief: MarketBrief
    markdown_report: str


class HistoryItemResponse(BaseModel):
    """Summary entry for analysis history and dashboard table."""

    thread_id: str
    request_id: str
    role: str
    location: str
    postings_count: int = 0
    hiring_outlook: Optional[str] = None
    confidence: Optional[str] = None
    median_salary: Optional[float] = None
    currency: Optional[str] = None
    status: str
    execution_stage: str
    is_saved: bool = False
    created_at: str
    updated_at: str


class DashboardOverviewResponse(BaseModel):
    """Overview metrics computed strictly from stored completed analyses."""

    total_analyses: int = 0
    completed_analyses: int = 0
    job_postings_analysed: int = 0
    average_salary: Optional[float] = None
    average_salary_currency: Optional[str] = None
    roles_analysed: int = 0
    recent_analyses: List[HistoryItemResponse] = Field(default_factory=list)


class PostingsEvidenceResponse(BaseModel):
    """Evidence postings retrieved for a thread."""

    thread_id: str
    total_count: int
    postings: List[JobPostingNormalized]


class HealthResponse(BaseModel):
    """API and integration health status."""

    status: str
    app_name: str
    environment: str
    database_connected: bool
    llm_configured: bool
    llm_provider: str
    llm_model: str
    adzuna_configured: bool
    jooble_configured: bool = False
    jobs_configured: bool = True
    jobs_provider: str = "Free Public APIs (Jobicy + Remotive + Arbeitnow)"
    cache_backend: str
    checkpointer_backend: str
