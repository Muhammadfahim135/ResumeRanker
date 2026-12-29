import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { ClipboardCheck } from "lucide-react"
import { Link } from "react-router"
import { EmptyState, Loaded, PageHeader, Pagination, Panel } from "@/components/common"
import { DownloadMenu } from "@/components/download-menu"
import { JobPicker } from "@/components/pickers"
import { weightShare } from "@/components/weights-editor"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { formatDateTime, SIGNALS } from "@/lib/format"
import type { Page, ScreeningRun } from "@/lib/types"

const TRIGGER: Record<string, string> = { manual: "Run by you", upload: "After an upload", correction: "After a correction", demo: "Sample data" }

export default function ScreeningsPage() {
  const { values, set, page, setPage } = useFilters("job")
  const query = useQuery({ queryKey: ["screenings", values.job, page], queryFn: ({ signal }) => api.get<Page<ScreeningRun>>("/screening/runs", { job_id: values.job, page }, signal), placeholderData: keepPreviousData })
  return (
    <>
      <PageHeader title="Screening results" description="Each time candidates were scored: when, for which job and with which weights." actions={<JobPicker value={values.job} onChange={(job) => set({ job })} allLabel="All jobs" />} />
      <Panel flush>
        <Loaded query={query}>
          {(data) => data.items.length ? (
            <>
            <div className="relative overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b text-left text-[13px] text-muted-foreground"><th className="px-5 py-2.5 font-medium">Job</th><th className="px-3 py-2.5 font-medium max-md:hidden">When</th><th className="px-3 py-2.5 text-right font-medium max-sm:hidden">Candidates</th><th className="px-3 py-2.5 text-right font-medium">Average match</th><th className="px-3 py-2.5 font-medium max-lg:hidden">Weights used</th><th className="px-5 py-2.5"><span className="sr-only">Summary</span></th></tr></thead>
                <tbody>
                  {data.items.map((r) => (
                    <tr key={r.id} className="border-b last:border-0 hover:bg-surface">
                      <td className="px-5 py-3 sm:min-w-56"><Link to={`/jobs/${r.job_id}/ranking`} className="font-medium underline-offset-4 hover:text-primary hover:underline">{r.job_title}</Link><span className="block text-[13px] text-muted-foreground">{TRIGGER[r.trigger] ?? r.trigger}</span></td>
                      <td className="px-3 py-3 whitespace-nowrap text-muted-foreground max-md:hidden">{formatDateTime(r.created_at)}</td>
                      <td className="px-3 py-3 text-right max-sm:hidden">{r.candidate_count}</td>
                      <td className="px-3 py-3 text-right">{r.average_score?.toFixed(1) ?? "None"}</td>
                      <td className="min-w-44 px-3 py-3 text-[13px] max-lg:hidden text-muted-foreground">{SIGNALS.map((s) => `${s.label} ${weightShare(r.weights, s.key)}`).join(", ")}</td>
                      <td className="px-5 py-3 text-right"><DownloadMenu path={`/reports/jobs/${r.job_id}/summary`} label="Summary" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          ) : <EmptyState icon={ClipboardCheck} title="No screenings yet">Upload resumes to a job, or run a screening from its ranking.</EmptyState>}
        </Loaded>
      </Panel>
    </>
  )
}
