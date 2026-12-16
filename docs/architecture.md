# Talent Market Scout — One-Page Technical Architecture Write-Up

## 1. Architecture: Graph & State Design

Talent Market Scout is orchestrated as an explicit **LangGraph `StateGraph`** (`backend/app/agents/graph.py`) backed by a fully typed `MarketScoutState` `TypedDict` (`backend/app/agents/state.py`). Rather than chaining prompts in a linear script, every stage of the workflow is an isolated node with deterministic state transitions and conditional routing:

1. **Intake & Clarity (`intake_request` → `check_request_clarity`)**: Extracts `role`, `location`, `seniority`, `min_experience`, `max_experience`, `work_mode`, `currency`, and `additional_requirements` from structured inputs or free-text prompts (using Pydantic-validated LLM extraction with a deterministic regex fallback). `route_after_clarity` inspects `is_request_clear` to skip clarification when the request is already well-specified or route to `clarify_request` when key dimensions are missing or broad (e.g., `"Engineer"`, `"Texas"`).
2. **Planning & Optional Approval (`plan_search` → `approve_search_plan`)**: Generates a `SearchPlan` (concise primary queries, alternative job titles, target skills, nearby cities, and country code). If `require_plan_approval` is enabled, `approve_search_plan` pauses so the recruiter can review or edit queries before hitting external APIs.
3. **Tool-Bound Retrieval, Deduplication & Retry Loop (`fetch_job_postings` → `deduplicate_postings` → `evaluate_posting_count` → `broaden_search`)**: The jobs API is exposed as a LangChain `@tool` (`search_jobs`) bound to the model via `llm.bind_tools([search_jobs])` and backed by a replaceable `JobProvider` interface (`AdzunaJobProvider`). Postings are deduplicated across four tiers (external ID, canonical URL, normalized `(company, title, location)`, and description Jaccard similarity `>= 0.80` at the same employer) and scored for relevance. If unique postings fall below `target_postings`, `route_after_evaluation` routes to `broaden_search` (at most `max_retries = 2`: Retry 1 expands job titles and recency to 45 days; Retry 2 expands to nearby regional hubs and 60 days).
4. **Batched Analysis & Validated Output (`analyse_market` / `analyze_batch_worker` → `merge_analysis` → `generate_market_brief` → `validate_output` → `finalize_report`)**: When more than 200 unique postings are collected, `route_after_evaluation` fans out parallel `Send("analyze_batch_worker", ...)` workers and merges via `operator.add` and `merge_batch_results`, ensuring each `posting_id` is counted once. Numeric metrics (demand, normalized compensation percentiles, once-per-posting skill frequencies, deterministic confidence rubric, and hiring outlook) are computed in Python first; the LLM only synthesizes narrative summary, insights, and recommendations constrained to those verified numbers, validated into `MarketBrief` (JSON) and rendered into consistent Markdown and PDF.

## 2. Human-in-the-Loop (HITL)

Human-in-the-loop pauses are implemented natively with LangGraph's `interrupt()` and `Command(resume=...)` over a durable checkpointer (`SqliteSaver` for local persistence across restarts, `MemorySaver` for in-memory tests, or `PostgresSaver` for multi-instance production):

- **Where it pauses**: `clarify_request` calls `interrupt({"type": "clarification", "questions": ...})` with 1–3 targeted questions (role specialization, city vs. state/country scope, or seniority). An optional second pause exists at `approve_search_plan` when plan review is toggled on.
- **How resuming works**: FastAPI persists each run under its `thread_id`. When `POST /api/analysis/{thread_id}/resume` receives the user's answers, `execution_service.py` verifies the checkpoint exists for that `thread_id` and invokes `graph.stream(Command(resume=...), config={"configurable": {"thread_id": thread_id}})`. Control returns into `clarify_request`, merges answers into state, and loops back to `check_request_clarity`—allowing graceful re-prompting if a user submits empty or vague answers like `"idk"` (capped at 2 clarification rounds).

## 3. Honest Failure Modes & Limitations

- **Adzuna salary sparsity & predicted flags**: In many regions (especially India and US postings), fewer than 40% of job ads disclose pay, and some Adzuna records carry `salary_is_predicted="1"`. When disclosure is 0%, the brief leaves compensation fields `null` rather than guessing; when predicted figures exist, they are flagged in `assumptions`.
- **Static FX & work-year assumptions**: Cross-currency normalization relies on static reference rates (`FX_TO_USD`) and standard multipliers (`2,080` hrs/yr, `260` days/yr, `12` mos/yr). Live FX volatility or country-specific bonus structures are not modeled.
- **Regex/dictionary skill extraction**: Counting canonical skill patterns once per posting avoids double-counting and merges variants (`Postgres` + `PostgreSQL`), and section cues separate Required vs. Preferred skills. However, niche domain skills outside `SKILL_CANONICAL_PATTERNS` or subtle negations ("no Python required") can be missed or misclassified.
- **Checkpointer persistence across nodes**: Local single-node deployments default to `SqliteSaver` (`talent_scout_checkpoints.db`) so paused HITL threads survive server restarts; horizontal multi-replica deployments should configure `CHECKPOINTER_TYPE=postgres`.
- **Active vs. passive market bias**: Job board postings measure *advertised hiring demand*, not total passive candidate supply.

## 4. What's Next (With More Time)

- **Multi-provider aggregation**: Implement additional `JobProvider` adapters (e.g., Greenhouse/Lever public boards, USAJOBS, Reed) to cross-validate demand and reduce single-aggregator bias.
- **Semantic skill & deduplication layer**: Combine canonical regex extraction with lightweight embedding similarity for cross-board near-duplicate detection and emerging skill discovery.
- **Live SSE streaming & PostgresSaver**: Stream LangGraph node transitions over Server-Sent Events instead of polling, and default Docker deployments to `PostgresSaver` for crash-safe HITL thread persistence.
