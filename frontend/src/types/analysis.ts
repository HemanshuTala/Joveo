export type ConfidenceLevel = "HIGH" | "MEDIUM" | "LOW";
export type HiringOutlook = "Favourable" | "Competitive" | "Hard to fill";

export interface ClarificationQuestion {
  id: string;
  field: string;
  question: string;
  options: string[];
  required: boolean;
  placeholder?: string;
}

export interface SearchPlan {
  primary_queries: string[];
  alternative_titles: string[];
  target_skills: string[];
  location: string;
  country_code: string;
  nearby_locations: string[];
  work_mode?: string | null;
  date_days: number;
  target_postings: number;
  rationale: string;
}

export interface AnalysisStartPayload {
  prompt?: string;
  job_title?: string;
  location?: string;
  experience_level?: string;
  min_experience?: number;
  max_experience?: number;
  employment_type?: string;
  work_mode?: string;
  currency?: string;
  salary_period?: string;
  salary_preference?: string;
  additional_requirements?: string;
  require_plan_approval?: boolean;
}

export interface AnalysisResumePayload {
  answers: Record<string, string>;
  additional_context?: string;
  approved?: boolean;
  edited_search_plan?: Partial<SearchPlan>;
}

export interface AnalysisStatusResponse {
  thread_id: string;
  request_id: string;
  status:
    | "running"
    | "waiting_for_clarification"
    | "waiting_for_approval"
    | "completed"
    | "failed";
  execution_stage: string;
  role?: string | null;
  location?: string | null;
  clarification_questions: ClarificationQuestion[];
  search_plan?: SearchPlan | null;
  progress_notes: string[];
  warnings: string[];
  errors: string[];
  created_at?: string | null;
  updated_at?: string | null;
}

export interface JobPostingNormalized {
  posting_id: string;
  external_id?: string | null;
  title: string;
  normalized_title: string;
  company: string;
  normalized_company: string;
  location: string;
  normalized_location: string;
  description: string;
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency?: string | null;
  salary_period?: string | null;
  normalized_salary_min?: number | null;
  normalized_salary_max?: number | null;
  normalized_salary_mid?: number | null;
  salary_is_predicted: boolean;
  created_at?: string | null;
  url: string;
  canonical_url: string;
  source: string;
  contract_type?: string | null;
  category?: string | null;
  extracted_skills: string[];
  required_skills: string[];
  preferred_skills: string[];
  relevance_score: number;
}

export interface DemandAnalysis {
  total_postings: number;
  recent_7d_count: number;
  recent_30d_count: number;
  dated_postings_count: number;
  unique_employers_count: number;
  top_companies: Array<{ company: string; count: number; share_pct: number }>;
  title_distribution: Array<{ title: string; count: number; share_pct: number }>;
  location_distribution: Array<{ location: string; count: number; share_pct: number }>;
  posting_trend: Array<{ date: string; count: number }>;
  confidence: ConfidenceLevel;
}

export interface Compensation {
  currency: string;
  period: string;
  minimum_salary?: number | null;
  percentile_25?: number | null;
  median_salary?: number | null;
  percentile_75?: number | null;
  maximum_salary?: number | null;
  middle_50_range?: string | null;
  salary_disclosure_percentage: number;
  sample_size: number;
  salary_distribution: Array<{ range: string; count: number; low?: number; high?: number }>;
  assumptions: string[];
  confidence: ConfidenceLevel;
}

export interface SkillInsight {
  skill: string;
  posting_count: number;
  percentage: number;
  classification: "Required" | "Preferred" | "General";
  required_count: number;
  preferred_count: number;
}

export interface SkillsAnalysis {
  top_skills: SkillInsight[];
  total_postings_with_skills: number;
  unique_skills_detected: number;
  confidence: ConfidenceLevel;
}

export interface Insight {
  title: string;
  description: string;
  confidence: ConfidenceLevel;
  confidence_rationale: string;
  postings_count: number;
  supporting_evidence: string[];
  caveat?: string | null;
}

export interface Recommendation {
  suggested_job_title: string;
  salary_band: string;
  priority_skills: string[];
  job_description_suggestions: string[];
  hiring_strategy: string[];
}

export interface SearchAttemptRecord {
  attempt: number;
  queries: string[];
  location: string;
  country: string;
  reason: string;
  fetched_count: number;
  unique_after_dedup: number;
  broadening_strategy?: string | null;
}

export interface RunNotes {
  questions_asked: Array<Record<string, unknown>>;
  answers_received: Record<string, string>;
  search_attempts: SearchAttemptRecord[];
  total_fetched: number;
  unique_postings: number;
  deduplication: {
    total_fetched: number;
    unique_postings: number;
    duplicates_removed: number;
    irrelevant_filtered: number;
    duplicate_reasons: Record<string, number>;
  };
  assumptions: string[];
  errors: string[];
  warnings: string[];
  batch_processing_used: boolean;
  batches_processed: number;
}

export interface MarketBrief {
  request_id: string;
  thread_id: string;
  role: string;
  location: string;
  experience_summary: string;
  work_mode?: string | null;
  data_source: string;
  generated_at: string;
  summary: string;
  hiring_outlook: HiringOutlook;
  hiring_outlook_explanation: string;
  hiring_outlook_confidence: ConfidenceLevel;
  demand: DemandAnalysis;
  compensation: Compensation;
  skills: SkillsAnalysis;
  insights: Insight[];
  recommendations: Recommendation;
  confidence: ConfidenceLevel;
  confidence_breakdown: {
    overall: ConfidenceLevel;
    numeric_score: number;
    max_score: number;
    thresholds: Record<string, string>;
    factors: Record<string, string>;
    search_retries_used: number;
  };
  limitations: string[];
  methodology: Record<string, string>;
  run_notes: RunNotes;
  evidence_count: number;
  evidence: JobPostingNormalized[];
}

export interface AnalysisResultResponse {
  thread_id: string;
  request_id: string;
  status: string;
  market_brief: MarketBrief;
  markdown_report: string;
}

export interface HistoryItem {
  thread_id: string;
  request_id: string;
  role: string;
  location: string;
  postings_count: number;
  hiring_outlook?: string | null;
  confidence?: string | null;
  median_salary?: number | null;
  currency?: string | null;
  status: string;
  execution_stage: string;
  is_saved: boolean;
  created_at: string;
  updated_at: string;
}

export interface DashboardOverview {
  total_analyses: number;
  completed_analyses: number;
  job_postings_analysed: number;
  average_salary?: number | null;
  average_salary_currency?: string | null;
  roles_analysed: number;
  recent_analyses: HistoryItem[];
}

export interface HealthStatus {
  status: string;
  app_name: string;
  environment: string;
  database_connected: boolean;
  llm_configured: boolean;
  llm_provider: string;
  llm_model: string;
  adzuna_configured: boolean;
  jooble_configured?: boolean;
  jobs_configured?: boolean;
  jobs_provider?: string;
  cache_backend: string;
  checkpointer_backend: string;
}

export interface UserPreferences {
  default_currency: string;
  default_country: string;
  default_work_mode: string;
  require_plan_approval: boolean;
}
