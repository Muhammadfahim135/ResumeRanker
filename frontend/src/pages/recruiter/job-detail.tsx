import { useQuery } from "@tanstack/react-query"
import { ListOrdered, MoreHorizontal, Pencil, Trash2 } from "lucide-react"
import { type ReactNode, useState } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router"
import { Badge, EmptyState, JobStatusBadge, Loaded, PageHeader, Panel, Score, SkillList, Stat, StatRow } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { CandidateLink, StageSelect } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Uploader } from "@/components/uploader"
import { api } from "@/lib/api"
import { educationLabel, EMPLOYMENT_TYPES, formatDate, JOB_STATUSES, LEVELS, optionLabel, STAGES } from "@/lib/format"
import { useAction, useJob } from "@/lib/queries"
import type { Job, JobStatus, PipelineItem } from "@/lib/types"

export default function JobDetailPage() {
  const { jobId } = useParams()
  return <Loaded query={useJob(jobId)}>{(job) => <Content job={job} />}</Loaded>
}

function Content({ job }: { job: Job }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [removing, setRemoving] = useState(false)
  const status = useAction((s: JobStatus) => api.patch(`/jobs/${job.id}/status`, { status: s }), { success: "Status updated" })
  const remove = useAction(() => api.delete(`/jobs/${job.id}`), { success: "Job deleted", onDone: () => navigate("/jobs", { replace: true }) })
  const facts = [job.department, job.location, optionLabel(EMPLOYMENT_TYPES, job.employment_type), optionLabel(LEVELS, job.experience_level)].filter(Boolean)
  return (
    <>
      <PageHeader title={job.title} back={{ to: "/jobs", label: "Jobs" }}
        description={<span className="flex flex-wrap items-center gap-2"><JobStatusBadge status={job.status} />{facts.join(" · ")}<span>Created {formatDate(job.created_at)}</span></span>}
        actions={
          <>
            <Button asChild variant="outline"><Link to={`/jobs/${job.id}/edit`}><Pencil /> Edit</Link></Button>
            <Button asChild><Link to={`/jobs/${job.id}/ranking`}><ListOrdered /> See ranking</Link></Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild><Button variant="outline" size="icon" aria-label="More actions"><MoreHorizontal /></Button></DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                {JOB_STATUSES.filter((s) => s.value !== job.status).map((s) => <DropdownMenuItem key={s.value} onSelect={() => status.mutate(s.value)}>Mark as {s.label.toLowerCase()}</DropdownMenuItem>)}
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive" onSelect={() => setRemoving(true)}><Trash2 /> Delete job</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <Confirm open={removing} onOpenChange={setRemoving} title={`Delete ${job.title}?`} action="Delete job" onConfirm={() => remove.mutate()}
              description="This removes the job with its scores, stages, comparisons and interview questions. Candidates and their resumes stay. It cannot be undone." />
          </>
        }
      />
      <StatRow className="mb-6">
        <Stat label="Candidates" value={job.stats.candidates} />
        <Stat label="Shortlisted" value={job.stats.shortlisted} />
        <Stat label="Average match" value={job.stats.average_score?.toFixed(1) ?? "None yet"} />
        <Stat label="Highest match" value={job.stats.top_score?.toFixed(1) ?? "None yet"} />
      </StatRow>
      <Tabs defaultValue={["details", "upload"].find((t) => t === params.get("tab")) ?? "pipeline"}>
        <TabsList><TabsTrigger value="pipeline">Pipeline</TabsTrigger><TabsTrigger value="details">Details</TabsTrigger><TabsTrigger value="upload">Add resumes</TabsTrigger></TabsList>
        <TabsContent value="pipeline" className="mt-4"><Pipeline job={job} /></TabsContent>
        <TabsContent value="details" className="mt-4"><Details job={job} /></TabsContent>
        <TabsContent value="upload" className="mt-4"><Uploader jobId={job.id} /></TabsContent>
      </Tabs>
    </>
  )
}

function Pipeline({ job }: { job: Job }) {
  const query = useQuery({ queryKey: ["jobs", "pipeline", job.id], queryFn: ({ signal }) => api.get<PipelineItem[]>(`/jobs/${job.id}/pipeline`, undefined, signal) })
  return (
    <Loaded query={query}>
      {(items) => {
        if (!items.length) return <Panel><EmptyState icon={ListOrdered} title="No candidates yet">Add resumes to this job and they will appear here in their pipeline stage.</EmptyState></Panel>
        const stages = STAGES.filter((s) => items.some((i) => i.status === s.value))
        return (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {stages.map((stage) => {
              const people = items.filter((i) => i.status === stage.value)
              return (
                <section key={stage.value} className="rounded-xl bg-surface p-3" aria-label={stage.label}>
                  <h2 className="flex items-center justify-between px-1 pb-2 text-sm">{stage.label}<span className="font-normal text-muted-foreground">{people.length}</span></h2>
                  <ul className="space-y-2">
                    {people.map((p) => (
                      <li key={p.candidate_id} className="rounded-lg border bg-card p-3 text-sm">
                        <div className="flex items-start justify-between gap-2">
                          <span className="min-w-0"><CandidateLink id={p.candidate_id} job={job.id}>{p.name}</CandidateLink><span className="block truncate text-[13px] text-muted-foreground">{p.headline ?? "No title found"}</span></span>
                          <Score value={p.score} bar={false} className="shrink-0" />
                        </div>
                        <div className="mt-2.5 flex items-center justify-between gap-2">
                          <StageSelect candidateId={p.candidate_id} jobId={job.id} stage={p.status} />
                          {p.needs_review && <Badge tone="amber">Check</Badge>}
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              )
            })}
          </div>
        )
      }}
    </Loaded>
  )
}

const Row = ({ label, children }: { label: string; children: ReactNode }) => <div className="grid gap-1 py-3 text-sm sm:grid-cols-[10rem_1fr]"><dt className="text-muted-foreground">{label}</dt><dd>{children}</dd></div>
const Bullets = ({ items }: { items: string[] }) => items.length ? <ul className="list-disc space-y-1 pl-4">{items.map((i) => <li key={i}>{i}</li>)}</ul> : <span className="text-muted-foreground">Not specified</span>

function Details({ job }: { job: Job }) {
  return (
    <Panel>
      <dl className="-my-3 divide-y">
        <Row label="Required skills"><SkillList skills={job.required_skills} tone="green" empty="Not specified" /></Row>
        <Row label="Preferred skills"><SkillList skills={job.preferred_skills} empty="Not specified" /></Row>
        <Row label="Experience">{job.min_years ? `${job.min_years}${job.max_years ? ` to ${job.max_years}` : "+"} years` : "No minimum"}</Row>
        <Row label="Education">{educationLabel(job.education_level)}{!!job.education_fields.length && ` in ${job.education_fields.join(", ")}`}</Row>
        <Row label="About the role"><p className="max-w-prose leading-relaxed whitespace-pre-line">{job.description}</p></Row>
        <Row label="Responsibilities"><Bullets items={job.responsibilities} /></Row>
        <Row label="Qualifications"><Bullets items={job.qualifications} /></Row>
      </dl>
    </Panel>
  )
}
