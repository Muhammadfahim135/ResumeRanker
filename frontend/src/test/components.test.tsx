import { fireEvent, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { expect, test, vi } from "vitest"
import { ChartPanel } from "@/components/charts"
import { Field, SkillInput } from "@/components/fields"
import { DownloadMenu } from "@/components/download-menu"
import { MatchOverview, SignalBreakdown } from "@/components/match-breakdown"
import { fromForm, ResumeDataForm, toForm } from "@/components/resume-data-form"
import { Uploader } from "@/components/uploader"
import { WeightsEditor, weightShare } from "@/components/weights-editor"
import { setTheme, useTheme } from "@/lib/theme"
import type { MatchDetails, ResumeData, Signal } from "@/lib/types"
import { fakeApi, renderAt } from "./helpers"

const DATA: ResumeData = {
  full_name: "Ada Byron", email: "ada@example.com", phone: null, location: null, links: ["https://example.com"], headline: "Engineer", summary: null,
  skills: [{ name: "Python", category: "Languages", kind: "technical", confidence: 0.9, sections: ["skills"], evidence: "Python, SQL" }],
  experience: [{ title: "Engineer", company: "Acme", start: "2021-03", end: null, is_current: true, highlights: ["Built an API", "Cut costs by 20%"] }],
  education: [{ degree: "BSc", level: "bachelor", field: "Maths", institution: null, year: "2019" }],
  certifications: [], projects: [{ name: "Notes", description: "", highlights: [], technologies: ["SQLite"] }], languages: [{ name: "French", level: null }],
  sections_found: ["skills"], missing: ["phone"], confidence: {},
}

function Skills({ initial = [] as string[] }) {
  const [value, setValue] = useState(initial)
  return <Field label="Skills">{(p) => <SkillInput value={value} onChange={setValue} {...p} />}</Field>
}

test("skills can be typed, chosen from suggestions, pasted as a list and removed", async () => {
  fakeApi({ "GET /nlp/skills": { body: [{ name: "PostgreSQL", category: "Databases" }] } })
  renderAt("/", <Skills initial={["Python"]} />, { auth: false })
  const input = screen.getByLabelText("Skills")
  await userEvent.type(input, "postg")
  await screen.findByRole("option", { name: /PostgreSQL/ })
  await userEvent.keyboard("{ArrowDown}{Enter}")
  expect(screen.getByRole("button", { name: "Remove PostgreSQL" })).toBeInTheDocument()

  await userEvent.type(input, "python{Enter}") // already there, in another case
  expect(screen.getAllByRole("button", { name: /Remove/ })).toHaveLength(2)

  await userEvent.click(screen.getByRole("button", { name: "Remove Python" }))
  await userEvent.type(input, "{Backspace}")
  expect(screen.queryAllByRole("button", { name: /Remove/ })).toHaveLength(0)
})

test("weights show the share each part really gets", () => {
  const weights = { keyword: 10, semantic: 10, skills: 20, experience: 0, education: 0 }
  expect(weightShare(weights, "skills")).toBe(50)
  const change = vi.fn()
  renderAt("/", <WeightsEditor value={weights} onChange={change} />, { auth: false })
  const slider = screen.getByRole("slider", { name: "Experience weight" })
  slider.focus()
  fireEvent.keyDown(slider, { key: "ArrowRight" })
  expect(change).toHaveBeenCalledWith({ ...weights, experience: 5 })
})

test("shares add up to 100 after rounding", () => {
  const weights = { keyword: 15, semantic: 25, skills: 55, experience: 15, education: 10 }
  expect((Object.keys(weights) as (keyof typeof weights)[]).map((k) => weightShare(weights, k))).toEqual([13, 21, 46, 12, 8])
})

test("all weights at zero is flagged", () => {
  renderAt("/", <WeightsEditor value={{ keyword: 0, semantic: 0, skills: 0, experience: 0, education: 0 }} onChange={() => {}} />, { auth: false })
  expect(screen.getByText("At least one weight must be above zero.")).toBeInTheDocument()
})

test("saving a review without edits changes nothing", () => {
  expect(fromForm(toForm(DATA), DATA)).toEqual(DATA)
})

test("corrections are validated and keep what the form does not show", async () => {
  fakeApi({ "GET /nlp/skills": { body: [] } })
  const save = vi.fn()
  renderAt("/", <ResumeDataForm data={DATA} onSave={save} onCancel={() => {}} saving={false} />, { auth: false })
  const start = screen.getByLabelText("Start")
  await userEvent.clear(start)
  await userEvent.type(start, "March 21")
  await userEvent.click(screen.getByRole("button", { name: /Save/ }))
  expect(await screen.findByText(/Use a year or year-month/)).toBeInTheDocument()
  expect(save).not.toHaveBeenCalled()

  await userEvent.clear(start)
  await userEvent.type(start, "2020")
  await userEvent.click(screen.getByRole("button", { name: /Save/ }))
  await waitFor(() => expect(save).toHaveBeenCalledOnce())
  const saved = save.mock.calls[0][0]
  expect(saved.experience[0]).toMatchObject({ start: "2020", end: null, highlights: ["Built an API", "Cut costs by 20%"] })
  expect(saved.languages).toEqual(DATA.languages)
  expect(saved.skills[0].evidence).toBe("Python, SQL")
})

const LIMITS = { "GET /resumes/limits": { body: { max_mb: 1, max_files: 3 } } }
const choose = (...files: File[]) => fireEvent.change(screen.getByLabelText("Resume files"), { target: { files } })

test("each uploaded file reports its own result", async () => {
  const resume = { id: "r1", filename: "ada.pdf", status: "parsed", error: null, candidate_name: "Ada Byron", ocr_used: true, missing: ["phone"], size_bytes: 1000 }
  const server = fakeApi({
    ...LIMITS,
    "POST /resumes": { body: { batch_id: "b1", accepted: 1, rejected: 1, files: [
      { filename: "ada.pdf", accepted: true, error: null, resume_id: "r1" },
      { filename: "copy.txt", accepted: false, error: "Duplicate: the same file as ada.pdf.", resume_id: null },
    ] } },
    "GET /resumes/batches/b1": { body: [resume] },
  })
  const processed = vi.fn()
  renderAt("/", <Uploader jobId="j1" onProcessed={processed} />, { auth: false })
  choose(new File(["%PDF"], "ada.pdf"), new File(["x"], "copy.txt"))
  expect(await screen.findByText("Duplicate: the same file as ada.pdf.")).toBeInTheDocument()
  expect(await screen.findByText(/Ada Byron · read from a scan · not found: phone/)).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Review" })).toHaveAttribute("href", "/resumes/r1")
  await waitFor(() => expect(processed).toHaveBeenCalledOnce())
  const form = server.to("POST /resumes")[0].body as FormData
  expect(form.getAll("files")).toHaveLength(2)
  expect(form.get("job_id")).toBe("j1")
})

test("files that cannot work are refused before they are sent", async () => {
  const server = fakeApi(LIMITS)
  renderAt("/", <Uploader />, { auth: false })
  choose(new File(["x"], "photo.png"), new File([], "empty.pdf"), new File([new Uint8Array(1024 * 1024 + 1)], "big.docx"))
  expect(await screen.findByText("Only PDF, DOCX and TXT files are supported.")).toBeInTheDocument()
  expect(screen.getByText("The file is empty.")).toBeInTheDocument()
  expect(screen.getByText("The file is larger than 1 MB.")).toBeInTheDocument()
  expect(server.to("POST /resumes")).toHaveLength(0)
})

test("a failed upload can be sent again, and a file that could not be read can be read again", async () => {
  let sent = 0
  let state = "failed"
  const server = fakeApi({
    ...LIMITS,
    "POST /resumes": () => (sent++ ? { body: { batch_id: "b1", accepted: 1, rejected: 0, files: [{ filename: "ada.pdf", accepted: true, error: null, resume_id: "r1" }] } }
      : { status: 503, body: { detail: "The server is busy.", code: "busy" } }),
    "GET /resumes/batches/b1": () => ({ body: [{ id: "r1", filename: "ada.pdf", status: state, error: state === "failed" ? "This PDF is damaged." : null, candidate_name: "Ada Byron", ocr_used: false, missing: [], size_bytes: 9 }] }),
    "POST /resumes/r1/reprocess": () => { state = "parsed"; return {} },
  })
  renderAt("/", <Uploader />, { auth: false })
  choose(new File(["%PDF"], "ada.pdf"))
  expect(await screen.findByText("The server is busy.")).toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: "Try again" }))
  expect(await screen.findByText("This PDF is damaged.")).toBeInTheDocument()
  expect((server.to("POST /resumes")[1].body as FormData).getAll("files")).toHaveLength(1)
  await userEvent.click(screen.getByRole("button", { name: "Try again" }))
  expect(await screen.findByText("Ada Byron")).toBeInTheDocument()
})

test("contact details are exported only when asked for", async () => {
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => {} }))
  const server = fakeApi({ "GET /reports/x": {} })
  renderAt("/", <DownloadMenu path="/reports/x" contacts />, { auth: false })
  await userEvent.click(screen.getByRole("button", { name: "Export" }))
  await userEvent.click(await screen.findByRole("menuitem", { name: "CSV file" }))
  await userEvent.click(screen.getByRole("button", { name: "Export" }))
  await userEvent.click(await screen.findByRole("menuitemcheckbox", { name: "Include contact details" }))
  await userEvent.click(screen.getByRole("menuitem", { name: "CSV file" }))
  await waitFor(() => expect(server.to("GET /reports/x")).toHaveLength(2))
  expect(server.to("GET /reports/x").map((c) => c.query.get("contacts"))).toEqual([null, "true"])
})

test("the theme follows the system until one is chosen, and the choice is kept", async () => {
  const Probe = () => { const { theme } = useTheme(); return <><p>theme: {theme}</p><button onClick={() => setTheme("dark")}>Dark</button><button onClick={() => setTheme("system")}>System</button></> }
  renderAt("/", <Probe />, { auth: false })
  expect(screen.getByText("theme: system")).toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: "Dark" }))
  expect(screen.getByText("theme: dark")).toBeInTheDocument()
  expect(document.documentElement).toHaveClass("dark")
  expect(localStorage.getItem("theme")).toBe("dark")
  await userEvent.click(screen.getByRole("button", { name: "System" }))
  expect(document.documentElement).not.toHaveClass("dark")
  expect(localStorage.getItem("theme")).toBeNull()
})

test("strengths and gaps come from the parts of the score", () => {
  const signal = (key: Signal["key"], score: number, details: object) => ({ key, label: key, score, weight: 0.2, contribution: 1, explanation: `${key} explained`, details }) as unknown as Signal
  const skill = { importance: "required", category: "x", confidence: 1, evidence: null } as const
  renderAt("/", <MatchOverview details={{
    overall: 60, matched_skills: [{ ...skill, name: "Python", shown: true }, { ...skill, name: "Docker", shown: false }],
    missing_required: [{ name: "Kafka", category: "x", related: [] }], missing_preferred: [], additional_skills: [], review_reasons: [], relevant_experience: [], summary: "",
    signals: [
      signal("semantic", 50, { evidence: [{ requirement: "Build APIs", passage: "Built APIs", strength: "strong", similarity: 0.6 }, { requirement: "Lead a team", passage: "x", strength: "weak", similarity: 0.1 }] }),
      signal("experience", 40, { relevant_years: 2, required_years: 4, dated: true }), signal("education", 100, {}),
    ],
  } as unknown as MatchDetails} />, { auth: false })
  const [strengths, gaps] = ["Strengths for this job", "Missing or worth asking about"].map((h) => within(screen.getByRole("heading", { name: h }).parentElement!))
  expect(strengths.getByText("Uses Python in the work described")).toBeInTheDocument() // Docker is only listed
  expect(strengths.getByText("Close to “Build APIs”")).toBeInTheDocument()
  expect(strengths.getByText("Education matches what the job asks for")).toBeInTheDocument()
  expect(gaps.getByText("Not found: Kafka")).toBeInTheDocument()
  expect(gaps.getByText("2 years in related roles, 4 years asked for")).toBeInTheDocument()
  expect(gaps.getByText("Nothing close to “Lead a team”")).toBeInTheDocument()
})

test("the score explanation names every part and says when one was left out", () => {
  const signal = (key: Signal["key"], label: string, score: number | null, weight: number): Signal =>
    ({ key, label, score, weight, contribution: ((score ?? 0) * weight), explanation: `${label} reason`, details: {} }) as Signal
  const signals = [signal("keyword", "Keywords", 50, 0.4), signal("semantic", "Meaning", 80, 0.6), signal("education", "Education", null, 0)]
  renderAt("/", <SignalBreakdown signals={signals} overall={68} />, { auth: false })
  expect(screen.getByText("Meaning reason")).toBeInTheDocument()
  expect(screen.getByText("Education reason")).toBeInTheDocument()
  expect(screen.getByText("Not assessed")).toBeInTheDocument()
  expect(screen.getByText("68.0 of 100")).toBeInTheDocument()
})

test("every chart can be read as a table", async () => {
  renderAt("/", <ChartPanel title="Stages" columns={["Stage", "Applications"]} rows={[["Shortlisted", 3]]}><p>chart</p></ChartPanel>, { auth: false })
  await userEvent.click(screen.getByRole("button", { name: "Show table" }))
  expect(within(screen.getByRole("table")).getByText("Shortlisted")).toBeInTheDocument()
  expect(screen.queryByText("chart")).not.toBeInTheDocument()
})
