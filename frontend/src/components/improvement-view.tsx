import { Download } from "lucide-react"
import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { formatDateTime, plural } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Improvement } from "@/lib/types"
import { Badge, Generated, Notice, Panel } from "./common"
import { useDownload } from "./download-menu"

interface Edit { text: string; use: boolean }

/** Original next to suggestion. Nothing is kept unless the person ticks it, and every text can be edited first. */
export function ImprovementView({ resumeId, result }: { resumeId: string; result: Improvement }) {
  const [summary, setSummary] = useState<Edit>({ text: result.summary.suggestion ?? "", use: false })
  const [bullets, setBullets] = useState<Record<number, Edit>>(() => Object.fromEntries(result.bullets.map((b) => [b.index, { text: b.suggestion ?? b.original, use: false }])))
  const [onlyWeak, setOnlyWeak] = useState(result.weak_count > 0)
  const { busy, start } = useDownload()
  const save = useAction((body: { summary: string | null; bullets: { index: number; text: string }[] }) => api.post<{ version_id: string }>(`/improvement/resumes/${resumeId}/apply`, body), {
    success: "Saved as a new draft. The original stays as it was.",
  })
  const versions = useQuery({
    queryKey: ["versions", resumeId],
    queryFn: ({ signal }) => api.get<{ id: string; version_no: number; kind: string; created_at: string }[]>(`/resumes/${resumeId}/versions`, undefined, signal),
  })
  const drafts = versions.data?.filter((v) => v.kind === "improved") ?? []
  const chosen = result.bullets.filter((b) => bullets[b.index]?.use)
  const count = chosen.length + (summary.use ? 1 : 0)
  const unfinished = [...chosen.map((b) => bullets[b.index].text), summary.use ? summary.text : ""].some((t) => t.includes(result.placeholder))
  const roles = useMemo(() => [...new Set(result.bullets.map((b) => b.role))], [result.bullets])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
        <Generated engine={result.engine} />
        {result.job_title && <span>Tailored to {result.job_title}</span>}
      </div>
      {result.notice && <Notice>{result.notice}</Notice>}
      <Notice>
        Suggestions only reword what the resume already says. Where a result is missing you will see “{result.placeholder}”: replace it with a true figure, or remove it.
      </Notice>
      <Panel title="Professional summary">
        {result.summary.suggestion ? (
          <Pair original={result.summary.original} edit={summary} onChange={setSummary} label="summary" />
        ) : <p className="text-sm text-muted-foreground">The current summary already works. No change suggested.</p>}
      </Panel>
      <Panel
        title="Experience points"
        description={result.weak_count ? `${plural(result.weak_count, "point")} could be stronger.` : "Every point starts with an action and says something concrete."}
        actions={result.weak_count > 0 && result.weak_count < result.bullets.length && (
          <Button variant="ghost" size="sm" onClick={() => setOnlyWeak(!onlyWeak)}>{onlyWeak ? "Show all points" : "Show only weak points"}</Button>
        )}
      >
        {!result.bullets.length && <p className="text-sm text-muted-foreground">No bullet points were found in the work experience.</p>}
        <div className="space-y-6">
          {roles.map((role) => {
            const list = result.bullets.filter((b) => b.role === role && (!onlyWeak || !b.strong))
            if (!list.length) return null
            return (
              <section key={role}>
                <h3 className="mb-3 text-sm text-muted-foreground">{role}</h3>
                <ul className="space-y-5">
                  {list.map((b) => (
                    <li key={b.index}>
                      {b.strong && !b.suggestion ? (
                        <p className="flex items-start justify-between gap-3 text-sm"><span>{b.original}</span><Badge tone="green">Works well</Badge></p>
                      ) : (
                        <>
                          <Pair original={b.original} edit={bullets[b.index]} onChange={(e) => setBullets({ ...bullets, [b.index]: e })} label="point" />
                          {!!b.issues.length && <p className="mt-1.5 text-[13px] text-muted-foreground">{b.issues.join(" ")}</p>}
                        </>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      </Panel>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Keywords from the job" description="Add one only where it is true.">
          {result.keywords.length ? (
            <ul className="space-y-2 text-sm">
              {result.keywords.map((k) => (
                <li key={k.keyword} className="flex items-center justify-between gap-3">
                  <span>{k.keyword}{!!k.related.length && <span className="text-muted-foreground"> (related: {k.related.join(", ")})</span>}</span>
                  <Badge tone={k.importance === "required" ? "amber" : "neutral"}>{k.importance[0].toUpperCase() + k.importance.slice(1)}</Badge>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted-foreground">{result.job_title ? "No important terms are missing." : "Choose a job to see which of its terms the resume does not use."}</p>}
        </Panel>
        <Panel title="Missing sections">
          {result.missing_sections.length ? (
            <ul className="space-y-2.5 text-sm">{result.missing_sections.map((m) => <li key={m.section}><span className="font-medium">{m.section}</span><span className="block text-muted-foreground">{m.reason}</span></li>)}</ul>
          ) : <p className="text-sm text-muted-foreground">All common sections are there.</p>}
        </Panel>
      </div>
      {!!drafts.length && (
        <Panel title="Saved drafts">
          <ul className="space-y-2 text-sm">
            {drafts.map((v) => (
              <li key={v.id} className="flex items-center justify-between gap-3">
                <span>Version {v.version_no}<span className="text-muted-foreground"> · {formatDateTime(v.created_at)}</span></span>
                <Button variant="outline" size="sm" disabled={busy} onClick={() => void start(`/resumes/${resumeId}/versions/${v.id}/docx`)}><Download /> Word document</Button>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <div className="sticky bottom-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-5 py-3 shadow-lg">
        <p className="text-sm" aria-live="polite">
          {unfinished ? `Replace “${result.placeholder}” in the chosen texts first.` : count ? `${plural(count, "change")} chosen` : "Tick the suggestions you want to keep."}
        </p>
        <Button disabled={!count || unfinished || save.isPending} onClick={() => save.mutate({ summary: summary.use ? summary.text : null, bullets: chosen.map((b) => ({ index: b.index, text: bullets[b.index].text })) })}>
          Save as draft
        </Button>
      </div>
    </div>
  )
}

function Pair({ original, edit, onChange, label }: { original: string | null; edit: Edit; onChange: (edit: Edit) => void; label: string }) {
  return (
    <div className="grid gap-3 text-sm md:grid-cols-2">
      <div>
        <p className="mb-1 text-[13px] text-muted-foreground">Original</p>
        <p className="rounded-lg bg-surface px-3 py-2 leading-relaxed">{original || "None"}</p>
      </div>
      <div>
        <label className="mb-1 flex items-center gap-2 text-[13px]">
          <Checkbox checked={edit.use} onCheckedChange={(v) => onChange({ ...edit, use: v === true })} />
          Use this suggestion
        </label>
        <Textarea aria-label={`Suggested ${label}`} rows={Math.max(2, Math.ceil(edit.text.length / 62))} className="min-h-0 leading-relaxed" value={edit.text} onChange={(e) => onChange({ text: e.target.value, use: true })} />
      </div>
    </div>
  )
}
