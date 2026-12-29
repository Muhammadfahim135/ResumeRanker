import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { FileUp, RotateCw, Trash2 } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"
import { Badge, EmptyState, Loaded, PageHeader, Pagination, Panel } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { Choice } from "@/components/fields"
import { JobPicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { FileLine, isWaiting, Uploader } from "@/components/uploader"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { timeAgo } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Page, Resume } from "@/lib/types"

const STATUSES = [{ value: "parsed", label: "Ready" }, { value: "processing", label: "Being read" }, { value: "queued", label: "Waiting" }, { value: "failed", label: "Failed" }]

export default function ResumesPage() {
  const [job, setJob] = useState("")
  return (
    <>
      <PageHeader title="Resumes" description="Upload files, then check what was read from them." />
      <Panel title="Upload" className="mb-6" actions={<label className="flex items-center gap-2 text-sm">Add to <JobPicker value={job} onChange={setJob} allLabel="No job, only store" /></label>}>
        <Uploader jobId={job || undefined} />
      </Panel>
      <ResumeTable reviewPath="/resumes" />
    </>
  )
}

export function ResumeTable({ reviewPath }: { reviewPath: string }) {
  const { values, set, page, setPage } = useFilters("status")
  const query = useQuery({
    queryKey: ["resumes", values.status, page],
    queryFn: ({ signal }) => api.get<Page<Resume>>("/resumes", { status: values.status, page }, signal),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.items.some(isWaiting) ? 2000 : false),
  })
  const retry = useAction((id: string) => api.post(`/resumes/${id}/reprocess`), { success: "Reading the file again" })
  const remove = useAction((id: string) => api.delete(`/resumes/${id}`), { success: "Resume deleted" })
  return (
    <Panel title="Uploaded files" flush actions={<Choice aria-label="Status" size="sm" className="w-36" value={values.status} onChange={(status) => set({ status })} options={STATUSES} allLabel="Any status" />}>
      <Loaded query={query}>
        {(data) => data.items.length ? (
          <>
            <ul className="divide-y">
              {data.items.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 text-sm">
                  <span className="min-w-52 flex-1"><FileLine resume={r} /><span className={r.status === "failed" ? "block text-[13px] text-destructive" : "block text-[13px] text-muted-foreground"}>{r.error ?? r.candidate_name ?? "Name not found"}</span></span>
                  {r.ocr_used && <Badge tone="outline">Scan</Badge>}
                  {!!r.missing.length && r.status === "parsed" && <Badge tone="amber">{r.missing.length} not found</Badge>}
                  <Badge tone={r.status === "parsed" ? "green" : r.status === "failed" ? "red" : "neutral"}>{STATUSES.find((s) => s.value === r.status)?.label}</Badge>
                  <span className="w-20 text-right text-[13px] text-muted-foreground">{timeAgo(r.created_at)}</span>
                  <span className="flex gap-1">
                    {r.status === "parsed" && <Button asChild variant="outline" size="sm"><Link to={`${reviewPath}/${r.id}`}>Review</Link></Button>}
                    {r.status === "failed" && <Button variant="outline" size="sm" disabled={retry.isPending} onClick={() => retry.mutate(r.id)}><RotateCw /> Try again</Button>}
                    <Confirm trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${r.filename}`} disabled={isWaiting(r)}><Trash2 /></Button>} title={`Delete ${r.filename}?`} description="The file and everything read from it are deleted, including scores based on it. It cannot be undone." action="Delete resume" onConfirm={() => remove.mutate(r.id)} />
                  </span>
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        ) : <EmptyState icon={FileUp} title={values.status ? "No files with this status" : "No resumes yet"} />}
      </Loaded>
    </Panel>
  )
}
