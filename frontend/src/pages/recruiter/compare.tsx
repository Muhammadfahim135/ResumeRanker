import { useQuery } from "@tanstack/react-query"
import { Check, GitCompareArrows, Minus, Save, Trash2 } from "lucide-react"
import { type ReactNode } from "react"
import { Badge, EmptyState, ErrorState, LoadingRows, PageHeader, Panel, Score, SkillList, StageBadge } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { DownloadMenu } from "@/components/download-menu"
import { CandidateLink, CandidatePicker, JobPicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { educationLabel, formatDate, formatPeriod, formatYears, SIGNALS } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Comparison } from "@/lib/types"

interface Saved { id: string; name: string; job: { id: string; title: string } | null; candidates: { id: string; name: string }[]; created_at: string }

export default function ComparePage() {
  const { values, set } = useFilters("candidates", "job")
  const ids = values.candidates ? values.candidates.split(",") : []
  const ready = ids.length >= 2
  const body = { candidate_ids: ids, job_id: values.job || null }
  const query = useQuery({ queryKey: ["compare", ids, values.job], queryFn: () => api.post<Comparison>("/comparisons/preview", body), enabled: ready })
  const saved = useQuery({ queryKey: ["comparisons"], queryFn: ({ signal }) => api.get<Saved[]>("/comparisons", undefined, signal) })
  const save = useAction(() => api.post("/comparisons", body), { success: "Comparison saved" })
  const remove = useAction((id: string) => api.delete(`/comparisons/${id}`), { success: "Comparison deleted" })
  return (
    <>
      <PageHeader title="Compare" description="Two to five candidates next to each other. Choose a job to include match scores."
        actions={ready && <><Button variant="outline" disabled={save.isPending} onClick={() => save.mutate()}><Save /> Save</Button><DownloadMenu path="/reports/comparison" query={{ candidate_ids: ids, job_id: values.job }} /></>} />
      <div className="mb-6 flex flex-wrap gap-2">
        <CandidatePicker multiple value={ids} onChange={(v) => set({ candidates: v.join(",") })} placeholder="Choose candidates" className="sm:w-96" />
        <JobPicker value={values.job} onChange={(job) => set({ job })} allLabel="No job" />
      </div>
      {!ready ? <Panel><EmptyState icon={GitCompareArrows} title={ids.length ? "Choose at least one more candidate" : "Choose the candidates to compare"}>You can also tick them in a job's ranking.</EmptyState></Panel>
        : query.isPending ? <Panel flush><LoadingRows rows={8} /></Panel>
        : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : <Table data={query.data} />}
      {!!saved.data?.length && (
        <Panel title="Saved comparisons" flush className="mt-6">
          <ul className="divide-y">
            {saved.data.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 px-5 py-2.5 text-sm">
                <button type="button" className="min-w-0 truncate text-left font-medium hover:text-primary hover:underline" onClick={() => { set({ candidates: c.candidates.map((x) => x.id).join(","), job: c.job?.id ?? "" }); window.scrollTo({ top: 0 }) }}>{c.name}</button>
                <span className="flex shrink-0 items-center gap-2 text-[13px] text-muted-foreground">{c.job && <span className="max-sm:hidden">{c.job.title} ·</span>}{formatDate(c.created_at)}
                  <Confirm trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${c.name}`}><Trash2 /></Button>} title="Delete this comparison?" description="The candidates are not affected." action="Delete" onConfirm={() => remove.mutate(c.id)} /></span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  )
}

type Person = Comparison["candidates"][number]
const Row = ({ label, people, children }: { label: string; people: Person[]; children: (c: Person) => ReactNode }) => (
  <tr className="border-b align-top last:border-0">
    <th scope="row" className="sticky left-0 z-10 w-36 bg-card px-5 py-3 text-left font-normal text-muted-foreground">{label}</th>
    {people.map((c) => <td key={c.id} className="min-w-52 px-4 py-3">{children(c)}</td>)}
  </tr>
)

function Table({ data }: { data: Comparison }) {
  const people = data.candidates
  const skills = data.job ? data.skill_matrix.filter((s) => s.job_skill) : data.skill_matrix.slice(0, 20)
  return (
    <div className="space-y-6">
      <Panel flush>
        <div className="relative overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b"><th className="sticky left-0 z-10 bg-card"><span className="sr-only">Attribute</span></th>{people.map((c) => <th key={c.id} scope="col" className="px-4 py-4 text-left"><CandidateLink id={c.id} job={data.job?.id} className="text-[15px]">{c.name}</CandidateLink><span className="block text-[13px] font-normal text-muted-foreground">{c.headline ?? "No title found"}</span></th>)}</tr></thead>
            <tbody>
              {data.job && <Row people={people} label={`Match with ${data.job.title}`}>{(c) => c.match ? <span className="flex flex-wrap items-center gap-2"><Score value={c.match.overall_score} />{c.match.needs_review && <Badge tone="amber">Check by hand</Badge>}</span> : "Not scored"}</Row>}
              {data.job && SIGNALS.map((s) => <Row people={people} key={s.key} label={s.label}>{(c) => c.match ? <Score value={c.match.scores[s.key]} /> : "Not scored"}</Row>)}
              {data.job && <Row people={people} label="Stage">{(c) => c.match?.stage ? <StageBadge stage={c.match.stage} /> : <span className="text-muted-foreground">Not in this job</span>}</Row>}
              <Row people={people} label="Experience">{(c) => <>{formatYears(c.experience_years)}{c.match?.relevant_years != null && <span className="block text-[13px] text-muted-foreground">{formatYears(c.match.relevant_years)} in related roles</span>}</>}</Row>
              <Row people={people} label="Roles">{(c) => c.experience.length ? <ul className="space-y-1.5">{c.experience.slice(0, 4).map((e, i) => <li key={i}>{e.title ?? "Untitled role"}{e.company && `, ${e.company}`}<span className="block text-[13px] text-muted-foreground">{formatPeriod(e)}</span></li>)}</ul> : <None />}</Row>
              <Row people={people} label="Education">{(c) => c.education.length ? <ul className="space-y-1">{c.education.map((e, i) => <li key={i}>{e.degree ?? educationLabel(c.education_level)}{e.institution && <span className="block text-[13px] text-muted-foreground">{e.institution}</span>}</li>)}</ul> : <None />}</Row>
              <Row people={people} label="Projects">{(c) => c.projects.length ? <ul className="space-y-1">{c.projects.map((p) => <li key={p.name}>{p.name}{c.match?.relevant_projects.includes(p.name) && <Badge tone="green" className="ml-1.5">Related</Badge>}</li>)}</ul> : <None />}</Row>
              <Row people={people} label="Certifications">{(c) => c.certifications.length ? c.certifications.join(", ") : <None />}</Row>
              {data.job && <Row people={people} label="Required skills not found">{(c) => c.match ? <SkillList skills={c.match.missing_required} tone="red" empty="All found" /> : null}</Row>}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title={data.job ? "Skills this job asks for" : "Skills"} description={data.shared_skills.length ? `Shared by everyone here: ${data.shared_skills.join(", ")}` : "No skill is shared by all of them."} flush>
        <div className="relative overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b text-left text-[13px] text-muted-foreground"><th className="px-5 py-2 font-medium">Skill</th>{people.map((c) => <th key={c.id} className="px-4 py-2 text-center font-medium">{c.name}</th>)}</tr></thead>
            <tbody>{skills.map((s) => <tr key={s.skill} className="border-b last:border-0"><th scope="row" className="px-5 py-2 text-left font-normal">{s.skill}{s.required && <span className="text-[13px] text-muted-foreground"> (required)</span>}</th>{s.present.map((p, i) => <td key={i} className="px-4 py-2">{p ? <Check className="mx-auto size-4 text-primary" aria-label="Found" /> : <Minus className="mx-auto size-4 text-muted-foreground/60" aria-label="Not found" />}</td>)}</tr>)}</tbody>
          </table>
        </div>
      </Panel>
      <p className="text-[13px] text-muted-foreground">“Not found” means the resume does not mention it. The person may still have the skill, so ask.</p>
    </div>
  )
}
const None = () => <span className="text-muted-foreground">Not found</span>
