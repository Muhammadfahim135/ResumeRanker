import { useQuery } from "@tanstack/react-query"
import { Loader2, PenLine } from "lucide-react"
import { type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { useAction } from "@/lib/queries"
import type { Improvement, StoredReport } from "@/lib/types"
import { EmptyState, ErrorState, LoadingRows, Panel } from "./common"
import { ImprovementView } from "./improvement-view"

export function ImprovementRunner({ resumeId, body, query: params, controls }: { resumeId?: string; body: object; query?: { job_id?: string }; controls?: ReactNode }) {
  const query = useQuery({
    queryKey: ["improvement", resumeId, params?.job_id ?? ""],
    queryFn: ({ signal }) => api.get<StoredReport<Improvement> | null>(`/improvement/resumes/${resumeId}`, params, signal),
    enabled: !!resumeId,
  })
  const run = useAction(() => api.post(`/improvement/resumes/${resumeId}`, body), { success: "Suggestions ready" })
  return (
    <>
      <div className="mb-6 flex flex-wrap items-end gap-2">
        {controls}
        <Button disabled={!resumeId || run.isPending} onClick={() => run.mutate()}>{run.isPending && <Loader2 className="animate-spin" />}{query.data ? "Suggest again" : "Suggest improvements"}</Button>
      </div>
      {!resumeId ? <Panel><EmptyState icon={PenLine} title="No readable resume yet" /></Panel>
        : query.isPending ? <Panel flush><LoadingRows /></Panel>
        : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : query.data ? <ImprovementView key={query.data.id} resumeId={resumeId} result={query.data.result} />
        : <Panel><EmptyState icon={PenLine} title="No suggestions yet">You decide which suggestions to keep, and can edit each one.</EmptyState></Panel>}
    </>
  )
}
