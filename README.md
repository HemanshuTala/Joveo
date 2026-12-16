# Talent Market Scout

**Evidence-backed hiring intelligence, powered by LangGraph, FastAPI, Adzuna Jobs API, and React.**

Talent Market Scout helps recruiters, staffing agencies, and Customer Success Managers evaluate talent demand, normalized compensation bands, core skill requirements, and hiring difficulty before launching a recruitment campaign.

---

## Key Features

- **Explicit LangGraph `StateGraph` Workflow**: 15 clearly separated nodes with typed `MarketScoutState` and conditional routing (`route_after_clarity`, `route_after_plan`, `route_after_evaluation`).
- **Human-in-the-Loop (`interrupt()` + `Command(resume=...)`)**: Automatically skips clarification for clear requests; pauses with 1–3 targeted questions when role or location is ambiguous, and resumes on the exact `thread_id`. Optional second pause lets users review and edit the search plan before fetching.
- **Real Job Data via LangChain `@tool`**: Exposes `search_jobs` bound to the LLM via a replaceable `JobProvider` adapter interface, supporting **Jooble REST API** (`JOOBLE_API_KEY`), **zero-key free public APIs (`Jobicy + Remotive + Arbeitnow`)**, and optional **Adzuna Jobs API**, with pagination, timeouts, rate limits (HTTP 429), and caching.
- **4-Tier Deduplication & Relevance Filtering**: Deduplicates by external ID, canonicalized URL, normalized `(company, title, location)`, and description Jaccard similarity (`>= 0.80`) without collapsing genuinely different roles at the same employer.
- **Intelligent Search Broadening (Max 2 Retries)**: Expands alternative job titles, date windows, and nearby tech hubs when unique postings fall below target, disclosing sample limitations honestly if results remain thin.
- **Parallel Batch Analysis (`> 200` Postings)**: Uses LangGraph's `Send()` API to analyze 50-posting batches in parallel and merges results without double-counting any posting.
- **Structured Pydantic Output & Deterministic Confidence**: Produces validated `MarketBrief` JSON, consistent Markdown, and executive PDF exports (`reportlab`) with deterministic `HIGH` / `MEDIUM` / `LOW` confidence scoring.
- **SaaS Analytics Dashboard**: Clean React + TypeScript + Tailwind + Recharts UI featuring live conversational execution tracking, KPI cards, salary histograms, skills charts, evidence inspection table, saved reports, and persistent preferences (`LangGraph Store` + SQLAlchemy).

---

## Architecture & LangGraph Workflow

```mermaid
flowchart TD
    START([START]) --> intake[intake_request]
    intake --> clarity[check_request_clarity]
    clarity -->|Ambiguous| clarify["clarify_request (interrupt)"]
    clarify -->|"Command(resume=...)"| clarity
    clarity -->|Clear| plan[plan_search]
    plan -->|Approval On| approve["approve_search_plan (interrupt)"]
    approve -->|"Command(resume=...)"| fetch
    plan -->|Approval Off| fetch["fetch_job_postings (@tool search_jobs)"]
    fetch --> dedupe[deduplicate_postings]
    dedupe --> eval[evaluate_posting_count]
    eval -->|"Insufficient & retries < 2"| broaden[broaden_search]
    broaden --> fetch
    eval -->|"<= 200 postings"| analyse[analyse_market]
    eval -->|"> 200 postings (Send API)"| worker[analyze_batch_worker]
    analyse --> merge[merge_analysis]
    worker --> merge
    merge --> brief[generate_market_brief]
    brief --> validate[validate_output]
    validate --> finalize[finalize_report]
    finalize --> END([END])
```

### Graph State (`MarketScoutState`)

Defined in `backend/app/agents/state.py`:
- **Identifiers**: `request_id`, `thread_id`
- **Hiring Scope**: `raw_request`, `role`, `location`, `seniority`, `min_experience`, `max_experience`, `work_mode`, `currency`, `salary_period`, `employment_type`, `additional_requirements`
- **HITL**: `clarification_questions`, `clarification_answers`, `clarification_round`, `is_request_clear`, `require_plan_approval`, `plan_approved`
- **Search & Retries**: `search_plan`, `search_attempt`, `max_retries`, `search_attempts_history`
- **Postings**: `job_postings`, `deduplicated_postings`, `deduplication_stats`, `total_postings`
- **Analysis**: `analysis_batches`, `batch_results` (`operator.add`), `batch_processing_used`, `demand_analysis`, `compensation_analysis`, `skills_analysis`
- **Outputs & Diagnostics**: `market_brief`, `markdown_report`, `confidence`, `confidence_breakdown`, `errors`, `warnings`, `run_notes`, `execution_status`, `execution_stage`

---

## Technology Stack

- **Backend**: Python, FastAPI, LangChain, LangGraph, Pydantic v2, SQLAlchemy 2.0, ReportLab
- **AI**: Groq (`langchain-groq`), Google Gemini (`langchain-google-genai`), or OpenAI (`langchain-openai`), structured output & tool binding
- **Job Data**: Jooble REST API (`JOOBLE_API_KEY`), zero-key free public JSON APIs (`Jobicy + Remotive + Arbeitnow`), or Adzuna Jobs API via replaceable `JobProvider` adapter
- **Persistence & Caching**: SQLite (zero-config local) or PostgreSQL, durable LangGraph `SqliteSaver` default (`MemorySaver` / `PostgresSaver` configurable), `InMemoryStore`, optional Redis cache
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Recharts, TanStack Query, React Router, Axios, Lucide Icons

---

## Setup & Installation

### 1. Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 20+ & npm
- Groq API key (`GROQ_API_KEY`), Gemini API key (`GEMINI_API_KEY`), or OpenAI API key (`OPENAI_API_KEY`)
- *(Optional)* Free [Jooble REST API key](https://jooble.org/api/about) (`JOOBLE_API_KEY`) for local city/country search, or [Adzuna Developer API credentials](https://developer.adzuna.com/) (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`). When neither is set, `JOB_PROVIDER=auto` automatically uses zero-key free public APIs (`Jobicy + Remotive + Arbeitnow`).

### 2. Backend Setup

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\python.exe -m pip install -r requirements.txt
# macOS/Linux:
# source .venv/bin/activate && pip install -r requirements.txt

cp .env.example .env
# Edit backend/.env with your GEMINI_API_KEY (or OPENAI_API_KEY) and ADZUNA_APP_ID / ADZUNA_APP_KEY
```

Start the FastAPI server:
```bash
.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
# Or via python -m:
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

### 4. Docker Compose (Optional Full Stack with PostgreSQL & Redis)

```bash
cp backend/.env.example backend/.env
# Add your API keys to backend/.env
docker compose up --build
```

---

## Environment Variables (`backend/.env`)

| Variable | Description | Default |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy DB URI (SQLite or PostgreSQL) | `sqlite:///./talent_scout.db` |
| `CHECKPOINTER_TYPE` | `sqlite` (durable local), `memory`, or `postgres` | `sqlite` |
| `LLM_PROVIDER` | `groq`, `gemini`, or `openai` | `groq` |
| `GROQ_API_KEY` | Groq API key (when `LLM_PROVIDER=groq`) | — |
| `GROQ_MODEL` | Groq model ID | `openai/gpt-oss-120b` |
| `LLM_MODEL` | Gemini model ID (when `LLM_PROVIDER=gemini`) | `gemini-3.5-flash-lite` |
| `GEMINI_API_KEY` | Google Gemini API key | — |
| `OPENAI_API_KEY` | OpenAI API key (if `LLM_PROVIDER=openai`) | — |
| `JOB_PROVIDER` | `auto`, `jooble`, `free`, or `adzuna` | `auto` |
| `JOOBLE_API_KEY` | Free Jooble REST API key (recommended for local city/country search) | — |
| `ADZUNA_APP_ID` | Optional Adzuna App ID | — |
| `ADZUNA_APP_KEY` | Optional Adzuna App Key | — |
| `ADZUNA_DEFAULT_COUNTRY` | Default 2-letter Adzuna country code | `in` |
| `TARGET_MIN_POSTINGS` | Minimum unique postings before broadening | `15` |
| `MAX_SEARCH_RETRIES` | Maximum broadening attempts | `2` |
| `BATCH_ANALYSIS_THRESHOLD` | Posting count triggering parallel `Send()` batches | `200` |
| `REDIS_URL` | Optional Redis URL for response caching | — |

---

## REST API Endpoints

- `GET /api/health` — Backend, database, LLM, Adzuna, cache, and checkpointer readiness
- `POST /api/analysis/start` — Start a new LangGraph execution (`?sync=true` optional)
- `POST /api/analysis/{thread_id}/resume` — Resume an interrupted thread with clarification answers or plan edits
- `GET /api/analysis/{thread_id}/status` — Poll live execution stage, questions, search plan, and notes
- `GET /api/analysis/{thread_id}/result` — Retrieve validated `MarketBrief` JSON and Markdown report
- `GET /api/analysis/{thread_id}/postings` — Inspect deduplicated evidence postings
- `GET /api/analysis/{thread_id}/export/{json|markdown|pdf}` — Download report exports
- `POST /api/analysis/{thread_id}/save` — Bookmark/save report
- `GET /api/analysis/history` & `GET /api/analysis/overview` — History and aggregate dashboard KPIs
- `GET /api/preferences` & `PUT /api/preferences` — Persistent workspace defaults (`LangGraph Store` + DB)

---

## Testing

Run the automated test suite (uses mocked Adzuna HTTP/tool responses and isolated SQLite test DB):

```bash
cd backend
.venv\Scripts\python.exe -m pytest -v
```

Frontend typecheck and production build:
```bash
cd frontend
npm run build
```

---

## Sample Runs

Two complete sample runs are included under `samples/`:
- `samples/clear_request/` — Clear request (`Data Analyst, Bangalore`): goes straight through without pause (`questions.json` is empty `[]`, `brief.json`, `brief.md`).
- `samples/ambiguous_request/` — Ambiguous request (`Engineer, Texas`): triggers HITL clarification pause (`questions.json`), resumes with answers, and produces `brief.json` and `brief.md`.

> Note: Both sample runs in `samples/` were generated end-to-end using live Jooble REST API postings (`greenhouse`, `workday`, `ashby`, `lever`, etc.) and live Groq (`openai/gpt-oss-120b`) synthesis (`python scripts/generate_samples.py --live`). You can also regenerate offline fixture samples with `python scripts/generate_samples.py`.

---

## Documentation

- One-page technical write-up: [docs/architecture.md](docs/architecture.md)
- 2–3 minute demo walkthrough script: [docs/demo_script.md](docs/demo_script.md)

## Known Limitations

- Live job posting retrieval requires valid `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` environment variables.
- Cross-currency conversions use static reference FX rates (`backend/app/utils/salary.py`).
- Durable checkpointing defaults to `SqliteSaver` (`./talent_scout_checkpoints.db`) so paused HITL threads survive local restarts; configure `CHECKPOINTER_TYPE=postgres` for multi-instance production deployments.
