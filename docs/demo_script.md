# Talent Market Scout — 2–3 Minute Demo Walkthrough Script

**Target Duration:** ~2 minutes 45 seconds  
**Audience:** Joveo Engineering & Product Evaluation Team

---

### 0:00 – 0:25 | Problem & Product Overview
- **Show:** Overview Dashboard (`http://localhost:5173/`)
- **Talk track:**  
  "Every recruitment campaign at Joveo starts with the same questions from a client or CSM: how many roles are open, what's the competitive pay band, which skills should the job description lead with, and how hard will it be to fill? Today CSMs research this manually across job boards. **Talent Market Scout** automates that workflow with an explicit, human-in-the-loop LangGraph agent that turns a hiring request into an evidence-backed market brief."

### 0:25 – 1:10 | Live Ambiguous Request & Human-in-the-Loop (`interrupt()` / `Command(resume=...)`)
- **Show:** Click **New Market Analysis** → select preset **"Ambiguous Request"** (or enter `"Engineer"` in `"Texas"`) → click **Start Market Research**.
- **Talk track:**  
  "Let's test an ambiguous request: `'Engineer'` in `'Texas'`. In `intake_request` and `check_request_clarity`, our LangGraph state detects that `'Engineer'` could mean backend, frontend, or mechanical, and `'Texas'` is a broad state rather than a single city hub. Rather than guessing, the graph hits LangGraph's `interrupt()` node and pauses with `waiting_for_clarification`."
- **Action:** Answer the targeted clarification questions (e.g., `Senior Backend Software Engineer`, `Austin, Texas`, `Senior (5-8 years)`) and click **Submit Answers & Resume**.
- **Talk track:**  
  "When I submit my answers, the backend calls `Command(resume=...)` using the exact same `thread_id` backed by the checkpointer. The graph resumes from the paused node, re-verifies clarity, drafts a `SearchPlan`, invokes our LangChain `@tool search_jobs` against the Adzuna Jobs API, deduplicates across URLs, IDs, and employer descriptions, and broadens up to 2 times if posting volume is below threshold."

### 1:10 – 2:00 | Evidence-Backed Market Brief & Analytics Dashboard
- **Show:** Navigate to the completed **Market Brief Dashboard** (`/analysis/result/:threadId`).
- **Talk track:**  
  "Here is the validated `MarketBrief` rendered in the analytics dashboard:
  1. **Hiring Outlook & Deterministic Confidence**: Every insight carries a `HIGH / MEDIUM / LOW` confidence tag computed by a transparent 10-point rubric—never guessed by the LLM.
  2. **Compensation Benchmarks**: Salaries are normalized to one currency and period (hourly/daily/monthly converted cleanly to annual with explicit assumptions), showing min, P25, median, P75, max, and disclosure rate.
  3. **Skills Intelligence**: Spelling variants like `Postgres` and `PostgreSQL` are merged and counted once per unique posting, separated into Required vs. Preferred.
  4. **Evidence Postings & Run Notes**: Under the Evidence tab, a CSM can inspect every single deduplicated job posting behind the numbers—with direct source links—and export JSON, consistent Markdown, or PDF."

### 2:00 – 2:45 | Code & Graph Architecture Walkthrough
- **Show:** Briefly open `backend/app/agents/graph.py`, `state.py`, `routing.py`, and `pytest` output.
- **Talk track:**  
  "Under the hood, `graph.py` defines 15 explicit LangGraph nodes with conditional edges (`route_after_clarity`, `route_after_plan`, `route_after_evaluation`), including parallel `Send()` batching when more than 200 postings are collected so we stay within context limits without double-counting. All 19 automated tests—covering HITL pause/resume, vague answers, broadening retry caps, mixed salary scales, deduplication, and >200 batching—pass cleanly. Thank you!"
