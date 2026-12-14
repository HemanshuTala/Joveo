from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.market_brief import ConfidenceLevel


class IntakeExtraction(BaseModel):
    """Structured extraction of hiring parameters from a user request."""

    role: str = Field(default="", description="Extracted job title or role, empty if missing/vague.")
    location: str = Field(default="", description="Extracted city, region, country, or 'Remote', empty if missing.")
    seniority: Optional[str] = Field(default=None, description="Seniority tier such as Junior, Mid, Senior, Lead, Staff.")
    min_experience: Optional[int] = Field(default=None, description="Minimum years of experience if stated.")
    max_experience: Optional[int] = Field(default=None, description="Maximum years of experience if stated.")
    work_mode: Optional[str] = Field(default=None, description="Remote, Hybrid, or On-site if specified.")
    employment_type: Optional[str] = Field(default=None, description="Full-time, Contract, Part-time if specified.")
    currency: Optional[str] = Field(default=None, description="3-letter currency code if implied or stated.")
    skills: List[str] = Field(default_factory=list, description="Explicitly mentioned technical skills.")


class SearchPlanLLMOutput(BaseModel):
    """LLM-generated search strategy."""

    primary_queries: List[str] = Field(
        default_factory=list,
        description="1-2 concise job search queries suited for Adzuna API 'what' parameter.",
    )
    alternative_titles: List[str] = Field(
        default_factory=list,
        description="2-3 closely related alternative job titles for broadening if needed.",
    )
    target_skills: List[str] = Field(
        default_factory=list,
        description="Key technical skills relevant to this role.",
    )
    nearby_locations: List[str] = Field(
        default_factory=list,
        description="1-3 nearby major hiring hubs in the same country if local volume is thin.",
    )
    rationale: str = Field(default="", description="Brief explanation of the search strategy.")


class GeneratedInsightItem(BaseModel):
    title: str
    description: str
    supporting_evidence: List[str] = Field(default_factory=list)
    caveat: Optional[str] = None


class GeneratedBriefNarrative(BaseModel):
    """Structured narrative synthesis grounded strictly in computed statistics."""

    summary: str = Field(
        description="Concise 2-3 sentence executive summary citing only verified numbers from the metrics."
    )
    insights: List[GeneratedInsightItem] = Field(
        default_factory=list,
        description="3-5 concrete, evidence-backed insights covering demand, compensation, and skills.",
    )
    suggested_job_title: str = Field(description="Recommended job title for the requisition.")
    salary_band: str = Field(description="Recommended salary band based strictly on observed percentiles or state if undisclosed.")
    job_description_suggestions: List[str] = Field(
        default_factory=list,
        description="3-4 actionable improvements for the job description.",
    )
    hiring_strategy: List[str] = Field(
        default_factory=list,
        description="3-4 recruiting / sourcing strategy recommendations grounded in market data.",
    )


INTAKE_SYSTEM_PROMPT = """You are a senior recruitment intelligence analyst extracting structured hiring parameters.
Extract only what is explicitly stated or unmistakably implied by the user's request.
Do NOT invent a location if none is given. If the user says 'Remote' without a country, set work_mode='Remote' and location='Remote'.
If the role is generic (e.g. 'developer', 'engineer', 'someone in tech') without a discipline, leave role as that generic term so the clarity checker can ask a clarifying question."""

PLAN_SYSTEM_PROMPT = """You are a recruitment search strategist designing queries for the Adzuna Jobs API.
Keep primary_queries short and natural (2-4 words each, e.g., 'Senior React Developer', 'React Developer') because job board search APIs return zero results when queries are over-stuffed with too many boolean words.
Provide 2-3 realistic alternative_titles and 1-3 nearby major tech hubs in the same country for fallback broadening."""

BRIEF_SYSTEM_PROMPT = """You are Talent Market Scout, an evidence-backed recruitment intelligence analyst at Joveo.
CRITICAL RULES:
1. NEVER invent numbers, companies, salaries, or percentages that are not present in the provided JSON metrics.
2. If salary disclosure is 0% or sample size is small, explicitly state the limitation instead of guessing figures.
3. Keep the executive summary to 2-3 crisp, data-backed sentences.
4. Confidence tags are computed deterministically by the platform; focus on accurate interpretation, caveats, and actionable recruiting advice."""
