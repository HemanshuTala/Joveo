from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ConfidenceLevel = Literal["HIGH", "MEDIUM", "LOW"]
HiringOutlookEnum = Literal["Favourable", "Competitive", "Hard to fill"]


class JobPostingNormalized(BaseModel):
    """Normalized representation of a job posting from a job data provider."""

    posting_id: str
    external_id: Optional[str] = None
    title: str
    normalized_title: str
    company: str
    normalized_company: str
    location: str
    normalized_location: str
    description: str = ""
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None
    normalized_salary_min: Optional[float] = None
    normalized_salary_max: Optional[float] = None
    normalized_salary_mid: Optional[float] = None
    salary_is_predicted: bool = False
    created_at: Optional[str] = None
    url: str = ""
    canonical_url: str = ""
    source: str = "Adzuna"
    contract_type: Optional[str] = None
    category: Optional[str] = None
    extracted_skills: List[str] = Field(default_factory=list)
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    relevance_score: float = 1.0


class SearchPlan(BaseModel):
    """Structured search plan created before querying job APIs."""

    primary_queries: List[str] = Field(default_factory=list)
    alternative_titles: List[str] = Field(default_factory=list)
    target_skills: List[str] = Field(default_factory=list)
    location: str = ""
    country_code: str = "in"
    nearby_locations: List[str] = Field(default_factory=list)
    work_mode: Optional[str] = None
    date_days: int = 30
    target_postings: int = 15
    rationale: str = ""


class SearchAttemptRecord(BaseModel):
    """Audit record of a single search or broadening attempt."""

    attempt: int
    queries: List[str] = Field(default_factory=list)
    location: str = ""
    country: str = "in"
    reason: str = ""
    fetched_count: int = 0
    unique_after_dedup: int = 0
    broadening_strategy: Optional[str] = None


class DeduplicationStats(BaseModel):
    """Counts and diagnostics produced by deduplication and relevance filtering."""

    total_fetched: int = 0
    unique_postings: int = 0
    duplicates_removed: int = 0
    irrelevant_filtered: int = 0
    duplicate_reasons: Dict[str, int] = Field(default_factory=dict)


class DemandAnalysis(BaseModel):
    """Demand and volume metrics derived strictly from unique postings."""

    total_postings: int = 0
    recent_7d_count: int = 0
    recent_30d_count: int = 0
    dated_postings_count: int = 0
    unique_employers_count: int = 0
    top_companies: List[Dict[str, Any]] = Field(default_factory=list)
    title_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    location_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    posting_trend: List[Dict[str, Any]] = Field(default_factory=list)
    confidence: ConfidenceLevel = "LOW"


class Compensation(BaseModel):
    """Normalized compensation statistics derived from disclosed salaries."""

    currency: str = "INR"
    period: str = "annual"
    minimum_salary: Optional[float] = None
    percentile_25: Optional[float] = None
    median_salary: Optional[float] = None
    percentile_75: Optional[float] = None
    maximum_salary: Optional[float] = None
    middle_50_range: Optional[str] = None
    salary_disclosure_percentage: float = 0.0
    sample_size: int = 0
    salary_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "LOW"


class SkillInsight(BaseModel):
    """Frequency and classification of a single normalized technical skill."""

    skill: str
    posting_count: int
    percentage: float
    classification: Literal["Required", "Preferred", "General"] = "General"
    required_count: int = 0
    preferred_count: int = 0


class SkillsAnalysis(BaseModel):
    """Aggregated skill demand across unique postings."""

    top_skills: List[SkillInsight] = Field(default_factory=list)
    total_postings_with_skills: int = 0
    unique_skills_detected: int = 0
    confidence: ConfidenceLevel = "LOW"


class Insight(BaseModel):
    """Evidence-backed analytical insight with deterministic confidence."""

    title: str
    description: str
    confidence: ConfidenceLevel
    confidence_rationale: str = ""
    postings_count: int = 0
    supporting_evidence: List[str] = Field(default_factory=list)
    caveat: Optional[str] = None


class Recommendation(BaseModel):
    """Actionable recruiting and job-posting recommendations."""

    suggested_job_title: str
    salary_band: str
    priority_skills: List[str] = Field(default_factory=list)
    job_description_suggestions: List[str] = Field(default_factory=list)
    hiring_strategy: List[str] = Field(default_factory=list)


class RunNotes(BaseModel):
    """Full execution trace, questions, attempts, warnings, and assumptions."""

    questions_asked: List[Dict[str, Any]] = Field(default_factory=list)
    answers_received: Dict[str, str] = Field(default_factory=dict)
    search_attempts: List[SearchAttemptRecord] = Field(default_factory=list)
    total_fetched: int = 0
    unique_postings: int = 0
    deduplication: DeduplicationStats = Field(default_factory=DeduplicationStats)
    assumptions: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    batch_processing_used: bool = False
    batches_processed: int = 0


class MarketBrief(BaseModel):
    """Complete structured Talent Market Scout brief."""

    request_id: str
    thread_id: str
    role: str
    location: str
    experience_summary: str = ""
    work_mode: Optional[str] = None
    data_source: str = "Adzuna Jobs API"
    generated_at: str
    summary: str
    hiring_outlook: HiringOutlookEnum
    hiring_outlook_explanation: str
    hiring_outlook_confidence: ConfidenceLevel
    demand: DemandAnalysis
    compensation: Compensation
    skills: SkillsAnalysis
    insights: List[Insight] = Field(default_factory=list)
    recommendations: Recommendation
    confidence: ConfidenceLevel
    confidence_breakdown: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    methodology: Dict[str, str] = Field(default_factory=dict)
    run_notes: RunNotes
    evidence_count: int = 0
    evidence: List[JobPostingNormalized] = Field(default_factory=list)
