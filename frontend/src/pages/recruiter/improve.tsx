import { PenLine } from "lucide-react"
import { EmptyState, ErrorState, LoadingRows, PageHeader, Panel } from "@/components/common"
import { ImprovementRunner } from "@/components/improvement-runner"
import { CandidatePicker, JobPicker } from "@/components/pickers"
import { useFilters } from "@/hooks/use-params"
import { useCandidate } from "@/lib/queries"

export default function ImprovePage() {
  const { values, set } = useFilters("candidate", "job")
  const candidate = useCandidate(values.candidate || undefined)
  const resume = candidate.data?.resumes.find((r) => r.status === "parsed")
  return (
    <>
      <PageHeader title="Resume improvement" description="Clearer wording for the facts already in a resume. Drafts are kept apart from the original and never change a score." />
      {!values.candidate ? <><div className="mb-6"><CandidatePicker value={[]} onChange={([id]) => set({ candidate: id })} /></div><Panel><EmptyState icon={PenLine} title="Choose a candidate" /></Panel></>
        : candidate.isPending ? <Panel flush><LoadingRows /></Panel>
        : candidate.isError ? <Panel><ErrorState error={candidate.error} onRetry={() => candidate.refetch()} /></Panel>
        : (
          <ImprovementRunner key={`${resume?.id}-${values.job}`} resumeId={resume?.id} body={{ job_id: values.job || null }} query={{ job_id: values.job }}
            controls={<><CandidatePicker value={[values.candidate]} onChange={([id]) => set({ candidate: id })} /><JobPicker value={values.job} onChange={(job) => set({ job })} allLabel="No specific job" /></>} />
        )}
    </>
  )
}
