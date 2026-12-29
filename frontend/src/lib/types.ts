export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export type JobStatus = "draft" | "open" | "paused" | "closed"
export type Stage =
  | "new_application"
  | "resume_uploaded"
  | "under_review"
  | "shortlisted"
  | "interview_scheduled"
  | "selected"
  | "rejected"
  | "on_hold"
export type EducationLevel = "none" | "high_school" | "diploma" | "bachelor" | "master" | "doctorate"
export type SignalKey = "keyword" | "semantic" | "skills" | "experience" | "education"
export type Weights = Record<SignalKey, number>

export interface JobInput {
  title: string
  department: string | null
  location: string | null
  employment_type: string | null
  experience_level: string | null
  min_years: number
  max_years: number | null
  education_level: EducationLevel
  education_fields: string[]
  description: string
  responsibilities: string[]
  qualifications: string[]
  required_skills: string[]
  preferred_skills: string[]
  status: JobStatus
  weights: Weights | null
}

export interface Job extends JobInput {
  id: string
  created_at: string
  updated_at: string
  stats: { candidates: number; screened: number; shortlisted: number; average_score: number | null; top_score: number | null }
}

export interface ApplicationInfo {
  job_id: string
  job_title: string
  status: Stage
  status_changed_at: string
  score: number | null
}

export interface CandidateRow {
  id: string
  name: string
  email: string | null
  phone: string | null
  location: string | null
  headline: string | null
  experience_years: number | null
  education_level: EducationLevel
  top_skills: string[]
  applications: ApplicationInfo[]
  best_score: number | null
  has_resume: boolean
  created_at: string
}

export interface Resume {
  id: string
  candidate_id: string | null
  candidate_name: string | null
  batch_id: string
  filename: string
  content_type: string
  size_bytes: number
  status: "queued" | "processing" | "parsed" | "failed"
  error: string | null
  warnings: string[]
  page_count: number | null
  ocr_used: boolean
  processing_ms: number | null
  target_job_id: string | null
  similar_candidate_id: string | null
  missing: string[]
  confidence: number | null
  created_at: string
}

export interface ResumeData {
  full_name: string | null
  email: string | null
  phone: string | null
  location: string | null
  links: string[]
  headline: string | null
  summary: string | null
  skills: {
    name: string
    category: string
    kind: "technical" | "soft"
    confidence: number
    sections: string[]
    evidence: string | null
  }[]
  experience: {
    title: string | null
    company: string | null
    start: string | null
    end: string | null
    is_current: boolean
    highlights: string[]
  }[]
  education: { degree: string | null; level: EducationLevel; field: string | null; institution: string | null; year: string | null }[]
  certifications: { name: string; issuer: string | null; year: string | null }[]
  projects: { name: string; description: string; highlights: string[]; technologies: string[] }[]
  languages: { name: string; level: string | null }[]
  sections_found: string[]
  missing: string[]
  confidence: Record<string, { score: number; reason: string }>
}

export interface CandidateDetail {
  id: string
  name: string
  full_name: string | null
  email: string | null
  phone: string | null
  location: string | null
  headline: string | null
  summary: string | null
  links: string[]
  experience_years: number | null
  education_level: EducationLevel
  created_at: string
  applications: ApplicationInfo[]
  resumes: Resume[]
  data: ResumeData | null
  version_kind: "parsed" | "corrected" | null
  version_no: number | null
}

export interface HistoryItem {
  id: string
  event: "screened" | "status_changed" | "note" | "corrected"
  job_id: string | null
  job_title: string | null
  from_status: Stage | null
  to_status: Stage | null
  overall_score: number | null
  note: string | null
  created_at: string
}

export interface SkillMatch {
  name: string
  importance: "required" | "preferred"
  category: string
  confidence: number
  evidence: string | null
  /** False when the skill is in a list but in no role, project or certificate. It then earns fewer points. */
  shown?: boolean
  /** A more specific skill that proves this one, such as AWS Lambda for AWS. */
  proven_by?: string | null
}
export interface MissingSkill {
  name: string
  category: string
  related: string[]
}

export interface Signal {
  key: SignalKey
  label: string
  score: number | null
  weight: number
  contribution: number
  explanation: string
  details: Record<string, unknown>
}

export interface Evidence {
  requirement: string
  passage: string
  section: string
  similarity: number
  strength: "strong" | "partial" | "weak"
}

export interface MatchDetails {
  overall: number
  signals: Signal[]
  matched_skills: SkillMatch[]
  missing_required: MissingSkill[]
  missing_preferred: MissingSkill[]
  additional_skills: string[]
  review_reasons: { code: string; message: string }[]
  relevant_experience: {
    title: string | null
    company: string | null
    start: string | null
    end: string | null
    is_current: boolean
    months: number | null
    relevance: number
    shared_skills: string[]
  }[]
  summary: string
}

export interface RankedCandidate {
  candidate_id: string
  name: string
  headline: string | null
  location: string | null
  resume_id: string
  rank: number | null
  overall_score: number
  scores: Record<SignalKey, number | null>
  weights: Weights
  matched_skills: string[]
  missing_required: string[]
  listed_only: string[]
  education_level: EducationLevel
  relevant_years: number | null
  summary: string
  needs_review: boolean
  review_reasons: { code: string; message: string }[]
  status: Stage | null
  is_stale: boolean
  screened_at: string
  details?: MatchDetails
}

export interface Ranking extends Page<RankedCandidate> {
  weights: Weights
  unscored: number
  is_stale: boolean
}

export interface ScreeningRun {
  id: string
  job_id: string
  job_title: string
  trigger: string
  status: string
  candidate_count: number
  average_score: number | null
  duration_ms: number | null
  weights: Weights
  created_at: string
}

export interface PipelineItem {
  candidate_id: string
  name: string
  headline: string | null
  status: Stage
  status_changed_at: string
  score: number | null
  needs_review: boolean
}

export interface SkillGap {
  candidate: { id: string; name: string }
  job: { id: string; title: string }
  matched: SkillMatch[]
  missing_required: MissingSkill[]
  missing_preferred: MissingSkill[]
  additional: { category: string; skills: string[] }[]
  coverage: { overall: number | null; required: number | null; preferred: number | null }
  counts: { required_matched: number; preferred_matched: number; required_total: number; preferred_total: number }
  categories: { category: string; matched: number; missing: number }[]
  recommended: (MissingSkill & { importance: "required" | "preferred"; reason: string | null })[]
}

export interface JobMatches {
  candidate: { id: string; name: string; headline: string | null }
  matches: {
    job_id: string
    title: string
    department: string | null
    status: JobStatus
    overall_score: number
    scores: Record<SignalKey, number | null>
    matched_skills: string[]
    missing_required: string[]
    summary: string
    stage: Stage | null
  }[]
  departments: { department: string; best_score: number; best_job: string; jobs: number }[]
}

export interface Comparison {
  id?: string
  name?: string
  job: { id: string; title: string; min_years: number } | null
  shared_skills: string[]
  skill_matrix: { skill: string; required: boolean; job_skill: boolean; present: boolean[] }[]
  candidates: {
    id: string
    name: string
    headline: string | null
    experience_years: number | null
    education_level: EducationLevel
    skills: string[]
    soft_skills: string[]
    experience: { title: string | null; company: string | null; start: string | null; end: string | null; is_current: boolean }[]
    education: { degree: string | null; field: string | null; institution: string | null }[]
    certifications: string[]
    projects: { name: string; technologies: string[] }[]
    match: {
      overall_score: number
      scores: Record<SignalKey, number | null>
      matched_skills: string[]
      missing_required: string[]
      missing_preferred: string[]
      relevant_years: number | null
      summary: string
      relevant_projects: string[]
      needs_review: boolean
      stage: Stage | null
    } | null
  }[]
}

export interface AnalysisResult {
  areas: {
    key: string
    label: string
    status: "strong" | "adequate" | "needs_work" | "missing"
    passed: number
    total: number
    checks: { label: string; passed: boolean; detail: string; advice: string | null }[]
  }[]
  strengths: string[]
  weaknesses: string[]
  recommendations: { area: string; text: string; optional: boolean }[]
  indicators: Record<string, number>
  skill_coverage: number | null
  experience_relevance: number | null
  missing_information: string[]
  match?: {
    overall_score: number
    summary: string
    job_title: string
    signals: Pick<Signal, "key" | "label" | "score" | "weight" | "explanation">[]
  }
}

export interface Improvement {
  engine: string
  notice: string | null
  job_title: string | null
  summary: { original: string | null; suggestion: string | null }
  bullets: {
    index: number
    role_index: number
    role: string
    original: string
    issues: string[]
    suggestion: string | null
    strong: boolean
  }[]
  weak_count: number
  missing_sections: { section: string; reason: string }[]
  keywords: { keyword: string; importance: "required" | "preferred" | "mentioned"; related: string[] }[]
  placeholder: string
}

export interface StoredReport<T> {
  id: string
  resume_id: string
  job_id: string | null
  engine: string
  created_at: string
  result: T
}

export type QuestionCategory = "technical" | "hr" | "behavioral" | "scenario" | "project"
export interface InterviewQuestion {
  id: string
  category: QuestionCategory
  difficulty: "foundation" | "intermediate" | "advanced"
  question: string
  based_on: string
  evaluation_criteria: string[]
  answer_guidance: string
  engine: string
}
export interface QuestionSet {
  engine: string | null
  notice: string | null
  questions: InterviewQuestion[]
}

export interface ActivityItem {
  id: string
  action: string
  actor?: string | null
  entity_type: string | null
  entity_id: string | null
  entity_label: string | null
  details: Record<string, unknown>
  created_at: string
}

export interface Dashboard {
  totals: {
    candidates: number
    candidates_this_week: number
    active_jobs: number
    jobs: number
    resumes_processed: number
    resumes_failed: number
    resumes_waiting: number
    shortlisted: number
    interviews: number
    selected: number
    average_score: number | null
    needs_review: number
  }
  pipeline: { status: Stage; count: number }[]
  top_candidates: {
    candidate_id: string
    job_id: string
    name: string
    headline: string | null
    job_title: string
    score: number
    status: Stage
    needs_review: boolean
  }[]
  active_jobs: { id: string; title: string; department: string | null; candidates: number; advanced: number; created_at: string }[]
  applications: { date: string; count: number }[]
  scores: { band: string; count: number }[]
  activity: ActivityItem[]
}

export interface Overview {
  period: { start: string; end: string }
  totals: {
    applications: number
    candidates: number
    screened: number
    average_score: number | null
    median_score: number | null
    needs_review: number
  }
  skills: { skill: string; category: string; candidates: number }[]
  skill_demand: { skill: string; jobs: number; candidates: number }[]
  scores: { band: string; count: number }[]
  signals: { key: SignalKey; average: number | null }[]
  applications: { date: string; count: number }[]
  pipeline: { status: Stage; count: number }[]
  experience: { band: string; count: number }[]
  education: { level: EducationLevel; count: number }[]
  jobs: { id: string; title: string; applications: number; average_score: number | null; advanced: number; selected: number }[]
  performance: {
    advance_rate: number | null
    average_days_to_decision: number | null
    resumes: number
    parsed: number
    failed: number
    average_processing_ms: number | null
    ocr_resumes: number
  }
}

export interface SystemOverview {
  users: { total: number; by_role: Record<string, number>; active_30_days: number; deactivated: number; unverified: number }
  jobs: { total: number; open: number }
  candidates: number
  resumes: { total: number; by_status: Record<string, number>; storage_bytes: number; average_processing_ms: number | null }
  screening: { runs: number; runs_30_days: number; results: number; average_ms: number | null }
  assistant_conversations: number
  activity: { date: string; signups: number; uploads: number }[]
  recruiters: { id: string; name: string; last_login_at: string | null; jobs: number; candidates: number; screenings: number }[]
}

export interface AssistantMessage {
  id: string
  author: "user" | "assistant"
  content: string
  payload: {
    intent: string
    columns: string[]
    rows: { cells: string[]; link: string | null }[]
    suggestions: string[]
    engine: string
    notice: string | null
  } | null
  created_at: string
}

export interface CandidatePortalProfile {
  full_name: string | null
  email: string | null
  phone: string | null
  location: string | null
  headline: string | null
  summary: string | null
  links: string[]
  education_level: EducationLevel
  experience_years: number | null
  completeness: number
  missing_fields: string[]
  resume_id: string | null
  data: ResumeData | null
  resumes: number
  resumes_ready: number
  analyses: number
}
