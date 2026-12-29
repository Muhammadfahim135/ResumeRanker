import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { FileUp, Search, UserPlus, Users } from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { Badge, EmptyState, ErrorState, Loaded, LoadingRows, Notice, PageHeader, Pagination, Panel, Score, SkillList, StageBadge, SubmitButton } from "@/components/common"
import { Choice, Field, SearchInput, SkillInput } from "@/components/fields"
import { CandidateLink, JobPicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useDebounced, useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { EDUCATION, formatYears, STAGES } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { CandidateDetail, CandidateRow, Page } from "@/lib/types"

const SORTS = [{ value: "newest", label: "Newest first" }, { value: "name", label: "Name" }, { value: "experience", label: "Most experience" }, { value: "score", label: "Highest match" }]
const YEARS = [1, 3, 5, 8].map((y) => ({ value: String(y), label: `${y}+ years` }))

export default function CandidatesPage() {
  return (
    <>
      <PageHeader title="Candidates" actions={<><AddCandidate /><Button asChild><Link to="/resumes"><FileUp /> Upload resumes</Link></Button></>} />
      <Tabs defaultValue="list">
        <TabsList><TabsTrigger value="list">All candidates</TabsTrigger><TabsTrigger value="meaning">Search by meaning</TabsTrigger></TabsList>
        <TabsContent value="list" className="mt-4"><List /></TabsContent>
        <TabsContent value="meaning" className="mt-4"><MeaningSearch /></TabsContent>
      </Tabs>
    </>
  )
}

function List() {
  const { values, set, page, setPage } = useFilters("status", "job", "min_years", "education", "sort", "skills")
  const [search, setSearch] = useState("")
  const q = useDebounced(search)
  const skills = values.skills ? values.skills.split("|") : []
  const query = useQuery({
    queryKey: ["candidates", values, q, page],
    queryFn: ({ signal }) => api.get<Page<CandidateRow>>("/candidates", { q, skills, status: values.status, job_id: values.job, min_years: values.min_years, education: values.education, sort: values.sort, page, page_size: 20 }, signal),
    placeholderData: keepPreviousData,
  })
  const filtered = !!(q || skills.length || values.status || values.job || values.min_years || values.education)
  return (
    <>
      <div className="mb-4 flex flex-wrap items-start gap-2">
        <SearchInput value={search} onChange={setSearch} placeholder="Search by name or title" aria-label="Search candidates" className="sm:w-52" />
        <div className="w-full sm:w-72"><SkillInput aria-label="Skills" placeholder="Has these skills" value={skills} onChange={(v) => set({ skills: v.join("|") })} /></div>
        <JobPicker value={values.job} onChange={(job) => set({ job })} allLabel="Any job" className="sm:w-48" />
        <Choice aria-label="Stage" className="w-40" value={values.status} onChange={(status) => set({ status })} options={STAGES} allLabel="Any stage" />
        <Choice aria-label="Experience" className="w-40" value={values.min_years} onChange={(min_years) => set({ min_years })} options={YEARS} allLabel="Any experience" />
        <Choice aria-label="Education" className="w-44" value={values.education} onChange={(education) => set({ education })} options={EDUCATION.slice(1).map((e) => ({ ...e, label: `${e.label} or higher` }))} allLabel="Any education" />
        <Choice aria-label="Sort by" className="w-40" value={values.sort || "newest"} onChange={(sort) => set({ sort: sort === "newest" ? "" : sort })} options={SORTS} />
      </div>
      <Panel flush>
        <Loaded query={query}>
          {(data) => data.items.length ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="border-b text-left text-[13px] text-muted-foreground"><th className="px-5 py-2.5 font-medium">Candidate</th><th className="px-3 py-2.5 font-medium max-sm:hidden">Experience</th><th className="px-3 py-2.5 font-medium max-lg:hidden">Skills</th><th className="px-3 py-2.5 font-medium max-md:hidden">Jobs</th><th className="px-5 py-2.5 font-medium">Highest match</th></tr></thead>
                  <tbody>
                    {data.items.map((c) => (
                      <tr key={c.id} className="border-b align-top last:border-0 hover:bg-surface">
                        <td className="max-w-60 px-5 py-3"><CandidateLink id={c.id}>{c.name}</CandidateLink><span className="block truncate text-[13px] text-muted-foreground">{[c.headline, c.location].filter(Boolean).join(" · ") || "No title found"}</span></td>
                        <td className="px-3 py-3 whitespace-nowrap max-sm:hidden">{formatYears(c.experience_years)}</td>
                        <td className="max-w-52 px-3 py-3 max-lg:hidden 2xl:max-w-72"><SkillList skills={c.top_skills} max={4} empty={c.has_resume ? "None found" : "No resume"} /></td>
                        <td className="px-3 py-3 max-md:hidden">
                          <ul className="space-y-1.5">{c.applications.slice(0, 2).map((a) => <li key={a.job_id} className="flex items-center gap-2"><span className="max-w-32 truncate text-[13px] xl:max-w-36 2xl:max-w-40">{a.job_title}</span><StageBadge stage={a.status} /></li>)}
                            {c.applications.length > 2 && <li className="text-[13px] text-muted-foreground">and {c.applications.length - 2} more</li>}
                            {!c.applications.length && <li className="text-muted-foreground">Not in a job</li>}</ul>
                        </td>
                        <td className="px-5 py-3">{c.best_score === null ? <span className="text-muted-foreground">Not scored</span> : <Score value={c.best_score} barClass="w-12 max-lg:hidden 2xl:w-16" />}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          ) : filtered ? (
            <EmptyState icon={Users} title="No candidates match these filters" action={<Button variant="outline" size="sm" onClick={() => { setSearch(""); set({ status: "", job: "", min_years: "", education: "", skills: "" }) }}>Clear filters</Button>} />
          ) : (
            <EmptyState icon={Users} title="No candidates yet" action={<Button asChild size="sm"><Link to="/resumes">Upload resumes</Link></Button>}>Each resume you upload becomes a candidate.</EmptyState>
          )}
        </Loaded>
      </Panel>
    </>
  )
}

interface SearchResult { available: boolean; results: { candidate_id: string; name: string; headline: string | null; similarity: number; passages: { text: string; section: string; similarity: number }[] }[] }

function MeaningSearch() {
  const [text, setText] = useState("")
  const [asked, setAsked] = useState("")
  const query = useQuery({ queryKey: ["semantic", asked], queryFn: ({ signal }) => api.get<SearchResult>("/matching/search", { q: asked }, signal), enabled: !!asked })
  return (
    <>
      <form className="mb-4 flex max-w-xl gap-2" onSubmit={(e) => { e.preventDefault(); setAsked(text.trim()) }}>
        <Input className="bg-card" value={text} onChange={(e) => setText(e.target.value)} minLength={3} required placeholder="Such as: improved the speed of a checkout page" aria-label="Describe the experience you are looking for" />
        <Button type="submit"><Search /> Search</Button>
      </form>
      {!asked ? <Panel><EmptyState icon={Search} title="Describe experience in your own words">This finds passages with a similar meaning, even when the resume uses different words.</EmptyState></Panel>
        : query.isPending ? <Panel flush><LoadingRows /></Panel>
        : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : !query.data.available ? <Notice tone="amber">The language model for this search is not installed. See the setup guide.</Notice>
        : !query.data.results.length ? <Panel><EmptyState icon={Search} title="Nothing similar found">Try describing the task or the result instead of a job title.</EmptyState></Panel>
        : (
          <Panel flush>
            <ul className="divide-y">
              {query.data.results.map((r) => (
                <li key={r.candidate_id} className="px-5 py-4 text-sm">
                  <p><CandidateLink id={r.candidate_id}>{r.name}</CandidateLink><span className="text-muted-foreground"> · {r.headline ?? "No title found"}</span></p>
                  <ul className="mt-2 space-y-1.5">{r.passages.map((p, i) => <li key={i} className="flex justify-between gap-4 border-l-2 pl-3"><span>{p.text}</span><Badge tone="outline">{Math.round(p.similarity * 100)}% similar</Badge></li>)}</ul>
                </li>
              ))}
            </ul>
          </Panel>
        )}
    </>
  )
}

function AddCandidate() {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [job, setJob] = useState("")
  const add = useAction((body: object) => api.post<CandidateDetail>("/candidates", body), { success: "Candidate added", onDone: (c) => navigate(`/candidates/${c.id}`) })
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="outline"><UserPlus /> Add by hand</Button></DialogTrigger>
      <DialogContent>
        <form onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); add.mutate({ full_name: f.get("full_name"), email: f.get("email") || null, headline: f.get("headline") || null, job_id: job || null }) }}>
          <DialogHeader><DialogTitle>Add a candidate</DialogTitle><DialogDescription>For someone without a resume yet. You can add the resume to their profile later.</DialogDescription></DialogHeader>
          <div className="my-5 space-y-4">
            <Field label="Full name">{(p) => <Input name="full_name" required maxLength={160} {...p} />}</Field>
            <Field label="Email" optional>{(p) => <Input name="email" type="email" {...p} />}</Field>
            <Field label="Current title" optional>{(p) => <Input name="headline" maxLength={160} {...p} />}</Field>
            <Field label="Job" optional>{({ id }) => <JobPicker id={id} value={job} onChange={setJob} allLabel="None" className="sm:w-full" />}</Field>
          </div>
          <DialogFooter><SubmitButton pending={add.isPending}>Add candidate</SubmitButton></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
