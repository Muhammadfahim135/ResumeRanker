import { Download, Loader2 } from "lucide-react"
import { type ReactNode, useState } from "react"
import { PageHeader, Panel } from "@/components/common"
import { FORMATS, useDownload } from "@/components/download-menu"
import { CandidatePicker, JobPicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"

export default function ReportsPage() {
  const [ranking, setRanking] = useState("")
  const [summary, setSummary] = useState("")
  const [person, setPerson] = useState<string[]>([])
  const [personJob, setPersonJob] = useState("")
  const [people, setPeople] = useState<string[]>([])
  const [peopleJob, setPeopleJob] = useState("")
  const [period, setPeriod] = useState({ start: "", end: "", job: "" })
  return (
    <>
      <PageHeader title="Reports" description="Every report explains how its scores were calculated. Email, phone and location are left out unless you include them, and each download is recorded in your activity log." />
      <Panel flush>
        <ul className="divide-y">
          <Report title="Ranking" description="All scored candidates for a job, with each part of the score." path={`/reports/jobs/${ranking}/ranking`} ready={!!ranking} contacts><JobPicker value={ranking} onChange={setRanking} /></Report>
          <Report title="Screening summary" description="Totals, stages and the skills candidates most often lack." path={`/reports/jobs/${summary}/summary`} ready={!!summary}><JobPicker value={summary} onChange={setSummary} /></Report>
          <Report title="Candidate" description="Resume facts and, for a chosen job, the full explanation of the match." path={`/reports/candidates/${person[0]}`} query={{ job_id: personJob }} ready={!!person.length} contacts>
            <CandidatePicker value={person} onChange={setPerson} /><JobPicker value={personJob} onChange={setPersonJob} allLabel="No job" />
          </Report>
          <Report title="Comparison" description="Two to five candidates next to each other." path="/reports/comparison" query={{ candidate_ids: people, job_id: peopleJob }} ready={people.length >= 2}>
            <CandidatePicker multiple value={people} onChange={setPeople} placeholder="Choose candidates" /><JobPicker value={peopleJob} onChange={setPeopleJob} allLabel="No job" />
          </Report>
          <Report title="Analytics" description="Applications, scores, stages and skills. Leave the dates empty for the last 90 days." path="/reports/analytics" query={{ start: period.start, end: period.end, job_id: period.job }} ready>
            <Input type="date" aria-label="From" className="w-40 bg-card" max={period.end} value={period.start} onChange={(e) => setPeriod({ ...period, start: e.target.value })} />
            <Input type="date" aria-label="To" className="w-40 bg-card" min={period.start} value={period.end} onChange={(e) => setPeriod({ ...period, end: e.target.value })} />
            <JobPicker value={period.job} onChange={(job) => setPeriod({ ...period, job })} allLabel="All jobs" />
          </Report>
        </ul>
      </Panel>
    </>
  )
}

function Report({ title, description, path, query, ready, contacts, children }: { title: string; description: string; path: string; query?: Record<string, string | string[]>; ready: boolean; contacts?: boolean; children: ReactNode }) {
  const { busy, start } = useDownload()
  const [include, setInclude] = useState(false)
  return (
    <li className="space-y-3 px-5 py-5">
      <div><h2 className="text-[15px]">{title}</h2><p className="text-sm text-muted-foreground">{description}</p></div>
      <div className="flex flex-wrap items-center gap-2">
        {children}
        {contacts && <label className="flex items-center gap-2 px-1 text-sm"><Checkbox checked={include} onCheckedChange={(v) => setInclude(v === true)} /> Include contact details</label>}
        <span className="flex gap-1.5 sm:ml-auto">
          {busy && <Loader2 className="size-4 animate-spin self-center text-muted-foreground" aria-label="Preparing" />}
          {FORMATS.map((f) => <Button key={f.value} variant="outline" size="sm" disabled={!ready || busy} title={ready ? f.label : "Choose what to report on first"} onClick={() => void start(path, { ...query, ...(include && { contacts: "true" }), format: f.value })}><Download />{f.value === "xlsx" ? "Excel" : f.value.toUpperCase()}</Button>)}
        </span>
      </div>
    </li>
  )
}
