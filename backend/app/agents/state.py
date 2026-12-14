from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Optional, TypedDict


class MarketScoutState(TypedDict, total=False):
    """
    Typed LangGraph state schema for the Talent Market Scout workflow.

    Every field is documented and explicitly typed so graph nodes,
    checkpointers, and API serializers share a strict contract.
    """

    # Identifiers
    request_id: str
    """Unique identifier for this API invocation/request."""
    thread_id: str
    """LangGraph thread_id used by the checkpointer to persist and resume interrupted runs."""

    # Raw & normalized hiring parameters
    raw_request: Dict[str, Any]
    """Original input payload submitted by the user (form fields and/or free-text prompt)."""
    role: str
    """Normalized target job title or role being scouted (e.g., 'Senior React Developer')."""
    location: str
    """Target hiring geography (e.g., 'Bangalore, India' or 'Remote')."""
    seniority: Optional[str]
    """Experience seniority tier (e.g., 'Junior', 'Mid-level', 'Senior', 'Lead')."""
    min_experience: Optional[int]
    """Minimum years of experience requested."""
    max_experience: Optional[int]
    """Maximum years of experience requested."""
    work_mode: Optional[str]
    """Preferred work arrangement: 'Remote', 'Hybrid', or 'On-site'."""
    currency: str
    """Target compensation normalization currency (e.g., 'INR', 'USD', 'GBP')."""
    salary_period: str
    """Target compensation period: 'annual', 'monthly', 'daily', or 'hourly'."""
    employment_type: Optional[str]
    """Employment arrangement (e.g., 'Full-time', 'Contract', 'Part-time')."""
    additional_requirements: str
    """Extra technical skills, domain preferences, or hiring constraints."""

    # Human-in-the-Loop clarification & approval state
    clarification_questions: List[Dict[str, Any]]
    """1-3 targeted questions generated when the hiring request is missing critical details."""
    clarification_answers: Dict[str, str]
    """User-submitted clarification answers keyed by question id or field name."""
    clarification_round: int
    """Number of clarification interrupts performed so far (prevents infinite loops)."""
    is_request_clear: bool
    """True when role, geography/remote context, and scope are clear enough to plan search."""
    require_plan_approval: bool
    """Whether the graph should pause for user review/editing of the search plan before fetching."""
    plan_approved: bool
    """Whether the user approved (or edited and approved) the generated search plan."""

    # Search planning & broadening retries
    search_plan: Dict[str, Any]
    """Structured search plan (primary queries, alternative titles, skills, location, country, date window)."""
    search_attempt: int
    """0-indexed current search attempt (0 = initial fetch, 1-2 = broadening retries)."""
    max_retries: int
    """Maximum broadening retries allowed (default 2)."""
    search_attempts_history: List[Dict[str, Any]]
    """Audit trail of every search attempt, query set, reason, and posting yield."""

    # Job postings & deduplication
    job_postings: List[Dict[str, Any]]
    """All normalized raw postings collected across search attempts before deduplication."""
    deduplicated_postings: List[Dict[str, Any]]
    """Unique, relevance-filtered job postings retained for market analysis."""
    deduplication_stats: Dict[str, Any]
    """Counts of fetched, unique, duplicates removed (by reason), and irrelevant postings filtered."""
    total_postings: int
    """Count of unique relevant postings in deduplicated_postings."""

    # Market analysis (including parallel batch execution when >200 postings)
    analysis_batches: List[List[Dict[str, Any]]]
    """Chunked batches created when total_postings exceeds batch_analysis_threshold (200)."""
    batch_results: Annotated[List[Dict[str, Any]], operator.add]
    """Accumulated outputs from parallel Send('analyze_batch_worker', ...) invocations."""
    batch_processing_used: bool
    """True if batched parallel analysis (>200 postings) was executed."""
    demand_analysis: Dict[str, Any]
    """Computed demand, recency, top employers, and distribution metrics."""
    compensation_analysis: Dict[str, Any]
    """Computed normalized compensation percentiles, range, disclosure rate, and assumptions."""
    skills_analysis: Dict[str, Any]
    """Computed normalized skill frequencies, percentages, and Required/Preferred classifications."""

    # Final brief, validation & diagnostics
    market_brief: Dict[str, Any]
    """Validated MarketBrief JSON dictionary."""
    markdown_report: str
    """Consistent Markdown rendering of the MarketBrief."""
    confidence: str
    """Overall deterministic confidence level: 'HIGH', 'MEDIUM', or 'LOW'."""
    confidence_breakdown: Dict[str, Any]
    """Transparent scoring rubric breakdown explaining overall confidence."""
    errors: List[str]
    """Non-fatal or fatal execution errors captured during graph execution."""
    warnings: List[str]
    """Warnings such as limited sample size, API fallback, or missing salary disclosures."""
    run_notes: List[str]
    """Chronological trace notes describing agent actions at each stage."""
    execution_status: str
    """API-facing status: 'running', 'waiting_for_clarification', 'waiting_for_approval', 'completed', 'failed'."""
    execution_stage: str
    """Human-readable progress label for the conversational UI."""
