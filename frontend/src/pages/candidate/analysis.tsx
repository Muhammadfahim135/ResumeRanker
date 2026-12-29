import { useQuery } from "@tanstack/react-query"
import { FileSearch, Loader2 } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"
import { AnalysisView } from "@/components/analysis-view"
import { EmptyState, ErrorState, Loaded, LoadingRows, PageHeader, Panel } from "@/components/common"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { useAction } from "@/lib/queries"
import type { AnalysisResult, StoredReport } from "@/lib/types"
import { useMyProfile } from "./overview"
import { type Target, TargetJob, targetBody } from "./target-job"

export default function MyAnalysisPage() {
  return (
    <>
      <PageHeader title="Resume analysis" description="What works and what could be clearer, with the reason for each point. It is about the document, not about you." />
      <Loaded query={useMyProfile()}>{(p) => p.resume_id ? <Content resumeId={p.resume_id} /> : <Panel><EmptyState icon={FileSearch} title="Upload a resume first" action={<Button asChild size="sm"><Link to="/my/resumes">Upload</Link></Button>} /></Panel>}</Loaded>
    </>
  )
}

function Content({ resumeId }: { resumeId: string }) {
  const [target, setTarget] = useState<Target>({ title: "", text: "" })
  const query = useQuery({ queryKey: ["analysis", resumeId, ""], queryFn: ({ signal }) => api.get<StoredReport<AnalysisResult> | null>(`/analysis/resumes/${resumeId}`, undefined, signal) })
  const run = useAction(() => api.post(`/analysis/resumes/${resumeId}`, targetBody(target)), { success: "Analysis ready" })
  return (
    <>
      <TargetJob value={target} onChange={setTarget} />
      <Button className="mb-6" disabled={run.isPending} onClick={() => run.mutate()}>{run.isPending && <Loader2 className="animate-spin" />}{query.data ? "Analyse again" : "Analyse my resume"}</Button>
      {query.isPending ? <Panel flush><LoadingRows /></Panel> : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : query.data ? <AnalysisView report={query.data} /> : <Panel><EmptyState icon={FileSearch} title="Not analysed yet">Add a job advert above to include how well your resume fits it.</EmptyState></Panel>}
    </>
  )
}
