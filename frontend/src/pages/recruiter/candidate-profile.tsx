import { useQuery } from "@tanstack/react-query"
import { Mail, MapPin, MoreHorizontal, Pencil, Phone, Trash2 } from "lucide-react"
import { type FormEvent, useState } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { Badge, EmptyState, ErrorState, Loaded, LoadingRows, Notice, PageHeader, Panel, Score, StageBadge, SubmitButton } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { DownloadMenu } from "@/components/download-menu"
import { Field } from "@/components/fields"
import { MatchOverview, MatchSkills, RelevantRoles, SignalBreakdown } from "@/components/match-breakdown"
import { JobPicker, StageSelect } from "@/components/pickers"
import { missingLabel, ResumeDataView } from "@/components/resume-data"
import { ResumePreview } from "@/components/resume-preview"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { FileLine, Uploader } from "@/components/uploader"
import { useFilters } from "@/hooks/use-params"
import { api, ApiError } from "@/lib/api"
import { formatDate, formatDateTime, formatYears, stageLabel } from "@/lib/format"
import { useAction, useCandidate } from "@/lib/queries"
import type { CandidateDetail, HistoryItem, RankedCandidate } from "@/lib/types"

export default function CandidateProfilePage() {
  const { candidateId } = useParams()
  return <Loaded query={useCandidate(candidateId)} rows={8}>{(c) => <Content key={c.id} candidate={c} />}</Loaded>
}

function Content({ candidate }: { candidate: CandidateDetail }) {
  const navigate = useNavigate()
  const { values, set } = useFilters("job", "tab")
  const [dialog, setDialog] = useState<"edit" | "delete" | null>(null)
  const job = values.job || [...candidate.applications].sort((a, b) => (b.score ?? -1) - (a.score ?? -1))[0]?.job_id || ""
  const resume = candidate.resumes.find((r) => r.status === "parsed") ?? candidate.resumes[0]
  const remove = useAction(() => api.delete(`/candidates/${candidate.id}`), { success: "Candidate deleted", onDone: () => navigate("/candidates", { replace: true }) })
  return (
    <>
      <PageHeader title={candidate.name} back={{ to: "/candidates", label: "Candidates" }}
        description={
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1">
            {candidate.headline && <span className="text-foreground">{candidate.headline}</span>}
            <span>{formatYears(candidate.experience_years)}{candidate.experience_years !== null && " of experience"}</span>
            {candidate.location && <span className="flex items-center gap-1"><MapPin className="size-3.5" aria-hidden />{candidate.location}</span>}
            {candidate.email && <a className="flex items-center gap-1 hover:text-foreground" href={`mailto:${candidate.email}`}><Mail className="size-3.5" aria-hidden />{candidate.email}</a>}
            {candidate.phone && <span className="flex items-center gap-1"><Phone className="size-3.5" aria-hidden />{candidate.phone}</span>}
          </span>
        }
        actions={
          <>
            <DownloadMenu path={`/reports/candidates/${candidate.id}`} query={{ job_id: job }} label="Report" contacts />
            <DropdownMenu>
              <DropdownMenuTrigger asChild><Button variant="outline" size="icon" aria-label="More actions"><MoreHorizontal /></Button></DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setDialog("edit")}><Pencil /> Edit contact details</DropdownMenuItem>
                <DropdownMenuItem variant="destructive" onSelect={() => setDialog("delete")}><Trash2 /> Delete candidate</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      />
      <Confirm open={dialog === "delete"} onOpenChange={(o) => !o && setDialog(null)} title={`Delete ${candidate.name}?`} action="Delete candidate" onConfirm={() => remove.mutate()}
        description="This permanently deletes the profile, resumes, scores, notes and interview questions, and every saved comparison and assistant conversation about this person. The name is removed from your activity log. It cannot be undone." />
      <EditDialog candidate={candidate} open={dialog === "edit"} onClose={() => setDialog(null)} />
      <Tabs value={["resume", "file", "jobs", "history"].find((t) => t === values.tab) ?? "match"} onValueChange={(tab) => set({ tab: tab === "match" ? "" : tab })}>
        <div className="overflow-x-auto overflow-y-hidden [scrollbar-width:none]"><TabsList><TabsTrigger value="match">Match</TabsTrigger><TabsTrigger value="resume">Resume details</TabsTrigger><TabsTrigger value="file">Original file</TabsTrigger><TabsTrigger value="jobs">Jobs</TabsTrigger><TabsTrigger value="history">Notes and history</TabsTrigger></TabsList></div>
        <TabsContent value="match" className="mt-4">
          <div className="mb-4 flex flex-wrap items-center gap-2"><JobPicker value={job} onChange={(id) => set({ job: id })} />{job && <Tools candidate={candidate.id} job={job} />}</div>
          {resume?.status !== "parsed" ? <NoResume candidate={candidate} /> : job ? <Match candidateId={candidate.id} jobId={job} /> : <Panel><EmptyState icon={Pencil} title="Choose a job to compare with">The match is calculated for one job at a time.</EmptyState></Panel>}
        </TabsContent>
        <TabsContent value="resume" className="mt-4">
          {candidate.data && resume ? (
            <Panel title="Read from the resume" description={candidate.version_kind === "corrected" ? "Corrected by hand." : "Extracted automatically. Correct anything that was read wrongly; scores follow the corrected details."}
              actions={<Button asChild variant="outline" size="sm"><Link to={`/resumes/${resume.id}`}><Pencil /> Review and correct</Link></Button>}>
              {!!candidate.data.missing.length && <Notice className="mb-5">Not found: {candidate.data.missing.map(missingLabel).join(", ")}.</Notice>}
              <ResumeDataView data={candidate.data} />
            </Panel>
          ) : <NoResume candidate={candidate} />}
        </TabsContent>
        <TabsContent value="file" className="mt-4">
          {resume ? <ResumePreview resume={resume} /> : <NoResume candidate={candidate} />}
          {resume && <Panel title="Add a newer resume" className="mt-6"><Uploader single candidateId={candidate.id} /></Panel>}
          {candidate.resumes.length > 1 && <Panel title="All files" className="mt-6"><ul className="space-y-2 text-sm">{candidate.resumes.map((r) => <li key={r.id} className="flex justify-between gap-3"><FileLine resume={r} /><Link className="text-primary hover:underline" to={`/resumes/${r.id}`}>{formatDate(r.created_at)}</Link></li>)}</ul></Panel>}
        </TabsContent>
        <TabsContent value="jobs" className="mt-4"><JobsTab candidate={candidate} /></TabsContent>
        <TabsContent value="history" className="mt-4"><History candidate={candidate} /></TabsContent>
      </Tabs>
    </>
  )
}

const Tools = ({ candidate, job }: { candidate: string; job: string }) => (
  <span className="flex flex-wrap gap-2">
    <Button asChild variant="ghost" size="sm"><Link to={`/skill-gap?candidate=${candidate}&job=${job}`}>Skill gap</Link></Button>
    <Button asChild variant="ghost" size="sm"><Link to={`/interview?candidate=${candidate}&job=${job}`}>Interview questions</Link></Button>
    <Button asChild variant="ghost" size="sm"><Link to={`/analysis?candidate=${candidate}&job=${job}`}>Resume analysis</Link></Button>
    <Button asChild variant="ghost" size="sm"><Link to={`/matching?candidate=${candidate}`}>Other jobs</Link></Button>
  </span>
)

const NoResume = ({ candidate }: { candidate: CandidateDetail }) => (
  <Panel title="No readable resume yet" description={candidate.resumes[0]?.error ?? "Add one to see details and matches."}><Uploader single candidateId={candidate.id} /></Panel>
)

function Match({ candidateId, jobId }: { candidateId: string; jobId: string }) {
  const query = useQuery({ queryKey: ["result", jobId, candidateId], queryFn: ({ signal }) => api.get<RankedCandidate>(`/screening/jobs/${jobId}/candidates/${candidateId}`, undefined, signal) })
  const run = useAction(() => api.post(`/screening/jobs/${jobId}/run`, { candidate_ids: [candidateId] }), { success: "Score updated" })
  const add = useAction(() => api.post(`/candidates/${candidateId}/applications/${jobId}`), { success: "Added to this job" })
  if (query.isPending) return <LoadingRows />
  if (query.isError)
    return query.error instanceof ApiError && query.error.status === 409
      ? <Panel><EmptyState icon={Pencil} title="Not scored for this job yet" action={<Button size="sm" onClick={() => run.mutate()} disabled={run.isPending}>Calculate the match</Button>} /></Panel>
      : <ErrorState error={query.error} onRetry={() => query.refetch()} />
  const r = query.data
  const d = r.details!
  return (
    <div className="space-y-6">
      {r.is_stale && <Notice tone="amber"><span className="flex flex-wrap items-center justify-between gap-2">The job or resume changed after this score was calculated.<Button size="sm" variant="outline" disabled={run.isPending} onClick={() => run.mutate()}>Update score</Button></span></Notice>}
      {!!d.review_reasons.length && <Notice tone="amber"><p className="font-medium">Please check by hand</p><ul className="mt-1 list-disc pl-4">{d.review_reasons.map((x) => <li key={x.code}>{x.message}</li>)}</ul></Notice>}
      <Panel><MatchOverview details={d} /></Panel>
      <div className="grid items-start gap-6 lg:grid-cols-[1.5fr_1fr]">
        <Panel title="How this score was calculated" description={d.summary}><SignalBreakdown signals={d.signals} overall={r.overall_score} /></Panel>
        <div className="space-y-6">
          <Panel title="Stage" description="Only you can change this. Scores never move or reject anyone.">
            {r.status ? <StageSelect candidateId={candidateId} jobId={jobId} stage={r.status} className="w-full" size="default" /> : <Button variant="outline" className="w-full" disabled={add.isPending} onClick={() => add.mutate()}>Add to this job</Button>}
          </Panel>
          <Panel title="Skills"><MatchSkills details={d} /></Panel>
        </div>
      </div>
      <Panel title="Roles compared with this job" description="How related each role's title, tasks and skills are to the job."><RelevantRoles details={d} /></Panel>
      <p className="text-[13px] text-muted-foreground">Calculated {formatDateTime(r.screened_at)}. The score describes the match between this resume and this job description, not the person.</p>
    </div>
  )
}

function JobsTab({ candidate }: { candidate: CandidateDetail }) {
  const [job, setJob] = useState("")
  const add = useAction(() => api.post(`/candidates/${candidate.id}/applications/${job}`), { success: "Added to the job", onDone: () => setJob("") })
  const remove = useAction((id: string) => api.delete(`/candidates/${candidate.id}/applications/${id}`), { success: "Removed from the job" })
  return (
    <Panel title="Jobs this candidate is considered for" flush actions={<><JobPicker value={job} onChange={setJob} /><Button disabled={!job || add.isPending || candidate.applications.some((a) => a.job_id === job)} onClick={() => add.mutate()}>Add</Button></>}>
      {candidate.applications.length ? (
        <ul className="divide-y">
          {candidate.applications.map((a) => (
            <li key={a.job_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 text-sm">
              <span className="min-w-40 flex-1"><Link to={`/jobs/${a.job_id}`} className="font-medium hover:text-primary hover:underline">{a.job_title}</Link><span className="block text-[13px] text-muted-foreground">In this stage since {formatDate(a.status_changed_at)}</span></span>
              <Score value={a.score} />
              <StageSelect candidateId={candidate.id} jobId={a.job_id} stage={a.status} />
              <Confirm trigger={<Button variant="ghost" size="sm">Remove</Button>} title={`Remove from ${a.job_title}?`} description="The candidate stays in your list. Their stage for this job is lost." action="Remove" onConfirm={() => remove.mutate(a.job_id)} />
            </li>
          ))}
        </ul>
      ) : <EmptyState icon={Pencil} title="Not in any job yet">Choose a job above to add this candidate to its pipeline.</EmptyState>}
    </Panel>
  )
}

function History({ candidate }: { candidate: CandidateDetail }) {
  const [text, setText] = useState("")
  const query = useQuery({ queryKey: ["history", candidate.id], queryFn: ({ signal }) => api.get<HistoryItem[]>(`/candidates/${candidate.id}/history`, undefined, signal) })
  const add = useAction(() => api.post(`/candidates/${candidate.id}/notes`, { note: text }), { success: "Note added", onDone: () => setText("") })
  const describe = (h: HistoryItem) => ({
    screened: <>Scored {h.overall_score?.toFixed(1)}</>, corrected: <>Resume details corrected</>, note: <>Note</>,
    status_changed: <>{h.from_status ? <>Moved from {stageLabel(h.from_status)} to </> : <>Added as </>}{h.to_status && <StageBadge stage={h.to_status} />}</>,
  })[h.event] ?? <>{h.event}</>
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1.5fr_1fr]">
      <Panel title="History" flush>
        <Loaded query={query}>
          {(items) => items.length ? (
            <ol className="divide-y">{items.map((h) => (
              <li key={h.id} className="px-5 py-3 text-sm">
                <p className="flex flex-wrap items-center justify-between gap-2"><span className="flex flex-wrap items-center gap-1.5">{describe(h)}{h.job_title && <span className="text-muted-foreground">for {h.job_title}</span>}</span><span className="text-[13px] text-muted-foreground">{formatDateTime(h.created_at)}</span></p>
                {h.note && <p className="mt-1 whitespace-pre-line">{h.note}</p>}
              </li>
            ))}</ol>
          ) : <p className="px-5 py-8 text-center text-sm text-muted-foreground">Nothing recorded yet.</p>}
        </Loaded>
      </Panel>
      <Panel title="Add a note" description="Notes are for people. They never affect a score.">
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate() }} className="space-y-3">
          <Textarea aria-label="Note" rows={4} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
          <SubmitButton pending={add.isPending} disabled={!text.trim()}>Save note</SubmitButton>
        </form>
      </Panel>
    </div>
  )
}

function EditDialog({ candidate, open, onClose }: { candidate: CandidateDetail; open: boolean; onClose: () => void }) {
  const save = useAction((body: object) => api.patch(`/candidates/${candidate.id}`, body), { success: "Contact details saved", onDone: onClose })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    save.mutate(Object.fromEntries(["full_name", "email", "phone", "location", "headline"].map((k) => [k, (f.get(k) as string).trim() || null])))
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form onSubmit={submit}>
          <DialogHeader><DialogTitle>Edit contact details</DialogTitle><DialogDescription>These are never used for scoring.</DialogDescription></DialogHeader>
          <div className="my-5 grid gap-4 sm:grid-cols-2">
            <Field label="Full name" className="sm:col-span-2">{(p) => <Input name="full_name" required defaultValue={candidate.full_name ?? ""} {...p} />}</Field>
            <Field label="Email">{(p) => <Input name="email" type="email" defaultValue={candidate.email ?? ""} {...p} />}</Field>
            <Field label="Phone">{(p) => <Input name="phone" defaultValue={candidate.phone ?? ""} {...p} />}</Field>
            <Field label="Location">{(p) => <Input name="location" defaultValue={candidate.location ?? ""} {...p} />}</Field>
            <Field label="Current title">{(p) => <Input name="headline" defaultValue={candidate.headline ?? ""} {...p} />}</Field>
          </div>
          <DialogFooter><Badge tone="outline" className="mr-auto self-center max-sm:hidden">Added {formatDate(candidate.created_at)}</Badge><SubmitButton pending={save.isPending}>Save</SubmitButton></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
