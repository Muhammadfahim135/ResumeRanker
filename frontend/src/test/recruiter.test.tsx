import { screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"
import { AppRoutes } from "@/app"
import type { Job, RankedCandidate } from "@/lib/types"
import { fakeApi, renderAt, session } from "./helpers"

const SIGNED_IN = { "POST /auth/refresh": { body: session("recruiter") }, "GET /notifications": { body: { unread: 0, items: [] } } }
const JOB = {
  id: "j1", title: "Backend Developer", status: "open", required_skills: ["Python", "Kafka"], preferred_skills: ["Docker"], weights: null, education_level: "none", education_fields: [],
  responsibilities: [], qualifications: [], description: "", department: null, location: null, employment_type: null, experience_level: null, min_years: 0, max_years: null,
} as unknown as Job
const WEIGHTS = { keyword: 15, semantic: 25, skills: 35, experience: 15, education: 10 }
const ADA = {
  candidate_id: "c1", name: "Ada Byron", headline: "Engineer", location: null, resume_id: "r1", rank: 1, overall_score: 81.4, weights: WEIGHTS,
  scores: { keyword: 70, semantic: 80, skills: 90, experience: 60, education: null }, matched_skills: ["Python", "Docker"], missing_required: ["Kafka"], listed_only: ["Docker"],
  education_level: "bachelor", relevant_years: 4, summary: "Shows 1 of 2 required skills.", needs_review: false, review_reasons: [], status: "shortlisted", is_stale: false, screened_at: "2026-12-01T00:00:00Z",
} satisfies RankedCandidate

const ranking = (items: RankedCandidate[]) => ({ body: { items, total: items.length, page: 1, page_size: 25, weights: WEIGHTS, unscored: 0, is_stale: false } })
const ROUTES = { ...SIGNED_IN, "GET /jobs": { body: { items: [JOB], total: 1, page: 1, page_size: 100 } }, "GET /jobs/j1": { body: JOB } }

test("the ranking shows skills and background, sorts, filters and explains a score", async () => {
  const server = fakeApi({ ...ROUTES, "GET /screening/jobs/j1/ranking": ranking([ADA]) })
  renderAt("/jobs/j1/ranking", <AppRoutes />)
  const table = await screen.findByRole("table", { name: "Candidates for Backend Developer" })
  expect(within(table).getByText("Not found: Kafka")).toBeInTheDocument()
  expect(within(table).getByText("4 years relevant")).toBeInTheDocument()
  expect(within(table).getByText("Bachelor's degree")).toBeInTheDocument()

  const reasons = within(table).getByRole("button", { name: "Reasons for the score of Ada Byron" })
  await userEvent.click(reasons)
  expect(reasons).toHaveAttribute("aria-expanded", "true")
  expect(within(table).getByText("Shows 1 of 2 required skills.")).toBeInTheDocument()
  expect(within(table).getByText("Not assessed")).toBeInTheDocument() // education
  expect(within(table).getByText("Only listed, not in the work described")).toBeInTheDocument()

  const last = () => server.to("GET /screening/jobs/j1/ranking").at(-1)!.query
  await userEvent.click(within(table).getByRole("button", { name: "Background" }))
  await waitFor(() => expect(last().get("sort")).toBe("years"))
  expect(within(screen.getByRole("table")).getByRole("columnheader", { name: "Background" })).toHaveAttribute("aria-sort", "descending")
})

test("filters in the address reach the server and can be cleared", async () => {
  const server = fakeApi({ ...ROUTES, "GET /screening/jobs/j1/ranking": ranking([]) })
  renderAt("/jobs/j1/ranking?skill=Kafka&min_years=3&education=master", <AppRoutes />)
  expect(await screen.findByText("No candidates match these filters")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "More filters (3)" })).toBeInTheDocument()
  const first = server.to("GET /screening/jobs/j1/ranking")[0].query
  expect([first.get("skill"), first.get("min_years"), first.get("education")]).toEqual(["Kafka", "3", "master"])
  await userEvent.click(screen.getByRole("button", { name: "Clear filters" }))
  expect(await screen.findByText("No scores yet")).toBeInTheDocument()
})

test("a pasted advert fills in what it mentions and leaves the rest alone", async () => {
  const server = fakeApi({
    ...ROUTES,
    "GET /nlp/skills": { body: [] },
    "POST /jobs/language-check": { body: { notes: [] } },
    "POST /jobs/read-advert": { body: {
      title: "Senior Backend Engineer", location: null, employment_type: "full_time", min_years: 5, max_years: null, education_level: "bachelor", education_fields: ["Computer Science"],
      description: "We build payment software.", responsibilities: ["Design APIs", "Review code"], qualifications: [], required_skills: ["Python", "PostgreSQL"], preferred_skills: [], language_notes: [],
    } },
  })
  renderAt("/jobs/new", <AppRoutes />)
  await userEvent.type(await screen.findByLabelText(/^Location/), "Lisbon")
  await userEvent.click(screen.getByRole("button", { name: "Paste an advert" }))
  const dialog = await screen.findByRole("dialog")
  expect(within(dialog).getByRole("button", { name: "Read the advert" })).toBeDisabled()
  await userEvent.click(within(dialog).getByLabelText("Advert"))
  await userEvent.paste("Senior Backend Engineer. We build payment software in Python and PostgreSQL.")
  await userEvent.click(within(dialog).getByRole("button", { name: "Read the advert" }))
  expect(await screen.findByText(/Filled in from the advert: title, employment type, experience, education, fields of study, 2 required skills/)).toBeInTheDocument()
  expect(screen.getByLabelText("Title")).toHaveValue("Senior Backend Engineer")
  expect(screen.getByLabelText(/^Location/)).toHaveValue("Lisbon")
  expect(screen.getByLabelText("Minimum years")).toHaveValue("5")
  expect(screen.getByLabelText("Responsibilities")).toHaveValue("Design APIs\nReview code")
  expect(screen.getByRole("button", { name: "Remove PostgreSQL" })).toBeInTheDocument()
  expect(server.to("POST /jobs")).toHaveLength(0)
})
