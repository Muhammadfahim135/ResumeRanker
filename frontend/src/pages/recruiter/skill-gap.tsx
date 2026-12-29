import { useQuery } from "@tanstack/react-query"
import { Target } from "lucide-react"
import { ChartPanel, CoverageBars } from "@/components/charts"
import { Badge, EmptyState, ErrorState, LoadingRows, PageHeader, Panel, SkillList, Stat, StatRow } from "@/components/common"
import { PairPicker } from "@/components/pickers"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import type { SkillGap } from "@/lib/types"

const percent = (value: number | null) => (value === null ? "None asked for" : `${Math.round(value)}%`)

export default function SkillGapPage() {
  const { values, set } = useFilters("candidate", "job")
  const ready = !!(values.candidate && values.job)
  const query = useQuery({ queryKey: ["skill-gap", values.candidate, values.job], queryFn: ({ signal }) => api.get<SkillGap>("/skill-gap", { candidate_id: values.candidate, job_id: values.job }, signal), enabled: ready })
  return (
    <>
      <PageHeader title="Skill gap" description="Which of a job's skills the resume shows, and which it does not." />
      <PairPicker candidate={values.candidate} job={values.job} onChange={set} />
      {!ready ? <Panel><EmptyState icon={Target} title="Choose a candidate and a job" /></Panel>
        : query.isPending ? <Panel flush><LoadingRows rows={6} /></Panel>
        : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : <Content gap={query.data} />}
    </>
  )
}

function Content({ gap }: { gap: SkillGap }) {
  const { counts, coverage } = gap
  return (
    <div className="space-y-6">
      <StatRow>
        <Stat label="Required skills found" value={percent(coverage.required)} note={`${counts.required_matched} of ${counts.required_total}`} />
        <Stat label="Preferred skills found" value={percent(coverage.preferred)} note={`${counts.preferred_matched} of ${counts.preferred_total}`} />
        <Stat label="All skills found" value={percent(coverage.overall)} />
      </StatRow>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <ChartPanel title="By category" columns={["Category", "Found", "Not found"]} rows={gap.categories.map((c) => [c.category, c.matched, c.missing])} empty={!gap.categories.length && "This job lists no skills."}>
          <CoverageBars items={gap.categories.map((c) => ({ ...c, label: c.category }))} />
        </ChartPanel>
        <Panel title="Skills to develop or ask about" description="Required skills first.">
          {gap.recommended.length ? <ol className="space-y-3 text-sm">{gap.recommended.map((r) => <li key={r.name}><span className="flex items-center gap-2"><span className="font-medium">{r.name}</span><Badge tone={r.importance === "required" ? "amber" : "neutral"}>{r.importance === "required" ? "Required" : "Preferred"}</Badge></span>{r.reason && <span className="block text-muted-foreground">{r.reason}</span>}</li>)}</ol> : <p className="text-sm text-muted-foreground">Every skill this job lists was found in the resume.</p>}
        </Panel>
      </div>
      <Panel title="Found in the resume" flush>
        {gap.matched.length ? (
          <ul className="divide-y">{gap.matched.map((m) => <li key={m.name} className="grid gap-x-4 gap-y-1 px-5 py-2.5 text-sm sm:grid-cols-[14rem_1fr]"><span className="flex items-center gap-2"><span className="font-medium">{m.name}</span>{m.importance === "required" && <Badge tone="green">Required</Badge>}</span><span className="text-muted-foreground">{m.proven_by && `Shown by ${m.proven_by}. `}{m.evidence ? `“${m.evidence}”` : !m.proven_by && "Added by hand"}</span></li>)}</ul>
        ) : <p className="px-5 py-8 text-center text-sm text-muted-foreground">None of the job's skills were found.</p>}
      </Panel>
      <Panel title="Other skills in the resume" description="Not asked for by this job, so they do not change the score.">
        {gap.additional.length ? <dl className="space-y-2.5 text-sm">{gap.additional.map((a) => <div key={a.category} className="grid gap-1.5 sm:grid-cols-[13rem_1fr]"><dt className="text-muted-foreground">{a.category}</dt><dd><SkillList skills={a.skills} /></dd></div>)}</dl> : <p className="text-sm text-muted-foreground">None.</p>}
      </Panel>
    </div>
  )
}
