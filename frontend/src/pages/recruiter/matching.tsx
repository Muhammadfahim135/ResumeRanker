import { useQuery } from "@tanstack/react-query"
import { Sparkles } from "lucide-react"
import { Link } from "react-router"
import { BarList, ChartPanel } from "@/components/charts"
import { EmptyState, ErrorState, LoadingRows, PageHeader, Panel, Score, SkillList, StageBadge } from "@/components/common"
import { CandidatePicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { useAction } from "@/lib/queries"
import type { JobMatches } from "@/lib/types"

export default function MatchingPage() {
  const { values, set } = useFilters("candidate")
  const query = useQuery({ queryKey: ["job-matches", values.candidate], queryFn: ({ signal }) => api.get<JobMatches>(`/matching/candidates/${values.candidate}/jobs`, undefined, signal), enabled: !!values.candidate })
  const add = useAction((job: string) => api.post(`/candidates/${values.candidate}/applications/${job}`), { success: "Added to the job" })
  return (
    <>
      <PageHeader title="Job matching" description="One candidate against all of your open jobs." />
      <div className="mb-6"><CandidatePicker value={values.candidate ? [values.candidate] : []} onChange={([id]) => set({ candidate: id })} /></div>
      {!values.candidate ? <Panel><EmptyState icon={Sparkles} title="Choose a candidate" /></Panel>
        : query.isPending ? <Panel flush><LoadingRows /></Panel>
        : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : !query.data.matches.length ? <Panel><EmptyState icon={Sparkles} title="No open jobs to compare with" action={<Button asChild size="sm"><Link to="/jobs/new">Create a job</Link></Button>} /></Panel>
        : (
          <div className="grid items-start gap-6 lg:grid-cols-[1.7fr_1fr]">
            <Panel title="Best matching jobs" flush>
              <ol className="divide-y">
                {query.data.matches.map((m) => (
                  <li key={m.job_id} className="space-y-2 px-5 py-4 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span><Link to={`/candidates/${values.candidate}?job=${m.job_id}`} className="font-medium hover:text-primary hover:underline">{m.title}</Link>{m.department && <span className="text-muted-foreground"> · {m.department}</span>}</span>
                      <span className="flex items-center gap-3"><Score value={m.overall_score} />{m.stage ? <StageBadge stage={m.stage} /> : <Button size="xs" variant="outline" disabled={add.isPending} onClick={() => add.mutate(m.job_id)}>Add to job</Button>}</span>
                    </div>
                    <p className="text-muted-foreground">{m.summary}</p>
                    {!!m.missing_required.length && <div className="flex flex-wrap items-center gap-2 text-[13px]"><span className="text-muted-foreground">Not found:</span><SkillList skills={m.missing_required} max={6} /></div>}
                  </li>
                ))}
              </ol>
            </Panel>
            <ChartPanel title="By department" description="Highest match in each" columns={["Department", "Highest match"]} rows={query.data.departments.map((d) => [d.department, d.best_score])}>
              <BarList max={100} format={(v) => v.toFixed(1)} items={query.data.departments.map((d) => ({ label: d.department, value: d.best_score, note: d.best_job }))} />
            </ChartPanel>
          </div>
        )}
    </>
  )
}
