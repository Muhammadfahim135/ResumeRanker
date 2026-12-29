import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { ArrowDown, ChevronDown, GitCompareArrows, ListFilter, ListOrdered, Loader2, RefreshCw, SlidersHorizontal } from "lucide-react"
import { Fragment, type ReactNode, useState } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { Badge, EmptyState, Loaded, Notice, PageHeader, Pagination, Panel, Score, SkillList } from "@/components/common"
import { DownloadMenu } from "@/components/download-menu"
import { Choice, Field, SearchInput } from "@/components/fields"
import { CandidateLink, JobPicker, StageSelect } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { totalWeight, weightShare, WeightsEditor } from "@/components/weights-editor"
import { useDebounced, useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { EDUCATION, educationLabel, formatYears, plural, SIGNALS, STAGES } from "@/lib/format"
import { useAction, useJob } from "@/lib/queries"
import type { Job, RankedCandidate, Ranking, ScreeningRun, Weights } from "@/lib/types"
import { cn } from "@/lib/utils"

const SORTS = [
  { value: "overall", label: "Overall match" }, ...SIGNALS.map((s) => ({ value: s.key as string, label: s.label })),
  { value: "years", label: "Relevant years" }, { value: "name", label: "Name" },
]
const YEARS = ["1", "2", "3", "5", "8", "10"].map((n) => ({ value: n, label: `${n} or more` }))
const COLUMNS = 8
const SCORES = [{ value: "80", label: "80 or higher" }, { value: "60", label: "60 or higher" }, { value: "40", label: "40 or higher" }]

export default function RankingPage() {
  const { jobId } = useParams()
  const navigate = useNavigate()
  const job = useJob(jobId)
  return (
    <>
      <PageHeader title="Ranking" description="Candidates ordered by how closely their resume matches the job. Open a name to see the reasons behind a score."
        actions={<JobPicker value={jobId ?? ""} onChange={(id) => navigate(`/jobs/${id}/ranking`)} />} />
      <Loaded query={job}>{(data) => <Content key={data.id} job={data} />}</Loaded>
    </>
  )
}

function Content({ job }: { job: Job }) {
  const navigate = useNavigate()
  const { values, set, page, setPage } = useFilters("status", "min_score", "sort", "needs_review", "pool", "skill", "min_years", "education")
  const [search, setSearch] = useState("")
  const q = useDebounced(search)
  const [chosen, setChosen] = useState<string[]>([])
  const pool = values.pool === "true"
  const [editing, setEditing] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const query = useQuery({
    queryKey: ["ranking", job.id, values, q, page],
    queryFn: ({ signal }) => api.get<Ranking>(`/screening/jobs/${job.id}/ranking`, { ...values, pool: String(pool), q, page, page_size: 25 }, signal),
    placeholderData: keepPreviousData,
  })
  const run = useAction((includePool: boolean = pool) => api.post<ScreeningRun>(`/screening/jobs/${job.id}/run`, { include_pool: includePool }), {
    success: (r) => `${plural(r.candidate_count, "candidate")} scored`,
  })
  const clear = () => { setSearch(""); set({ status: "", min_score: "", needs_review: "", skill: "", min_years: "", education: "" }) }
  const extra = [values.skill, values.min_years, values.education].filter(Boolean).length
  const filtered = !!(search || values.status || values.min_score || values.needs_review || extra)
  const sort = values.sort || "overall"
  const heading = (key: string, label: string, className?: string) => (
    <th scope="col" aria-sort={sort === key ? (key === "name" ? "ascending" : "descending") : undefined} className={cn("px-3 py-2.5 font-medium", className)}>
      <button type="button" className="inline-flex items-center gap-1 rounded hover:text-foreground" onClick={() => set({ sort: key === "overall" ? "" : key })}>
        {label}{sort === key && <ArrowDown className={cn("size-3", key === "name" && "rotate-180")} aria-hidden />}
      </button>
    </th>
  )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <SearchInput value={search} onChange={setSearch} placeholder="Search by name" aria-label="Search candidates" className="sm:w-48" />
        <Choice aria-label="Stage" className="w-40" value={values.status} onChange={(status) => set({ status })} options={STAGES} allLabel="Any stage" />
        <Choice aria-label="Lowest score" className="w-36" value={values.min_score} onChange={(min_score) => set({ min_score })} options={SCORES} allLabel="Any score" />
        <Choice aria-label="Sort by" className="w-44" value={sort} onChange={(v) => set({ sort: v === "overall" ? "" : v })} options={SORTS} />
        <Popover>
          <PopoverTrigger asChild><Button variant="outline"><ListFilter /> More filters{extra > 0 && ` (${extra})`}</Button></PopoverTrigger>
          <PopoverContent align="start" className="w-72 space-y-4">
            <Field label="Shows this skill">{(p) => <Choice value={values.skill} onChange={(skill) => set({ skill })} options={[...job.required_skills, ...job.preferred_skills].map((s) => ({ value: s, label: s }))} allLabel="Any skill" {...p} />}</Field>
            <Field label="Relevant years">{(p) => <Choice value={values.min_years} onChange={(min_years) => set({ min_years })} options={YEARS} allLabel="Any number" {...p} />}</Field>
            <Field label="Education, at least">{(p) => <Choice value={values.education} onChange={(education) => set({ education })} options={EDUCATION.slice(1)} allLabel="Any level" {...p} />}</Field>
            <p className="text-[13px] text-muted-foreground">Filters use what was found in the resume. Someone may have more than they wrote down.</p>
          </PopoverContent>
        </Popover>
        <label className="flex items-center gap-2 px-1 text-sm"><Checkbox checked={values.needs_review === "true"} onCheckedChange={(v) => set({ needs_review: v ? "true" : "" })} /> Needs a check</label>
        <label className="flex items-center gap-2 px-1 text-sm" title="Also compare people who are not in this job's pipeline"><Checkbox checked={pool} onCheckedChange={(v) => set({ pool: v ? "true" : "" })} /> Include other candidates</label>
        <span className="ml-auto flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setEditing(true)}><SlidersHorizontal /> Weights</Button>
          <DownloadMenu path={`/reports/jobs/${job.id}/ranking`} query={{ pool: String(pool) }} disabled={!query.data?.total} contacts />
          <Button onClick={() => run.mutate(pool)} disabled={run.isPending}>{run.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />} Run screening</Button>
        </span>
      </div>
      {query.data?.is_stale && (
        <Notice tone="amber"><span className="flex flex-wrap items-center justify-between gap-2">The job, its weights or the scoring rules changed after these scores were calculated.<Button size="sm" variant="outline" onClick={() => run.mutate(pool)} disabled={run.isPending}>Update scores</Button></span></Notice>
      )}
      {!!query.data?.unscored && !query.data.is_stale && <Notice>{plural(query.data.unscored, "candidate")} in this job {query.data.unscored === 1 ? "has" : "have"} no score yet, for example because there is no readable resume.</Notice>}
      <Panel flush>
        <Loaded query={query}>
          {(data) => data.items.length ? (
            <>
              <div className="relative overflow-x-auto rounded-xl">
                <table className="w-full text-sm">
                  <caption className="sr-only">Candidates for {job.title}</caption>
                  <thead>
                    <tr className="border-b text-left text-[13px] text-muted-foreground">
                      <th className="w-10 py-2.5 pl-5"><span className="sr-only">Choose to compare</span></th>
                      <th scope="col" className="px-2 py-2.5 text-right font-medium max-sm:hidden">#</th>
                      {heading("name", "Candidate")}{heading("overall", "Match")}
                      <th scope="col" className="px-3 py-2.5 font-medium max-lg:hidden">Skills</th>
                      {heading("years", "Background", "max-md:hidden")}
                      <th scope="col" className="px-3 py-2.5 font-medium max-sm:hidden">Stage</th>
                      <th className="w-11 py-2.5"><span className="sr-only">Reasons</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((c) => (
                      <Fragment key={c.candidate_id}>
                      <tr className={cn("group align-top hover:bg-surface", open !== c.candidate_id && "border-b last:border-0")}>
                        <td className="py-3.5 pl-5"><Checkbox aria-label={`Compare ${c.name}`} checked={chosen.includes(c.candidate_id)} disabled={!chosen.includes(c.candidate_id) && chosen.length >= 5} onCheckedChange={(v) => setChosen(v ? [...chosen, c.candidate_id] : chosen.filter((id) => id !== c.candidate_id))} /></td>
                        <td className="px-2 py-3 text-right text-muted-foreground max-sm:hidden">{c.rank}</td>
                        <td className="max-w-56 px-3 py-3">
                          <CandidateLink id={c.candidate_id} job={job.id}>{c.name}</CandidateLink>
                          <span className="block truncate text-[13px] text-muted-foreground">{c.headline ?? "No title found"}</span>
                          {c.needs_review && <span title={c.review_reasons.map((r) => r.message).join(" ")}><Badge tone="amber" className="mt-1">Check by hand</Badge></span>}
                        </td>
                        <td className="px-3 py-3"><Score value={c.overall_score} barClass="w-12 max-lg:hidden 2xl:w-16" /></td>
                        <td className="max-w-48 px-3 py-3 max-lg:hidden 2xl:max-w-80">
                          <SkillList skills={c.matched_skills} max={3} tone="green" empty="None of the skills found" />
                          <span className="mt-1 block truncate text-[13px] text-muted-foreground" title={c.missing_required.join(", ")}>{c.missing_required.length ? `Not found: ${c.missing_required.join(", ")}` : "All required skills found"}</span>
                        </td>
                        <td className="px-3 py-3 whitespace-nowrap max-md:hidden"><Background person={c} /></td>
                        <td className="px-3 py-3 max-sm:hidden"><Stage person={c} jobId={job.id} /></td>
                        <td className="sticky right-0 bg-card py-2.5 pr-3 group-hover:bg-surface">
                          <Button variant="ghost" size="icon-sm" aria-expanded={open === c.candidate_id} aria-label={`Reasons for the score of ${c.name}`} onClick={() => setOpen(open === c.candidate_id ? null : c.candidate_id)}>
                            <ChevronDown className={cn("transition-transform", open === c.candidate_id && "rotate-180")} />
                          </Button>
                        </td>
                      </tr>
                      {open === c.candidate_id && <tr className="border-b last:border-0"><td colSpan={COLUMNS} className="px-5 pb-5"><Reasons person={c} jobId={job.id} /></td></tr>}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          ) : filtered ? (
            <EmptyState icon={ListOrdered} title="No candidates match these filters" action={<Button variant="outline" size="sm" onClick={clear}>Clear filters</Button>} />
          ) : (
            <EmptyState icon={ListOrdered} title="No scores yet" action={
              <span className="flex flex-wrap justify-center gap-2">
                <Button asChild size="sm"><Link to={`/jobs/${job.id}?tab=upload`}>Add resumes</Link></Button>
                <Button size="sm" variant="outline" disabled={run.isPending} onClick={() => { set({ pool: "true" }); run.mutate(true) }}>{run.isPending && <Loader2 className="animate-spin" />} Score everyone on file</Button>
              </span>
            }>Add resumes to this job, or see how the candidates you already have compare with it.</EmptyState>
          )}
        </Loaded>
      </Panel>
      <p className="text-[13px] text-muted-foreground">Scores compare a resume with this job description. They do not measure a person's ability, and no one is rejected automatically. Names, contact details and personal characteristics are left out of the calculation.</p>
      {chosen.length > 0 && (
        <div className="sticky bottom-4 mx-auto flex w-fit items-center gap-3 rounded-xl border bg-card px-4 py-2.5 text-sm shadow-lg">
          {plural(chosen.length, "candidate")} chosen
          <Button size="sm" disabled={chosen.length < 2} onClick={() => navigate(`/compare?candidates=${chosen.join(",")}&job=${job.id}`)}><GitCompareArrows /> Compare</Button>
          <Button size="sm" variant="ghost" onClick={() => setChosen([])}>Clear</Button>
        </div>
      )}
      {query.data && <WeightsSheet open={editing} onOpenChange={setEditing} job={job} current={query.data.weights} onSaved={() => run.mutate(pool)} />}
    </div>
  )
}

function Background({ person }: { person: RankedCandidate }) {
  return (
    <>
      <span className="block">{person.relevant_years === null ? "Years unknown" : `${formatYears(person.relevant_years)} relevant`}</span>
      <span className="block text-[13px] text-muted-foreground">{person.education_level === "none" ? "No degree found" : educationLabel(person.education_level)}</span>
    </>
  )
}

const Stage = ({ person, jobId }: { person: RankedCandidate; jobId: string }) =>
  person.status ? <StageSelect candidateId={person.candidate_id} jobId={jobId} stage={person.status} /> : <AddToJob candidateId={person.candidate_id} jobId={jobId} />

/** Why someone has this score, including the columns that small screens leave out. */
function Reasons({ person: c, jobId }: { person: RankedCandidate; jobId: string }) {
  const block = (title: string, content: ReactNode, className?: string) => <div className={className}><p className="mb-1.5 text-[13px] text-muted-foreground">{title}</p>{content}</div>
  return (
    <div className="space-y-4 rounded-lg bg-surface p-4">
      <p>{c.summary}</p>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-5">
        {SIGNALS.map((s) => (
          <div key={s.key} title={s.hint}>
            <dt className="text-[13px] text-muted-foreground">{s.label}</dt>
            <dd className="mt-0.5">{c.scores[s.key] === null ? <span className="text-muted-foreground">Not assessed</span> : <Score value={c.scores[s.key]} bar={false} className="[&>span]:w-auto" />}</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-4 sm:grid-cols-2">
        {block("Skills found", <SkillList skills={c.matched_skills} tone="green" />)}
        {block("Required, not found", <SkillList skills={c.missing_required} tone="red" />)}
        {!!c.listed_only.length && block("Only listed, not in the work described", <SkillList skills={c.listed_only} />)}
        {block("Background", <Background person={c} />, "md:hidden")}
        {block("Stage", <Stage person={c} jobId={jobId} />, "sm:hidden")}
      </div>
      {!!c.review_reasons.length && <p className="text-warning">{c.review_reasons.map((r) => r.message).join(" ")}</p>}
      <CandidateLink id={c.candidate_id} job={jobId}>See the full explanation</CandidateLink>
    </div>
  )
}

function AddToJob({ candidateId, jobId }: { candidateId: string; jobId: string }) {
  const add = useAction(() => api.post(`/candidates/${candidateId}/applications/${jobId}`), { success: "Added to this job" })
  return <Button variant="outline" size="sm" disabled={add.isPending} onClick={() => add.mutate()}>Add to job</Button>
}

function WeightsSheet({ open, onOpenChange, job, current, onSaved }: { open: boolean; onOpenChange: (open: boolean) => void; job: Job; current: Weights; onSaved: () => void }) {
  const [weights, setWeights] = useState<Weights | null>(null)
  const value = weights ?? current
  const save = useAction((next: Weights | null) => api.put(`/jobs/${job.id}/weights`, { weights: next }), { onDone: () => { onOpenChange(false); setWeights(null); onSaved() } })
  return (
    <Sheet open={open} onOpenChange={(v) => { onOpenChange(v); if (!v) setWeights(null) }}>
      <SheetContent className="overflow-y-auto sm:max-w-md">
        <SheetHeader><SheetTitle>Matching weights</SheetTitle><SheetDescription>How much each part counts for {job.title}. A part that cannot be assessed is left out and its weight is shared among the others.</SheetDescription></SheetHeader>
        <div className="px-4"><WeightsEditor value={value} onChange={setWeights} />
          <p className="mt-5 rounded-lg bg-surface p-3 text-[13px] text-muted-foreground">Overall = {SIGNALS.map((s) => `${weightShare(value, s.key)}% ${s.label.toLowerCase()}`).join(" + ")}</p>
        </div>
        <SheetFooter>
          <Button disabled={!weights || !totalWeight(value) || save.isPending} onClick={() => save.mutate(value)}>Save and update scores</Button>
          <Button variant="outline" disabled={!job.weights || save.isPending} onClick={() => save.mutate(null)}>Use my default weights</Button>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
