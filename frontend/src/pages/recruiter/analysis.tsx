import { useQuery } from "@tanstack/react-query"
import { FileSearch, Loader2 } from "lucide-react"
import { AnalysisView } from "@/components/analysis-view"
import { EmptyState, ErrorState, LoadingRows, PageHeader, Panel } from "@/components/common"
import { CandidatePicker, JobPicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { useAction, useCandidate } from "@/lib/queries"
import type { AnalysisResult, StoredReport } from "@/lib/types"

export default function AnalysisPage() {
  const { values, set } = useFilters("candidate", "job")
  const candidate = useCandidate(values.candidate || undefined)
  const resume = candidate.data?.resumes.find((r) => r.status === "parsed")
  const stored = useQuery({
    queryKey: ["analysis", resume?.id, values.job],
    queryFn: ({ signal }) => api.get<StoredReport<AnalysisResult> | null>(`/analysis/resumes/${resume!.id}`, { job_id: values.job }, signal),
    enabled: !!resume,
  })
  const run = useAction(() => api.post(`/analysis/resumes/${resume!.id}`, { job_id: values.job || null }), { success: "Analysis ready" })
  return (
    <>
      <PageHeader title="Resume analysis" description="Ten areas, each with the checks behind it. Choose a job to include how well the resume fits it." />
      <div className="mb-6 flex flex-wrap gap-2">
        <CandidatePicker value={values.candidate ? [values.candidate] : []} onChange={([id]) => set({ candidate: id })} />
        <JobPicker value={values.job} onChange={(job) => set({ job })} allLabel="No specific job" />
        <Button disabled={!resume || run.isPending} onClick={() => run.mutate()}>{run.isPending && <Loader2 className="animate-spin" />}{stored.data ? "Analyse again" : "Analyse"}</Button>
      </div>
      {!values.candidate ? <Panel><EmptyState icon={FileSearch} title="Choose a candidate to analyse" /></Panel>
        : candidate.isPending || (resume && stored.isPending) ? <Panel flush><LoadingRows rows={6} /></Panel>
        : candidate.isError || stored.isError ? <Panel><ErrorState error={candidate.error ?? stored.error} onRetry={() => { void candidate.refetch(); void stored.refetch() }} /></Panel>
        : !resume ? <Panel><EmptyState icon={FileSearch} title="This candidate has no readable resume" /></Panel>
        : stored.data ? <AnalysisView report={stored.data} />
        : <Panel><EmptyState icon={FileSearch} title="Not analysed yet">Press Analyse to check structure, wording, skills, experience and more.</EmptyState></Panel>}
    </>
  )
}
