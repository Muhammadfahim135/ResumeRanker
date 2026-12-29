import { Check, ChevronDown, CircleAlert } from "lucide-react"
import type { AnalysisResult, StoredReport } from "@/lib/types"
import { formatDateTime, signalLabel } from "@/lib/format"
import { Badge, Generated, Panel, Score } from "./common"
import { missingLabel } from "./resume-data"

const STATUS = {
  strong: { label: "Strong", tone: "green" },
  adequate: { label: "Adequate", tone: "neutral" },
  needs_work: { label: "Needs work", tone: "amber" },
  missing: { label: "Not found", tone: "outline" },
} as const

export function AnalysisView({ report }: { report: StoredReport<AnalysisResult> }) {
  const r = report.result
  return (
    <div className="space-y-6">
      <p className="flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
        <Generated engine={report.engine} /> {formatDateTime(report.created_at)}
        {r.match && <span>Compared with {r.match.job_title}</span>}
      </p>
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Panel title="Review by area" description="Each status comes from the checks listed under it, not from an overall grade." flush>
          <ul className="divide-y">
            {r.areas.map((area) => (
              <li key={area.key}>
                <details className="group">
                  <summary className="flex list-none items-center gap-3 px-5 py-3 text-sm outline-none hover:bg-surface focus-visible:bg-surface [&::-webkit-details-marker]:hidden">
                    <span className="flex-1 font-medium">{area.label}</span>
                    {area.total > 0 && <span className="text-[13px] text-muted-foreground">{area.passed} of {area.total} checks</span>}
                    <Badge tone={STATUS[area.status].tone}>{STATUS[area.status].label}</Badge>
                    <ChevronDown className="size-4 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden />
                  </summary>
                  <ul className="space-y-3 bg-surface px-5 py-4 text-sm">
                    {area.checks.map((c, i) => (
                      <li key={i} className="flex gap-2.5">
                        {c.passed ? <Check className="mt-0.5 size-4 shrink-0 text-primary" aria-label="Passed" /> : <CircleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-label="Could be better" />}
                        <span>
                          <span className="font-medium">{c.label}</span>
                          <span className="block text-muted-foreground">{c.detail}</span>
                          {!c.passed && c.advice && <span className="mt-0.5 block">{c.advice}</span>}
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            ))}
          </ul>
        </Panel>
        <div className="space-y-6">
          {r.match && (
            <Panel title="Match with this job">
              <p className="flex items-center justify-between text-sm font-medium"><span>Overall</span><Score value={r.match.overall_score} /></p>
              <ul className="mt-3 space-y-2 border-t pt-3 text-sm">
                {r.match.signals.map((s) => (
                  <li key={s.key} className="flex items-center justify-between" title={s.explanation}><span className="text-muted-foreground">{signalLabel(s.key)}</span><Score value={s.score} /></li>
                ))}
              </ul>
              <p className="mt-3 text-[13px] text-muted-foreground">{r.match.summary}</p>
            </Panel>
          )}
          <Panel title="Strengths"><List items={r.strengths} empty="No area passed all of its checks yet." /></Panel>
          <Panel title="Could be stronger"><List items={r.weaknesses} empty="Nothing stood out." /></Panel>
          {!!r.missing_information.length && <Panel title="Not found in the resume"><p className="text-sm">{r.missing_information.map(missingLabel).join(", ")}</p></Panel>}
        </div>
      </div>
      <Panel title="Recommendations">
        {r.recommendations.length ? (
          <ol className="grid gap-x-8 gap-y-3 text-sm md:grid-cols-2">
            {r.recommendations.map((x, i) => (
              <li key={i}><span className="text-muted-foreground">{x.area}{x.optional && " (optional)"}</span><p>{x.text}</p></li>
            ))}
          </ol>
        ) : <p className="text-sm text-muted-foreground">No changes to suggest.</p>}
      </Panel>
    </div>
  )
}

const List = ({ items, empty }: { items: string[]; empty: string }) =>
  items.length ? <ul className="list-disc space-y-1.5 pl-4 text-sm">{items.map((x, i) => <li key={i}>{x}</li>)}</ul> : <p className="text-sm text-muted-foreground">{empty}</p>
