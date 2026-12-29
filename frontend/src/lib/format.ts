import type { EducationLevel, JobStatus, SignalKey, Stage } from "./types"

export const STAGES: { value: Stage; label: string }[] = [
  { value: "new_application", label: "New Application" },
  { value: "resume_uploaded", label: "Resume Uploaded" },
  { value: "under_review", label: "Under Review" },
  { value: "shortlisted", label: "Shortlisted" },
  { value: "interview_scheduled", label: "Interview Scheduled" },
  { value: "selected", label: "Selected" },
  { value: "rejected", label: "Rejected" },
  { value: "on_hold", label: "On Hold" },
]
export const stageLabel = (stage: string) => STAGES.find((s) => s.value === stage)?.label ?? stage

export const JOB_STATUSES: { value: JobStatus; label: string }[] = [
  { value: "draft", label: "Draft" },
  { value: "open", label: "Open" },
  { value: "paused", label: "Paused" },
  { value: "closed", label: "Closed" },
]

export const EDUCATION: { value: EducationLevel; label: string }[] = [
  { value: "none", label: "Not specified" },
  { value: "high_school", label: "High school" },
  { value: "diploma", label: "Diploma" },
  { value: "bachelor", label: "Bachelor's degree" },
  { value: "master", label: "Master's degree" },
  { value: "doctorate", label: "Doctorate" },
]
export const educationLabel = (level: string) => EDUCATION.find((e) => e.value === level)?.label ?? level

export const EMPLOYMENT_TYPES = [
  { value: "full_time", label: "Full time" },
  { value: "part_time", label: "Part time" },
  { value: "contract", label: "Contract" },
  { value: "internship", label: "Internship" },
  { value: "temporary", label: "Temporary" },
]
export const LEVELS = [
  { value: "intern", label: "Intern" },
  { value: "entry", label: "Entry level" },
  { value: "mid", label: "Mid level" },
  { value: "senior", label: "Senior" },
  { value: "lead", label: "Lead" },
]
export const optionLabel = (options: { value: string; label: string }[], value: string | null) =>
  options.find((o) => o.value === value)?.label ?? value ?? ""

export const SIGNALS: { key: SignalKey; label: string; hint: string }[] = [
  { key: "keyword", label: "Keywords", hint: "Shared vocabulary, measured with TF-IDF and cosine similarity" },
  { key: "semantic", label: "Meaning", hint: "How closely passages relate to each requirement, even in other words" },
  { key: "skills", label: "Skills", hint: "Required and preferred skills found in the resume" },
  { key: "experience", label: "Experience", hint: "Years and tasks in roles that relate to this job" },
  { key: "education", label: "Education", hint: "Degree level and field, when the job asks for them" },
]
export const signalLabel = (key: string) => SIGNALS.find((s) => s.key === key)?.label ?? key

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" })
const shortDay = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" })
const moment = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })

export const formatDate = (value: string) => day.format(new Date(value))
export const formatShortDate = (value: string) => shortDay.format(new Date(value))
export const formatDateTime = (value: string) => moment.format(new Date(value))

export function timeAgo(value: string, now = Date.now()) {
  const seconds = Math.round((now - new Date(value).getTime()) / 1000)
  if (seconds < 60) return "just now"
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  if (seconds < 7 * 86400) return `${Math.floor(seconds / 86400)} d ago`
  return formatDate(value)
}

/** "2021-03" -> "Mar 2021"; a bare year stays a year. */
export function formatMonth(value: string | null) {
  if (!value) return ""
  const [year, month] = value.split("-")
  if (!month) return year
  return new Date(Number(year), Number(month) - 1).toLocaleDateString("en-GB", { month: "short", year: "numeric" })
}
export const formatPeriod = (item: { start: string | null; end: string | null; is_current: boolean }) =>
  [formatMonth(item.start), item.is_current ? "Present" : formatMonth(item.end)].filter(Boolean).join(" to ")

export const formatYears = (years: number | null) =>
  years === null ? "Unknown" : years === 1 ? "1 year" : `${years.toLocaleString("en-GB")} years`
export const formatBytes = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
export const plural = (count: number, one: string, many = `${one}s`) => `${count.toLocaleString("en-GB")} ${count === 1 ? one : many}`
export const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("")

const ACTIONS: Record<string, string> = {
  "account.registered": "Created the account",
  "account.updated": "Updated the profile",
  "account.deleted": "Deleted an account",
  "auth.signed_in": "Signed in",
  "auth.failed": "Failed sign-in",
  "auth.password_changed": "Changed the password",
  "auth.password_reset": "Reset the password",
  "auth.reset_requested": "Asked for a password reset",
  "auth.token_reuse": "Session closed: a used token was replayed",
  "job.created": "Created a job",
  "job.updated": "Edited a job",
  "job.deleted": "Deleted a job",
  "job.status_changed": "Changed a job's status",
  "job.weights_changed": "Changed matching weights",
  "resume.uploaded": "Uploaded resumes",
  "resume.downloaded": "Downloaded a resume",
  "resume.deleted": "Deleted a resume",
  "resume.corrected": "Corrected resume details",
  "resume.improved": "Saved an improved draft",
  "screening.run": "Ran a screening",
  "candidate.created": "Added a candidate",
  "candidate.updated": "Edited a candidate",
  "candidate.deleted": "Deleted a candidate",
  "application.created": "Added a candidate to a job",
  "application.stage_changed": "Moved a candidate",
  "application.removed": "Removed a candidate from a job",
  "report.exported": "Exported a report",
  "user.created": "Created a user",
  "user.updated": "Edited a user",
  "user.deleted": "Deleted a user",
  "user.activated": "Activated a user",
  "user.deactivated": "Deactivated a user",
  "platform.settings_changed": "Changed platform settings",
}
export const actionLabel = (action: string) => ACTIONS[action] ?? action.replace(/[._]/g, " ")
