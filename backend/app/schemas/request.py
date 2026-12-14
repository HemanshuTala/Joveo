from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, model_validator


class AnalysisStartRequest(BaseModel):
    """Payload to initiate a Talent Market Scout analysis workflow."""

    prompt: Optional[str] = Field(
        default=None,
        description="Free-text hiring request, e.g. 'Find Senior React Developers in Bangalore with 3-5 years of experience.'",
    )
    job_title: Optional[str] = Field(default=None, max_length=200)
    location: Optional[str] = Field(default=None, max_length=200)
    experience_level: Optional[str] = Field(default=None, max_length=100)
    min_experience: Optional[int] = Field(default=None, ge=0, le=50)
    max_experience: Optional[int] = Field(default=None, ge=0, le=50)
    employment_type: Optional[str] = Field(default=None, max_length=80)
    work_mode: Optional[str] = Field(default=None, max_length=80)
    currency: Optional[str] = Field(default=None, max_length=10)
    salary_period: Optional[str] = Field(default="annual", max_length=20)
    salary_preference: Optional[str] = Field(default=None, max_length=120)
    additional_requirements: Optional[str] = Field(default=None, max_length=2000)
    require_plan_approval: Optional[bool] = Field(default=None)

    @model_validator(mode="after")
    def validate_minimum_input(self) -> "AnalysisStartRequest":
        has_prompt = bool(self.prompt and self.prompt.strip())
        has_title = bool(self.job_title and self.job_title.strip())
        if not has_prompt and not has_title:
            raise ValueError("Please provide either a hiring request prompt or a job title.")
        if (
            self.min_experience is not None
            and self.max_experience is not None
            and self.min_experience > self.max_experience
        ):
            raise ValueError("Minimum experience cannot exceed maximum experience.")
        return self


class AnalysisResumeRequest(BaseModel):
    """Payload to resume an interrupted LangGraph execution."""

    answers: Dict[str, str] = Field(
        default_factory=dict,
        description="Answers mapped by clarification question id or field name.",
    )
    additional_context: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Optional free-text clarification reply.",
    )
    approved: Optional[bool] = Field(
        default=None,
        description="Approval decision when pausing for search plan review.",
    )
    edited_search_plan: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional user edits to the generated search plan before fetching.",
    )


class UserPreferencesUpdate(BaseModel):
    """Long-term user preferences persisted across runs."""

    default_currency: Optional[str] = Field(default=None, max_length=10)
    default_country: Optional[str] = Field(default=None, max_length=10)
    default_work_mode: Optional[str] = Field(default=None, max_length=40)
    require_plan_approval: Optional[bool] = None
