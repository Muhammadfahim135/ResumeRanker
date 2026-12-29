import { useQuery } from "@tanstack/react-query"
import { Briefcase, Plus } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"
import { EmptyState, JobStatusBadge, Loaded, PageHeader, Pagination, Panel } from "@/components/common"
import { Choice, SearchInput } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { useDebounced, useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { formatDate, JOB_STATUSES } from "@/lib/format"
import { useJobs } from "@/lib/queries"

export default function JobsPage() {
  const { values, set, page, setPage } = useFilters("status", "department")
  const [search, setSearch] = useState("")
  const q = useDebounced(search)
  const query = useJobs({ q, status: values.status, department: values.department, page, page_size: 20 })
  const departments = useQuery({ queryKey: ["departments"], queryFn: ({ signal }) => api.get<string[]>("/jobs/departments", undefined, signal) })
  const filtered = !!(q || values.status || values.department)
  return (
    <>
      <PageHeader title="Jobs" description="Every job keeps its own requirements, weights and ranking." actions={<Button asChild><Link to="/jobs/new"><Plus /> New job</Link></Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchInput value={search} onChange={(v) => { setSearch(v); if (page > 1) setPage(1) }} placeholder="Search by title" aria-label="Search jobs" />
        <Choice aria-label="Status" className="w-40" value={values.status} onChange={(status) => set({ status })} options={JOB_STATUSES} allLabel="Any status" />
        <Choice aria-label="Department" className="w-48" value={values.department} onChange={(department) => set({ department })} allLabel="Any department" options={(departments.data ?? []).map((d) => ({ value: d, label: d }))} />
      </div>
      <Panel flush>
        <Loaded query={query}>
          {(data) => data.items.length ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-[13px] text-muted-foreground">
                      <th className="px-5 py-2.5 font-medium">Job</th><th className="px-3 py-2.5 font-medium">Status</th>
                      <th className="px-3 py-2.5 text-right font-medium">Candidates</th><th className="px-3 py-2.5 text-right font-medium max-md:hidden">Shortlisted</th>
                      <th className="px-3 py-2.5 text-right font-medium max-sm:hidden">Average match</th><th className="px-5 py-2.5 text-right font-medium max-md:hidden">Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((job) => (
                      <tr key={job.id} className="border-b last:border-0 hover:bg-surface">
                        <td className="px-5 py-3">
                          <Link to={`/jobs/${job.id}`} className="font-medium underline-offset-4 hover:text-primary hover:underline">{job.title}</Link>
                          <span className="block text-[13px] text-muted-foreground">{[job.department, job.location].filter(Boolean).join(" · ") || "No department"}</span>
                        </td>
                        <td className="px-3 py-3"><JobStatusBadge status={job.status} /></td>
                        <td className="px-3 py-3 text-right">{job.stats.candidates}</td>
                        <td className="px-3 py-3 text-right max-md:hidden">{job.stats.shortlisted}</td>
                        <td className="px-3 py-3 text-right max-sm:hidden">{job.stats.average_score?.toFixed(1) ?? <span className="text-muted-foreground">None</span>}</td>
                        <td className="px-5 py-3 text-right whitespace-nowrap text-muted-foreground max-md:hidden">{formatDate(job.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          ) : filtered ? (
            <EmptyState icon={Briefcase} title="No jobs match these filters" action={<Button variant="outline" size="sm" onClick={() => { setSearch(""); set({ status: "", department: "" }) }}>Clear filters</Button>} />
          ) : (
            <EmptyState icon={Briefcase} title="No jobs yet" action={<Button asChild size="sm"><Link to="/jobs/new">Create a job</Link></Button>}>Describe a role once, then compare every resume with it.</EmptyState>
          )}
        </Loaded>
      </Panel>
    </>
  )
}
