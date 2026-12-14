from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from app.agents.prompts import (
    BRIEF_SYSTEM_PROMPT,
    GeneratedBriefNarrative,
    GeneratedInsightItem,
    INTAKE_SYSTEM_PROMPT,
    IntakeExtraction,
    PLAN_SYSTEM_PROMPT,
    SearchPlanLLMOutput,
)
from app.agents.state import MarketScoutState
from app.config import get_settings
from app.schemas.market_brief import (
    Compensation,
    DeduplicationStats,
    DemandAnalysis,
    Insight,
    JobPostingNormalized,
    MarketBrief,
    Recommendation,
    RunNotes,
    SearchAttemptRecord,
    SearchPlan,
    SkillsAnalysis,
)
from app.services.adzuna_service import infer_country_code
from app.services.analysis_service import (
    analyze_posting_batch,
    determine_hiring_outlook,
    merge_batch_results,
    run_standard_analysis,
)
from app.services.confidence_service import compute_overall_confidence
from app.services.deduplication_service import deduplicate_and_filter_postings
from app.services.job_provider import (
    JobProviderAuthError,
    JobProviderError,
    JobProviderRateLimitError,
    JobProviderTimeoutError,
)
from app.services.llm_service import get_chat_model, invoke_structured_with_retry
from app.services.report_service import render_markdown_report
from app.tools.jobs_tool import search_jobs
from app.utils.normalization import COMPILED_SKILL_PATTERNS, clean_whitespace
from app.utils.salary import COUNTRY_DEFAULT_CURRENCY

logger = logging.getLogger(__name__)

VAGUE_ROLE_TOKENS = {
    "a", "an", "the", "good", "great", "experienced", "strong",
    "senior", "junior", "mid", "mid-level", "principal", "entry",
    "developer", "engineer", "programmer", "manager", "analyst", "consultant",
    "specialist", "intern", "associate", "lead", "architect", "tech", "it",
    "software", "someone", "hire", "hiring", "person", "candidate", "staff",
}

BROAD_REGION_LOCATIONS = {
    "texas", "california", "florida", "india", "usa", "united states",
    "uk", "united kingdom", "canada", "australia", "germany", "europe",
}

NEARBY_CITIES_MAP: Dict[str, List[str]] = {
    "bangalore": ["Hyderabad", "Pune", "Chennai"],
    "bengaluru": ["Hyderabad", "Pune", "Chennai"],
    "mumbai": ["Pune", "Bangalore", "Thane"],
    "delhi": ["Gurgaon", "Noida", "Bangalore"],
    "gurgaon": ["Delhi", "Noida", "Bangalore"],
    "hyderabad": ["Bangalore", "Chennai", "Pune"],
    "pune": ["Mumbai", "Bangalore", "Hyderabad"],
    "chennai": ["Bangalore", "Hyderabad", "Pune"],
    "london": ["Manchester", "Birmingham", "Bristol"],
    "new york": ["Boston", "Jersey City", "Chicago"],
    "san francisco": ["San Jose", "Seattle", "Austin"],
    "austin": ["Dallas", "Houston", "Denver"],
    "toronto": ["Vancouver", "Montreal", "Ottawa"],
    "sydney": ["Melbourne", "Brisbane"],
}

INVALID_ANSWER_TOKENS = {"", "na", "n/a", "none", "idk", "dont know", "don't know", "?", "-", "any", "skip"}


def _deterministic_intake_parse(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Extract hiring fields deterministically from prompt + form fields as a reliable baseline/fallback."""
    prompt = clean_whitespace(str(raw.get("prompt") or ""))
    role = clean_whitespace(str(raw.get("job_title") or ""))
    location = clean_whitespace(str(raw.get("location") or ""))
    min_exp = raw.get("min_experience")
    max_exp = raw.get("max_experience")
    seniority = clean_whitespace(str(raw.get("experience_level") or "")) or None
    work_mode = clean_whitespace(str(raw.get("work_mode") or "")) or None
    employment_type = clean_whitespace(str(raw.get("employment_type") or "")) or None
    currency = clean_whitespace(str(raw.get("currency") or "")).upper() or None
    additional = clean_whitespace(str(raw.get("additional_requirements") or ""))

    if prompt:
        # Experience regex e.g. "3-5 years" or "3 to 5 years" or "5+ yrs"
        if min_exp is None and max_exp is None:
            m_range = re.search(r"(\d+)\s*(?:-|to|–)\s*(\d+)\s*(?:years?|yrs?)", prompt, re.IGNORECASE)
            if m_range:
                min_exp = int(m_range.group(1))
                max_exp = int(m_range.group(2))
            else:
                m_single = re.search(r"(\d+)\+?\s*(?:years?|yrs?)", prompt, re.IGNORECASE)
                if m_single:
                    min_exp = int(m_single.group(1))

        if not work_mode:
            if re.search(r"\bremote\b", prompt, re.IGNORECASE):
                work_mode = "Remote"
            elif re.search(r"\bhybrid\b", prompt, re.IGNORECASE):
                work_mode = "Hybrid"
            elif re.search(r"\bon-?site\b", prompt, re.IGNORECASE):
                work_mode = "On-site"

        if not seniority:
            for lvl in ("Principal", "Staff", "Lead", "Senior", "Mid-level", "Mid", "Junior", "Entry"):
                if re.search(rf"\b{re.escape(lvl)}\b", prompt, re.IGNORECASE):
                    seniority = lvl
                    break

        if not location:
            m_loc = re.search(
                r"\bin\s+([A-Za-z][A-Za-z\s,]{1,40}?)(?:\s+with\b|\s+for\b|\s+\d|\s*$|,?\s+(?:remote|hybrid|on-site))",
                prompt,
                re.IGNORECASE,
            )
            if m_loc:
                candidate_loc = clean_whitespace(m_loc.group(1)).strip(" ,.")
                if candidate_loc.lower() not in {"tech", "technology", "fintech", "saas", "it"}:
                    location = candidate_loc
            elif work_mode == "Remote":
                location = "Remote"

        if not role:
            cleaned = re.sub(r"^(?:find|hire|scout|search\s+for|looking\s+for|need)\s+", "", prompt, flags=re.IGNORECASE)
            cleaned = re.sub(r"^(?:a|an|the)\s+", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s+in\s+[A-Za-z][A-Za-z\s,]+.*$", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s+with\s+\d+.*$", "", cleaned, flags=re.IGNORECASE)
            cleaned = clean_whitespace(cleaned).strip(" .,-")
            if cleaned:
                role = cleaned[:100]

        # Extract skills from prompt if additional_requirements is empty
        detected_skills = []
        for canonical, pats in COMPILED_SKILL_PATTERNS.items():
            if any(p.search(prompt) for p in pats):
                detected_skills.append(canonical)
        if detected_skills and not additional:
            additional = ", ".join(detected_skills)

    return {
        "role": role,
        "location": location,
        "seniority": seniority,
        "min_experience": min_exp,
        "max_experience": max_exp,
        "work_mode": work_mode,
        "employment_type": employment_type,
        "currency": currency,
        "additional_requirements": additional,
    }


def intake_request(state: MarketScoutState, *, store: Optional[BaseStore] = None) -> Dict[str, Any]:
    """Node 1: Parse and normalize the initial hiring request (LLM + deterministic fallback + LangGraph Store memory)."""
    raw = state.get("raw_request") or {}
    parsed = _deterministic_intake_parse(raw)

    # Enhance free-text prompt extraction with LLM when available and fields are still partial
    prompt_text = clean_whitespace(str(raw.get("prompt") or ""))
    if prompt_text and (not parsed["role"] or not parsed["location"]):
        llm_res, err = invoke_structured_with_retry(
            IntakeExtraction,
            [
                SystemMessage(content=INTAKE_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        f"User request: {prompt_text}\n"
                        f"Explicit form fields: title='{raw.get('job_title') or ''}', "
                        f"location='{raw.get('location') or ''}', "
                        f"work_mode='{raw.get('work_mode') or ''}'."
                    )
                ),
            ],
        )
        if llm_res is not None:
            if not parsed["role"] and llm_res.role:
                parsed["role"] = clean_whitespace(llm_res.role)
            if not parsed["location"] and llm_res.location:
                parsed["location"] = clean_whitespace(llm_res.location)
            if not parsed["seniority"] and llm_res.seniority:
                parsed["seniority"] = llm_res.seniority
            if parsed["min_experience"] is None and llm_res.min_experience is not None:
                parsed["min_experience"] = llm_res.min_experience
            if parsed["max_experience"] is None and llm_res.max_experience is not None:
                parsed["max_experience"] = llm_res.max_experience
            if not parsed["work_mode"] and llm_res.work_mode:
                parsed["work_mode"] = llm_res.work_mode
            if not parsed["currency"] and llm_res.currency:
                parsed["currency"] = llm_res.currency.upper()
            if not parsed["additional_requirements"] and llm_res.skills:
                parsed["additional_requirements"] = ", ".join(llm_res.skills)
        elif err:
            logger.info("Using deterministic intake parser (%s)", err)

    # Read/persist long-term user preferences via LangGraph Store (cross-run memory)
    stored_prefs: Dict[str, Any] = {}
    if store is not None:
        try:
            item = store.get(("user", "preferences"), "defaults")
            if item and isinstance(item.value, dict):
                stored_prefs = dict(item.value)
        except Exception as exc:
            logger.warning("Failed reading LangGraph Store: %s", exc)

    # Resolve currency from explicit input, LangGraph Store preference, or country
    settings = get_settings()
    country = infer_country_code(parsed["location"], fallback=settings.adzuna_default_country)
    resolved_currency = (
        parsed["currency"]
        or clean_whitespace(str(state.get("currency") or "")).upper()
        or clean_whitespace(str(stored_prefs.get("default_currency") or "")).upper()
        or COUNTRY_DEFAULT_CURRENCY.get(country, "USD")
    )
    resolved_work_mode = parsed["work_mode"] or state.get("work_mode") or stored_prefs.get("default_work_mode") or None

    if store is not None and parsed["currency"]:
        try:
            updated_prefs = dict(stored_prefs)
            updated_prefs["default_currency"] = parsed["currency"]
            store.put(("user", "preferences"), "defaults", updated_prefs)
        except Exception as exc:
            logger.warning("Failed updating LangGraph Store: %s", exc)

    notes = list(state.get("run_notes") or [])
    notes.append(
        f"Intake parsed role='{parsed['role'] or 'UNSPECIFIED'}', location='{parsed['location'] or 'UNSPECIFIED'}', currency={resolved_currency}."
    )

    return {
        "role": parsed["role"],
        "location": parsed["location"],
        "seniority": parsed["seniority"],
        "min_experience": parsed["min_experience"],
        "max_experience": parsed["max_experience"],
        "work_mode": resolved_work_mode,
        "employment_type": parsed["employment_type"] or "Full-time",
        "currency": resolved_currency,
        "salary_period": clean_whitespace(str(raw.get("salary_period") or "annual")).lower(),
        "additional_requirements": parsed["additional_requirements"],
        "clarification_round": state.get("clarification_round", 0),
        "search_attempt": 0,
        "max_retries": settings.max_search_retries,
        "job_postings": [],
        "deduplicated_postings": [],
        "search_attempts_history": [],
        "errors": list(state.get("errors") or []),
        "warnings": list(state.get("warnings") or []),
        "run_notes": notes,
        "execution_status": "running",
        "execution_stage": "Understanding request",
    }


def _is_role_ambiguous(role: str) -> bool:
    cleaned = clean_whitespace(role).lower()
    if not cleaned or len(cleaned) < 3:
        return True
    tokens = [t for t in re.split(r"[\s,/-]+", cleaned) if t]
    # Generic single/two-word phrases like "developer", "senior engineer", "software developer"
    meaningful = [t for t in tokens if t not in VAGUE_ROLE_TOKENS]
    return len(meaningful) == 0


def check_request_clarity(state: MarketScoutState) -> Dict[str, Any]:
    """
    Node 2: Determine if the hiring request has enough specificity to run a meaningful market search.
    Does NOT interrupt when role and location (or remote scope) are sufficiently clear.
    """
    role = clean_whitespace(state.get("role") or "")
    location = clean_whitespace(state.get("location") or "")
    work_mode = state.get("work_mode")
    seniority = state.get("seniority")
    min_exp = state.get("min_experience")
    max_exp = state.get("max_experience")
    round_num = int(state.get("clarification_round") or 0)
    answers = state.get("clarification_answers") or {}

    questions: List[Dict[str, Any]] = []

    if _is_role_ambiguous(role):
        questions.append({
            "id": "q_role",
            "field": "role",
            "question": "Which specific job role or technical specialization would you like to scout (e.g., Senior React Developer, Python Backend Engineer, Data Scientist)?",
            "options": ["Senior React Developer", "Backend Python Engineer", "Full Stack Engineer", "DevOps Engineer"],
            "required": True,
            "placeholder": "e.g., Senior React Developer",
        })

    if not location and (work_mode or "").lower() != "remote":
        questions.append({
            "id": "q_location",
            "field": "location",
            "question": "Which city, region, or country should the market research focus on (or specify Remote)?",
            "options": ["Bangalore, India", "Hyderabad, India", "London, UK", "Remote (US)"],
            "required": True,
            "placeholder": "e.g., Bangalore, India",
        })
    elif location.lower() in BROAD_REGION_LOCATIONS and round_num == 0 and "q_location" not in answers:
        questions.append({
            "id": "q_location",
            "field": "location",
            "question": f"'{location}' is a broad state/country. Would you like to focus on a specific city hub or search across all of {location}?",
            "options": [f"All of {location}", "Austin, TX", "Dallas, TX", "Bangalore, India"],
            "required": False,
            "placeholder": f"e.g., Austin, TX or All of {location}",
        })

    # Only ask about seniority/experience if role or location is already unclear OR completely missing both seniority and exp
    has_exp_context = bool(seniority) or (min_exp is not None) or (max_exp is not None) or any(
        k in (role.lower()) for k in ("senior", "junior", "lead", "staff", "principal", "mid", "intern", "sde", "manager")
    )
    if not has_exp_context and round_num == 0 and len(questions) < 3 and "q_experience" not in answers:
        questions.append({
            "id": "q_experience",
            "field": "seniority",
            "question": "What target seniority or years-of-experience range are you hiring for?",
            "options": ["Junior (0-2 years)", "Mid-level (2-5 years)", "Senior (5-8 years)", "Lead / Staff (8+ years)"],
            "required": False,
            "placeholder": "e.g., 3-5 years / Senior",
        })

    # If user already went through 2 clarification rounds and provided at least a role, proceed with explicit warning
    if round_num >= 2 and role and not _is_role_ambiguous(role):
        questions = []

    is_clear = len(questions) == 0
    notes = list(state.get("run_notes") or [])
    if is_clear:
        notes.append("Request clarity check passed; proceeding directly to search planning.")
    else:
        notes.append(f"Request requires clarification ({len(questions)} question(s) prepared).")

    return {
        "is_request_clear": is_clear,
        "clarification_questions": questions,
        "run_notes": notes,
        "execution_status": "running" if is_clear else "waiting_for_clarification",
        "execution_stage": "Planning search" if is_clear else "Waiting for clarification",
    }


def _is_valid_answer(val: Optional[str]) -> bool:
    if not val:
        return False
    cleaned = clean_whitespace(val).lower()
    return cleaned not in INVALID_ANSWER_TOKENS and len(cleaned) >= 2


def clarify_request(state: MarketScoutState) -> Dict[str, Any]:
    """
    Node 3 (Human-in-the-Loop): Pause graph via LangGraph interrupt() and resume via Command(resume=...).
    Handles missing, partial, vague, or invalid answers gracefully.
    """
    questions = state.get("clarification_questions") or []
    round_num = int(state.get("clarification_round") or 0) + 1

    # Pause execution until user submits answers via Command(resume=...)
    resume_payload = interrupt({
        "type": "clarification",
        "round": round_num,
        "questions": questions,
        "message": "Please answer the clarifying questions below so Talent Market Scout can target the right talent pool.",
    })

    if not isinstance(resume_payload, dict):
        resume_payload = {"additional_context": str(resume_payload or "")}

    raw_answers = resume_payload.get("answers") or {}
    if not isinstance(raw_answers, dict):
        raw_answers = {}
    extra_context = clean_whitespace(str(resume_payload.get("additional_context") or ""))

    existing_answers = dict(state.get("clarification_answers") or {})
    role = state.get("role") or ""
    location = state.get("location") or ""
    seniority = state.get("seniority")
    work_mode = state.get("work_mode")
    min_exp = state.get("min_experience")
    max_exp = state.get("max_experience")
    additional = state.get("additional_requirements") or ""
    warnings = list(state.get("warnings") or [])
    notes = list(state.get("run_notes") or [])

    # Map answers by question id or field name
    for q in questions:
        qid = q.get("id", "")
        field = q.get("field", "")
        ans = raw_answers.get(qid) or raw_answers.get(field) or ""
        ans = clean_whitespace(str(ans))

        if not _is_valid_answer(ans):
            if q.get("required"):
                warnings.append(f"Clarification answer for '{field}' was empty or vague ('{ans}').")
            continue

        existing_answers[qid] = ans
        if field == "role":
            role = ans
        elif field == "location":
            location = ans
            if "remote" in ans.lower() and not work_mode:
                work_mode = "Remote"
        elif field == "seniority":
            seniority = ans
            m_range = re.search(r"(\d+)\s*(?:-|to|–)\s*(\d+)", ans)
            if m_range:
                min_exp = int(m_range.group(1))
                max_exp = int(m_range.group(2))

    if extra_context:
        existing_answers["additional_context"] = extra_context
        additional = f"{additional}, {extra_context}".strip(" ,") if additional else extra_context
        # Also try extracting role/location from extra context if still missing
        parsed_extra = _deterministic_intake_parse({"prompt": extra_context})
        if _is_role_ambiguous(role) and parsed_extra["role"] and not _is_role_ambiguous(parsed_extra["role"]):
            role = parsed_extra["role"]
        if not location and parsed_extra["location"]:
            location = parsed_extra["location"]

    # Update currency if location newly supplied
    settings = get_settings()
    resolved_currency = state.get("currency") or "USD"
    if location and not (state.get("raw_request") or {}).get("currency"):
        inferred_country = infer_country_code(location, fallback=settings.adzuna_default_country)
        resolved_currency = COUNTRY_DEFAULT_CURRENCY.get(inferred_country, resolved_currency)

    notes.append(f"Received clarification round {round_num} answers: {existing_answers}.")

    return {
        "role": role,
        "location": location,
        "seniority": seniority,
        "work_mode": work_mode,
        "min_experience": min_exp,
        "max_experience": max_exp,
        "currency": resolved_currency,
        "additional_requirements": additional,
        "clarification_answers": existing_answers,
        "clarification_round": round_num,
        "warnings": warnings,
        "run_notes": notes,
        "execution_status": "running",
        "execution_stage": "Understanding request",
    }


def plan_search(state: MarketScoutState) -> Dict[str, Any]:
    """Node 4: Generate a structured SearchPlan (queries, alternatives, skills, nearby hubs)."""
    settings = get_settings()
    role = clean_whitespace(state.get("role") or "Software Engineer")
    location = clean_whitespace(state.get("location") or "")
    seniority = clean_whitespace(state.get("seniority") or "")
    additional = clean_whitespace(state.get("additional_requirements") or "")
    work_mode = state.get("work_mode")

    country = infer_country_code(location, fallback=settings.adzuna_default_country)

    # Deterministic baseline search plan
    primary_query = role
    if seniority and seniority.lower() not in role.lower() and seniority.lower() in {"senior", "junior", "lead", "staff"}:
        primary_query = f"{seniority} {role}"

    # Strip seniority for a broader secondary query
    stripped_role = re.sub(r"\b(senior|sr\.?|junior|jr\.?|lead|staff|principal)\b", "", role, flags=re.IGNORECASE)
    stripped_role = clean_whitespace(stripped_role) or role

    alt_titles = [stripped_role] if stripped_role.lower() != primary_query.lower() else []
    if "react" in role.lower():
        alt_titles.extend(["Frontend Developer", "UI Engineer"])
    elif "python" in role.lower():
        alt_titles.extend(["Backend Engineer", "Python Software Engineer"])
    elif "data" in role.lower():
        alt_titles.extend(["Data Engineer", "Analytics Engineer"])

    target_skills = []
    for canonical, pats in COMPILED_SKILL_PATTERNS.items():
        if any(p.search(f"{role} {additional}") for p in pats):
            target_skills.append(canonical)

    loc_lower = location.lower()
    nearby: List[str] = []
    for city, hubs in NEARBY_CITIES_MAP.items():
        if city in loc_lower:
            nearby = hubs
            break

    rationale = (
        f"Targeting '{primary_query}' in '{location or country.upper()}' via Adzuna ({country.upper()}) "
        f"with fallback alternative titles and nearby hubs if volume is below {settings.target_min_postings} postings."
    )

    # Enhance via LLM structured output if configured
    llm_plan, err = invoke_structured_with_retry(
        SearchPlanLLMOutput,
        [
            SystemMessage(content=PLAN_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Role: {role}\nLocation: {location or 'Not specified'}\n"
                    f"Seniority: {seniority or 'Not specified'}\n"
                    f"Work mode: {work_mode or 'Any'}\n"
                    f"Additional requirements: {additional or 'None'}\n"
                    f"Country code: {country}"
                )
            ),
        ],
    )
    if llm_plan is not None:
        if llm_plan.primary_queries:
            primary_queries = [clean_whitespace(q) for q in llm_plan.primary_queries[:2] if clean_whitespace(q)]
        else:
            primary_queries = [primary_query]
        if llm_plan.alternative_titles:
            alt_titles = [clean_whitespace(t) for t in llm_plan.alternative_titles[:3] if clean_whitespace(t)]
        if llm_plan.target_skills:
            target_skills = list(dict.fromkeys([*target_skills, *llm_plan.target_skills]))[:10]
        if llm_plan.nearby_locations and not nearby:
            nearby = llm_plan.nearby_locations[:3]
        if llm_plan.rationale:
            rationale = llm_plan.rationale
    else:
        primary_queries = [primary_query]
        if err:
            logger.info("Using deterministic search plan (%s)", err)

    plan = SearchPlan(
        primary_queries=primary_queries,
        alternative_titles=list(dict.fromkeys(alt_titles))[:3],
        target_skills=target_skills,
        location=location,
        country_code=country,
        nearby_locations=nearby,
        work_mode=work_mode,
        date_days=30,
        target_postings=settings.target_min_postings,
        rationale=rationale,
    )

    notes = list(state.get("run_notes") or [])
    notes.append(f"Generated search plan: queries={plan.primary_queries}, country={plan.country_code}, location='{plan.location}'.")

    require_approval = bool(state.get("require_plan_approval", settings.require_plan_approval))

    return {
        "search_plan": plan.model_dump(),
        "run_notes": notes,
        "execution_status": "waiting_for_approval" if require_approval else "running",
        "execution_stage": "Waiting for plan approval" if require_approval else "Planning search",
    }


def approve_search_plan(state: MarketScoutState) -> Dict[str, Any]:
    """Node 5 (Optional HITL): Pause to let user approve or edit the search plan before fetching."""
    plan = dict(state.get("search_plan") or {})
    resume_payload = interrupt({
        "type": "plan_approval",
        "search_plan": plan,
        "message": "Review or refine the generated search plan before fetching live job postings.",
    })

    if isinstance(resume_payload, dict):
        edited = resume_payload.get("edited_search_plan")
        if isinstance(edited, dict):
            for key in ("primary_queries", "alternative_titles", "target_skills", "location", "nearby_locations", "date_days", "target_postings"):
                if key in edited and edited[key] is not None:
                    plan[key] = edited[key]

    notes = list(state.get("run_notes") or [])
    notes.append(f"Search plan approved for queries={plan.get('primary_queries')}, location='{plan.get('location')}'.")

    return {
        "search_plan": plan,
        "plan_approved": True,
        "run_notes": notes,
        "execution_status": "running",
        "execution_stage": "Fetching job postings",
    }


def _select_queries_with_tool_binding(
    plan: Dict[str, Any],
    attempt: int,
) -> List[Dict[str, Any]]:
    """
    Use LLM tool binding with @tool search_jobs on initial attempt when available,
    returning validated tool argument dicts. Falls back to deterministic plan queries cleanly.
    """
    queries = list(plan.get("primary_queries") or [])
    location = plan.get("location") or ""
    country = plan.get("country_code") or "in"
    date_days = int(plan.get("date_days") or 30)
    date_from = (datetime.now(timezone.utc) - timedelta(days=date_days)).strftime("%Y-%m-%d")

    default_calls = [
        {
            "query": q,
            "location": location or None,
            "page": 1,
            "results_per_page": 25,
            "date_from": date_from,
            "country": country,
        }
        for q in (queries[:2] or ["Software Engineer"])
    ]

    if attempt > 0:
        # Broadening attempts pass explicit expanded queries/locations in plan
        return default_calls

    llm = get_chat_model()
    if llm is None:
        return default_calls

    try:
        llm_with_tools = llm.bind_tools([search_jobs])
        msg = llm_with_tools.invoke([
            SystemMessage(
                content=(
                    "You are a recruitment search agent. Call the `search_jobs` tool to fetch job postings "
                    "for the given search plan. Issue 1 or 2 focused tool calls with results_per_page=25."
                )
            ),
            HumanMessage(
                content=(
                    f"Queries: {queries}\nLocation: {location}\nCountry: {country}\n"
                    f"Date from: {date_from}\nSkills context: {plan.get('target_skills', [])}"
                )
            ),
        ])
        tool_calls = getattr(msg, "tool_calls", None) or []
        extracted: List[Dict[str, Any]] = []
        for tc in tool_calls[:2]:
            if tc.get("name") == "search_jobs":
                args = dict(tc.get("args") or {})
                if args.get("query"):
                    args.setdefault("location", location or None)
                    args.setdefault("page", 1)
                    args.setdefault("results_per_page", 25)
                    args.setdefault("date_from", date_from)
                    args.setdefault("country", country)
                    extracted.append(args)
        if extracted:
            return extracted
    except Exception as exc:
        logger.info("LLM tool selection fallback to deterministic search plan: %s", exc)

    return default_calls


def fetch_job_postings(state: MarketScoutState) -> Dict[str, Any]:
    """Node 6: Execute job searches via the LangChain search_jobs @tool with pagination & error resilience."""
    plan = state.get("search_plan") or {}
    attempt = int(state.get("search_attempt") or 0)
    existing_postings = list(state.get("job_postings") or [])
    errors = list(state.get("errors") or [])
    warnings = list(state.get("warnings") or [])
    notes = list(state.get("run_notes") or [])

    tool_calls = _select_queries_with_tool_binding(plan, attempt=attempt)
    newly_fetched: List[Dict[str, Any]] = []
    queries_used: List[str] = []
    locations_used: List[str] = []
    fatal_auth_error = False

    for call_args in tool_calls:
        q = str(call_args.get("query") or "")
        queries_used.append(q)
        loc = str(call_args.get("location") or plan.get("location") or "")
        locations_used.append(loc)

        # Fetch page 1 (and page 2 only when needed to reach target postings)
        for page_num in (1, 2):
            if page_num == 2 and (attempt > 0 or len(newly_fetched) >= 15):
                break
            invoke_args = dict(call_args)
            invoke_args["page"] = page_num
            try:
                res = search_jobs.invoke(invoke_args)
                page_posts = res.get("postings") or []
                newly_fetched.extend(page_posts)
                total_avail = int(res.get("total_available") or 0)
                if total_avail <= page_num * int(invoke_args.get("results_per_page") or 25) or not page_posts:
                    break
            except JobProviderAuthError as exc:
                msg = str(exc)
                if msg not in errors:
                    errors.append(msg)
                fatal_auth_error = True
                break
            except JobProviderRateLimitError as exc:
                warnings.append(str(exc))
                break
            except JobProviderTimeoutError as exc:
                warnings.append(str(exc))
                continue
            except JobProviderError as exc:
                warnings.append(str(exc))
                continue
            except Exception as exc:
                warnings.append(f"Unexpected search error for '{q}': {exc}")
                continue
        if fatal_auth_error:
            break

    # Also support broadened nearby location searches if plan specifies attempt_locations
    extra_locations = plan.get("attempt_locations") or []
    if attempt > 0 and extra_locations and not fatal_auth_error:
        date_days = int(plan.get("date_days") or 45)
        date_from = (datetime.now(timezone.utc) - timedelta(days=date_days)).strftime("%Y-%m-%d")
        for extra_loc in extra_locations[:2]:
            primary_q = (plan.get("primary_queries") or [state.get("role") or ""])[0]
            try:
                res = search_jobs.invoke({
                    "query": primary_q,
                    "location": extra_loc,
                    "page": 1,
                    "results_per_page": 25,
                    "date_from": date_from,
                    "country": plan.get("country_code") or "in",
                })
                newly_fetched.extend(res.get("postings") or [])
                locations_used.append(extra_loc)
            except JobProviderError as exc:
                warnings.append(str(exc))

    combined = existing_postings + newly_fetched
    notes.append(
        f"Search attempt {attempt}: queries={queries_used}, fetched {len(newly_fetched)} postings (cumulative raw={len(combined)})."
    )

    attempt_record = SearchAttemptRecord(
        attempt=attempt,
        queries=queries_used,
        location=", ".join(dict.fromkeys(l for l in locations_used if l)) or (plan.get("country_code") or "in").upper(),
        country=plan.get("country_code") or "in",
        reason=plan.get("broadening_reason") or "Initial targeted search based on user criteria",
        fetched_count=len(newly_fetched),
        unique_after_dedup=0,
        broadening_strategy=plan.get("broadening_strategy"),
    ).model_dump()

    history = list(state.get("search_attempts_history") or [])
    history.append(attempt_record)

    return {
        "job_postings": combined,
        "search_attempts_history": history,
        "errors": errors,
        "warnings": warnings,
        "run_notes": notes,
        "execution_stage": "Removing duplicates",
    }


def deduplicate_postings(state: MarketScoutState) -> Dict[str, Any]:
    """Node 7: Deduplicate fetched postings and filter irrelevant results."""
    raw_postings = list(state.get("job_postings") or [])
    role = state.get("role") or ""
    plan = state.get("search_plan") or {}
    target_skills = list(plan.get("target_skills") or [])

    unique_postings, stats = deduplicate_and_filter_postings(
        raw_postings,
        target_role=role,
        target_skills=target_skills,
    )

    history = list(state.get("search_attempts_history") or [])
    if history:
        history[-1]["unique_after_dedup"] = len(unique_postings)

    notes = list(state.get("run_notes") or [])
    notes.append(
        f"Deduplication complete: {stats['unique_postings']} unique relevant postings "
        f"(removed {stats['duplicates_removed']} duplicates, filtered {stats['irrelevant_filtered']} irrelevant)."
    )

    return {
        "deduplicated_postings": unique_postings,
        "deduplication_stats": stats,
        "total_postings": len(unique_postings),
        "search_attempts_history": history,
        "run_notes": notes,
        "execution_stage": "Evaluating sample size",
    }


def evaluate_posting_count(state: MarketScoutState) -> Dict[str, Any]:
    """Node 8: Evaluate whether unique postings meet target threshold or broadening is needed."""
    total = int(state.get("total_postings") or 0)
    attempt = int(state.get("search_attempt") or 0)
    max_retries = int(state.get("max_retries") or 2)
    plan = state.get("search_plan") or {}
    target = int(plan.get("target_postings") or 15)
    errors = list(state.get("errors") or [])
    warnings = list(state.get("warnings") or [])
    notes = list(state.get("run_notes") or [])

    has_auth_error = any("credentials" in e.lower() or "http 401" in e.lower() or "http 403" in e.lower() for e in errors)

    if total < target and attempt >= max_retries and not has_auth_error:
        warnings.append(
            f"Limited sample size: only {total} relevant unique postings found after {attempt} broadening retries (target {target})."
        )
    elif total == 0 and not errors:
        warnings.append("Zero matching postings were returned by the jobs provider for the specified criteria.")

    notes.append(
        f"Evaluated sample count: {total} unique postings (target={target}, attempt={attempt}/{max_retries})."
    )

    return {
        "warnings": warnings,
        "run_notes": notes,
        "execution_stage": "Analysing market" if (total >= target or attempt >= max_retries or has_auth_error) else "Broadening search",
    }


def broaden_search(state: MarketScoutState) -> Dict[str, Any]:
    """Node 9: Intelligently broaden queries, skills, date range, or nearby hubs (max 2 retries)."""
    attempt = int(state.get("search_attempt") or 0) + 1
    plan = dict(state.get("search_plan") or {})
    role = state.get("role") or ""
    notes = list(state.get("run_notes") or [])

    if attempt == 1:
        # Retry 1: Expand to alternative titles, core skill keywords, and 45-day window
        alt_titles = list(plan.get("alternative_titles") or [])
        skills = list(plan.get("target_skills") or [])
        expanded_queries = alt_titles[:2]
        if not expanded_queries and skills:
            expanded_queries = [f"{skills[0]} {role.split()[-1]}".strip()]
        if not expanded_queries:
            expanded_queries = [role]
        plan["primary_queries"] = expanded_queries
        plan["date_days"] = 45
        plan["attempt_locations"] = []
        plan["broadening_strategy"] = "Alternative titles & expanded 45-day posting window"
        plan["broadening_reason"] = f"Sample below target ({state.get('total_postings', 0)} < {plan.get('target_postings', 15)}); broadening job titles and recency window."
    else:
        # Retry 2: Expand geography to nearby tech hubs + 60-day window
        nearby = list(plan.get("nearby_locations") or [])
        base_role = re.sub(r"\b(senior|sr\.?|junior|jr\.?|lead|staff)\b", "", role, flags=re.IGNORECASE)
        base_role = clean_whitespace(base_role) or role
        plan["primary_queries"] = [base_role]
        plan["date_days"] = 60
        plan["attempt_locations"] = nearby[:2]
        plan["broadening_strategy"] = "Nearby hiring hubs & 60-day window"
        plan["broadening_reason"] = f"Sample still below target ({state.get('total_postings', 0)} < {plan.get('target_postings', 15)}); expanding to nearby hubs {nearby[:2]}."

    notes.append(f"Broadening search (retry {attempt}): {plan['broadening_strategy']}.")

    return {
        "search_attempt": attempt,
        "search_plan": plan,
        "run_notes": notes,
        "execution_stage": "Fetching job postings",
    }


def analyse_market(state: MarketScoutState) -> Dict[str, Any]:
    """Node 10a: Standard single-pass market analysis (when <=200 unique postings)."""
    postings = list(state.get("deduplicated_postings") or [])
    currency = state.get("currency") or "INR"
    period = state.get("salary_period") or "annual"

    demand, comp, skills, enriched = run_standard_analysis(
        postings,
        target_currency=currency,
        target_period=period,
    )

    notes = list(state.get("run_notes") or [])
    notes.append(
        f"Market analysis complete on {len(enriched)} unique postings: "
        f"{comp.sample_size} disclosed salaries ({comp.salary_disclosure_percentage}%), "
        f"{skills.unique_skills_detected} distinct skills."
    )

    return {
        "deduplicated_postings": enriched,
        "demand_analysis": demand.model_dump(),
        "compensation_analysis": comp.model_dump(),
        "skills_analysis": skills.model_dump(),
        "batch_processing_used": False,
        "run_notes": notes,
        "execution_stage": "Analysing compensation & skills",
    }


def analyze_batch_worker(state: Dict[str, Any]) -> Dict[str, Any]:
    """Node 10b: Parallel worker invoked via LangGraph Send() when >200 unique postings are collected."""
    batch_id = int(state.get("batch_id") or 0)
    batch_postings = list(state.get("batch_postings") or [])
    currency = state.get("currency") or "INR"
    period = state.get("salary_period") or "annual"
    result = analyze_posting_batch(batch_id, batch_postings, currency, period)
    return {"batch_results": [result]}


def merge_analysis(state: MarketScoutState) -> Dict[str, Any]:
    """Node 11: Merge parallel batch outputs (if batched) or pass through standard analysis cleanly."""
    batch_results = list(state.get("batch_results") or [])
    notes = list(state.get("run_notes") or [])

    if batch_results:
        currency = state.get("currency") or "INR"
        period = state.get("salary_period") or "annual"
        demand, comp, skills, unique_enriched = merge_batch_results(
            batch_results,
            target_currency=currency,
            target_period=period,
        )
        notes.append(
            f"Merged {len(batch_results)} parallel analysis batches into {len(unique_enriched)} unique postings without double-counting."
        )
        return {
            "deduplicated_postings": unique_enriched,
            "total_postings": len(unique_enriched),
            "demand_analysis": demand.model_dump(),
            "compensation_analysis": comp.model_dump(),
            "skills_analysis": skills.model_dump(),
            "batch_processing_used": True,
            "run_notes": notes,
            "execution_stage": "Generating report",
        }

    return {
        "execution_stage": "Generating report",
    }


def _deterministic_narrative_fallback(
    role: str,
    location: str,
    demand: DemandAnalysis,
    comp: Compensation,
    skills: SkillsAnalysis,
    hiring_outlook: str,
) -> GeneratedBriefNarrative:
    """Grounded deterministic brief synthesis when LLM is unavailable or malformed."""
    top_sk_names = [s.skill for s in skills.top_skills[:5]]
    top_co = demand.top_companies[0]["company"] if demand.top_companies else "multiple employers"
    med_str = (
        f"{comp.currency} {comp.median_salary:,.0f} ({comp.period})"
        if comp.median_salary is not None
        else "not reliably disclosed in current postings"
    )
    summary = (
        f"Analysis of {demand.total_postings} unique {role} postings in {location or 'target region'} "
        f"shows hiring across {demand.unique_employers_count} distinct employers (led by {top_co}). "
        f"Median normalized compensation is {med_str} based on {comp.sample_size} disclosed postings "
        f"({comp.salary_disclosure_percentage}% disclosure rate), with a {hiring_outlook} hiring outlook."
    )

    insights: List[Dict[str, Any]] = [
        {
            "title": "Hiring Demand & Employer Activity",
            "description": (
                f"{demand.total_postings} unique active postings across {demand.unique_employers_count} employers; "
                f"{demand.recent_7d_count} were published in the last 7 days."
            ),
            "supporting_evidence": [
                f"{c['company']} ({c['count']} postings)" for c in demand.top_companies[:3]
            ],
            "caveat": "Limited sample size." if demand.total_postings < 10 else None,
        },
        {
            "title": "Compensation Benchmark Signal",
            "description": (
                f"Middle 50% range is {comp.middle_50_range}."
                if comp.middle_50_range
                else "Salary disclosure across retrieved postings is too sparse to establish a reliable middle-50% band."
            ),
            "supporting_evidence": [
                f"Sample size: {comp.sample_size} postings ({comp.salary_disclosure_percentage}% disclosure)"
            ],
            "caveat": comp.assumptions[0] if comp.assumptions else None,
        },
        {
            "title": "Core Technical Skill Requirements",
            "description": (
                f"Most frequently requested skills: {', '.join(top_sk_names)}."
                if top_sk_names
                else "No standardized technical skill keywords were consistently extracted from descriptions."
            ),
            "supporting_evidence": [
                f"{s.skill}: {s.posting_count} postings ({s.percentage}%)" for s in skills.top_skills[:4]
            ],
            "caveat": None,
        },
    ]

    salary_band = (
        comp.middle_50_range
        if comp.middle_50_range
        else (f"Around {med_str}" if comp.median_salary else "Insufficient disclosed salary data — benchmark internally")
    )

    return GeneratedBriefNarrative(
        summary=summary,
        insights=[GeneratedInsightItem(**i) for i in insights],
        suggested_job_title=role,
        salary_band=salary_band,
        job_description_suggestions=[
            f"Lead the title with '{role}' and include primary stack keywords ({', '.join(top_sk_names[:3]) or 'core stack'}) for higher job-board visibility.",
            "Disclose a transparent compensation band to improve applicant conversion in competitive markets.",
            "Separate must-have core skills from nice-to-have skills to avoid filtering out strong candidates.",
        ],
        hiring_strategy=[
            f"Prioritize sourcing candidates matching top market skills: {', '.join(top_sk_names[:4]) or 'core role skills'}.",
            "Highlight work mode flexibility and clear growth scope in outreach messaging.",
            "Calibrate interview turnaround times based on active employer competition.",
        ],
    )


def generate_market_brief(state: MarketScoutState) -> Dict[str, Any]:
    """Node 12: Compute deterministic confidence/outlook and synthesize full MarketBrief."""
    role = state.get("role") or "Target Role"
    location = state.get("location") or "Unspecified"
    demand = DemandAnalysis(**(state.get("demand_analysis") or {}))
    comp = Compensation(**(state.get("compensation_analysis") or {}))
    skills = SkillsAnalysis(**(state.get("skills_analysis") or {}))
    retries_used = int(state.get("search_attempt") or 0)

    overall_conf, conf_breakdown = compute_overall_confidence(
        total_postings=demand.total_postings,
        unique_employers=demand.unique_employers_count,
        salary_sample_size=comp.sample_size,
        disclosure_pct=comp.salary_disclosure_percentage,
        dated_postings=demand.dated_postings_count,
        postings_with_skills=skills.total_postings_with_skills,
        search_retries_used=retries_used,
    )

    outlook, outlook_expl, outlook_conf = determine_hiring_outlook(
        demand=demand,
        compensation=comp,
        skills=skills,
        search_retries_used=retries_used,
    )

    # Synthesize narrative using LLM with retry & deterministic fallback
    narrative: Optional[GeneratedBriefNarrative] = None
    warnings = list(state.get("warnings") or [])
    notes = list(state.get("run_notes") or [])

    if demand.total_postings > 0:
        metrics_context = {
            "role": role,
            "location": location,
            "hiring_outlook": outlook,
            "overall_confidence": overall_conf,
            "demand": demand.model_dump(),
            "compensation": comp.model_dump(),
            "skills": skills.model_dump(),
        }
        narrative, err = invoke_structured_with_retry(
            GeneratedBriefNarrative,
            [
                SystemMessage(content=BRIEF_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        "Generate the executive summary, 3-4 insights, and recommendations strictly from these verified metrics:\n"
                        f"{metrics_context}"
                    )
                ),
            ],
        )
        if err:
            warnings.append(f"LLM brief synthesis fallback used: {err}")

    if narrative is None:
        narrative = _deterministic_narrative_fallback(
            role=role,
            location=location,
            demand=demand,
            comp=comp,
            skills=skills,
            hiring_outlook=outlook,
        )

    # Map LLM insights to deterministic confidence tags
    structured_insights: List[Insight] = []
    for idx, item in enumerate(narrative.insights):
        if "salary" in item.title.lower() or "comp" in item.title.lower():
            ins_conf = comp.confidence
            rationale = f"Derived from {comp.sample_size} disclosed salaries ({comp.salary_disclosure_percentage}% of postings)."
            p_cnt = comp.sample_size
        elif "skill" in item.title.lower():
            ins_conf = skills.confidence
            rationale = f"Extracted from {skills.total_postings_with_skills} postings with technical requirements."
            p_cnt = skills.total_postings_with_skills
        else:
            ins_conf = demand.confidence
            rationale = f"Computed across {demand.total_postings} unique postings and {demand.unique_employers_count} employers."
            p_cnt = demand.total_postings

        structured_insights.append(
            Insight(
                title=item.title,
                description=item.description,
                confidence=ins_conf,
                confidence_rationale=rationale,
                postings_count=p_cnt,
                supporting_evidence=item.supporting_evidence,
                caveat=item.caveat,
            )
        )

    exp_parts = []
    if state.get("seniority"):
        exp_parts.append(str(state["seniority"]))
    if state.get("min_experience") is not None and state.get("max_experience") is not None:
        exp_parts.append(f"{state['min_experience']}-{state['max_experience']} years")
    elif state.get("min_experience") is not None:
        exp_parts.append(f"{state['min_experience']}+ years")
    experience_summary = " · ".join(exp_parts) if exp_parts else "Not specified"

    limitations: List[str] = []
    if demand.total_postings == 0:
        limitations.append("Zero matching live postings were available from the jobs API for this query/credential configuration.")
    elif demand.total_postings < 15:
        limitations.append(f"Small sample size ({demand.total_postings} unique postings); treat insights as directional.")
    if comp.salary_disclosure_percentage < 30.0:
        limitations.append(
            f"Only {comp.salary_disclosure_percentage}% of postings disclosed salary figures ({comp.sample_size}/{demand.total_postings})."
        )
    if demand.dated_postings_count < demand.total_postings:
        limitations.append(
            f"{demand.total_postings - demand.dated_postings_count} postings lacked machine-readable creation timestamps."
        )
    limitations.append("Job board postings reflect advertised openings rather than passive candidate supply.")

    dedup_stats = DeduplicationStats(**(state.get("deduplication_stats") or {}))
    attempts = [SearchAttemptRecord(**a) for a in (state.get("search_attempts_history") or [])]
    batches_processed = len(state.get("batch_results") or [])

    run_notes_obj = RunNotes(
        questions_asked=list(state.get("clarification_questions") or []),
        answers_received=dict(state.get("clarification_answers") or {}),
        search_attempts=attempts,
        total_fetched=dedup_stats.total_fetched or len(state.get("job_postings") or []),
        unique_postings=demand.total_postings,
        deduplication=dedup_stats,
        assumptions=comp.assumptions,
        errors=list(state.get("errors") or []),
        warnings=warnings,
        batch_processing_used=bool(state.get("batch_processing_used", False)),
        batches_processed=batches_processed,
    )

    evidence_models = [
        JobPostingNormalized(**p) for p in (state.get("deduplicated_postings") or [])
    ]

    from app.services.adzuna_service import get_job_provider

    active_source = get_job_provider().provider_name
    evidence_sources = {
        p.get("source") for p in (state.get("deduplicated_postings") or []) if p.get("source")
    }
    if evidence_sources:
        active_source = ", ".join(sorted(evidence_sources))

    brief = MarketBrief(
        request_id=state.get("request_id") or "",
        thread_id=state.get("thread_id") or "",
        role=role,
        location=location,
        experience_summary=experience_summary,
        work_mode=state.get("work_mode"),
        data_source=active_source,
        generated_at=datetime.now(timezone.utc).isoformat(),
        summary=narrative.summary,
        hiring_outlook=outlook,
        hiring_outlook_explanation=outlook_expl,
        hiring_outlook_confidence=outlook_conf,
        demand=demand,
        compensation=comp,
        skills=skills,
        insights=structured_insights,
        recommendations=Recommendation(
            suggested_job_title=narrative.suggested_job_title or role,
            salary_band=narrative.salary_band,
            priority_skills=[s.skill for s in skills.top_skills[:6]],
            job_description_suggestions=narrative.job_description_suggestions,
            hiring_strategy=narrative.hiring_strategy,
        ),
        confidence=overall_conf,
        confidence_breakdown=conf_breakdown,
        limitations=limitations,
        methodology={
            "collection": "Live job postings retrieved via Adzuna Jobs API through a replaceable provider adapter and LangChain @tool interface.",
            "deduplication": "Multi-stage deduplication across external IDs, canonicalized URLs, normalized (company, title, location) tuples, and description Jaccard similarity (>= 0.80).",
            "salary_normalization": f"Disclosed salaries converted to {comp.currency} ({comp.period}) using standard work-year multipliers (2,080 hrs/yr, 260 days/yr, 12 mos/yr); missing values excluded.",
            "skills_extraction": "Canonical regex/synonym dictionary counting each skill at most once per unique posting and classifying Required vs Preferred via section cues.",
        },
        run_notes=run_notes_obj,
        evidence_count=len(evidence_models),
        evidence=evidence_models,
    )

    notes.append(f"Generated MarketBrief (outlook={outlook}, confidence={overall_conf}).")

    return {
        "market_brief": brief.model_dump(),
        "confidence": overall_conf,
        "confidence_breakdown": conf_breakdown,
        "warnings": warnings,
        "run_notes": notes,
        "execution_stage": "Validating output",
    }


def validate_output(state: MarketScoutState) -> Dict[str, Any]:
    """Node 13: Strictly validate MarketBrief Pydantic schema and render consistent Markdown."""
    raw_brief = state.get("market_brief") or {}
    errors = list(state.get("errors") or [])
    notes = list(state.get("run_notes") or [])

    try:
        validated = MarketBrief.model_validate(raw_brief)
        markdown = render_markdown_report(validated)
        notes.append("Pydantic MarketBrief validation passed and Markdown report rendered consistently.")
        return {
            "market_brief": validated.model_dump(),
            "markdown_report": markdown,
            "run_notes": notes,
            "execution_stage": "Finalizing report",
        }
    except Exception as exc:
        err_msg = f"MarketBrief Pydantic validation error: {exc}"
        errors.append(err_msg)
        notes.append(err_msg)
        return {
            "errors": errors,
            "run_notes": notes,
            "execution_status": "failed",
            "execution_stage": "Validation failed",
        }


def finalize_report(state: MarketScoutState) -> Dict[str, Any]:
    """Node 14: Finalize status and append closing run note."""
    notes = list(state.get("run_notes") or [])
    errors = list(state.get("errors") or [])
    total = int(state.get("total_postings") or 0)

    # Mark failed only if there is no market_brief at all
    has_brief = bool(state.get("market_brief"))
    status = "completed" if has_brief else "failed"
    if errors and total == 0 and has_brief:
        notes.append("Completed with upstream provider error disclosed in limitations/errors.")
    else:
        notes.append("Analysis workflow completed successfully.")

    return {
        "execution_status": status,
        "execution_stage": "Completed" if status == "completed" else "Failed",
        "run_notes": notes,
    }
