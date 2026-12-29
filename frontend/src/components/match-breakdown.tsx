import { Check, ChevronDown, CircleHelp, type LucideIcon } from "lucide-react"
import { formatPeriod, formatYears, SIGNALS, signalLabel } from "@/lib/format"
import type { Evidence, MatchDetails, Signal } from "@/lib/types"
import { cn } from "@/lib/utils"
import { Badge, SkillList } from "./common"

const Bar = ({ value }: { value: number | null }) => (
  <span className="block h-1.5 w-full overflow-hidden rounded-full bg-secondary" aria-hidden>
    {value !== null && <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.max(value, 1)}%` }} />}
  </span>
)

const STRENGTH = { strong: { tone: "green", label: "Strong" }, partial: { tone: "amber", label: "Partial" }, weak: { tone: "neutral", label: "Weak" } } as const

function SignalDetails({ signal }: { signal: Signal }) {
  const evidence = signal.details.evidence as Evidence[] | undefined
  const shared = signal.details.shared_terms as { term: string; share: number }[] | undefined
  const missing = signal.details.missing_terms as { term: string }[] | undefined
  if (signal.key === "semantic" && evidence?.length)
    return (
      <ul className="space-y-3">
        {evidence.map((e, i) => (
          <li key={i} className="text-sm">
            <p className="flex items-start justify-between gap-3">
              <span>{e.requirement}</span>
              <Badge tone={STRENGTH[e.strength].tone}>{STRENGTH[e.strength].label}</Badge>
            </p>
            <p className="mt-0.5 border-l-2 pl-3 text-muted-foreground">{e.passage}</p>
          </li>
        ))}
      </ul>
    )
  if (signal.key === "keyword" && shared)
    return (
      <div className="space-y-3 text-sm">
        <div>
          <p className="mb-1.5 text-muted-foreground">Words both texts use, strongest first</p>
          <SkillList skills={shared.map((t) => t.term)} tone="green" />
        </div>
        {!!missing?.length && (
          <div>
            <p className="mb-1.5 text-muted-foreground">Important words the resume does not use</p>
            <SkillList skills={missing.map((t) => t.term)} />
          </div>
        )}
      </div>
    )
  return null
}

/** Every part of a score: what it measured, how much it counted and what it was based on. */
export function SignalBreakdown({ signals, overall }: { signals: Signal[]; overall: number }) {
  return (
    <div>
      <ul className="divide-y">
        {signals.map((s) => {
          const details = <SignalDetails signal={s} />
          const expandable = s.key === "semantic" ? !!(s.details.evidence as unknown[])?.length : s.key === "keyword" && !!s.details.shared_terms
          const row = (
            <div className="grid w-full grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 text-left sm:grid-cols-[7rem_1fr_11rem]">
              <span className="text-sm font-medium" title={SIGNALS.find((x) => x.key === s.key)?.hint}>{signalLabel(s.key)}</span>
              <span className="order-3 col-span-2 sm:order-none sm:col-span-1"><Bar value={s.score} /></span>
              <span className="text-right text-[13px] text-muted-foreground tabular-nums">
                {s.score === null ? "Not assessed" : <><span className="font-medium text-foreground">{s.score.toFixed(1)}</span> × {Math.round(s.weight * 100)}% = {s.contribution.toFixed(1)}</>}
              </span>
              <span className="order-4 col-span-2 text-[13px] text-muted-foreground sm:col-span-3">{s.explanation}</span>
            </div>
          )
          return (
            <li key={s.key} className="py-3 first:pt-0">
              {expandable ? (
                <details className="group">
                  <summary className="list-none rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden">
                    {row}
                    <span className="mt-1 inline-flex items-center gap-1 text-[13px] text-primary">
                      Show evidence <ChevronDown className="size-3.5 transition-transform group-open:rotate-180" aria-hidden />
                    </span>
                  </summary>
                  <div className="mt-3 rounded-lg bg-surface p-4">{details}</div>
                </details>
              ) : (
                row
              )}
            </li>
          )
        })}
      </ul>
      <p className="flex justify-between border-t pt-3 text-sm font-medium tabular-nums">
        <span>Overall match</span>
        <span>{overall.toFixed(1)} of 100</span>
      </p>
    </div>
  )
}

export function MatchSkills({ details }: { details: MatchDetails }) {
  const required = details.matched_skills.filter((s) => s.importance === "required")
  const preferred = details.matched_skills.filter((s) => s.importance === "preferred")
  const related = details.missing_required.filter((s) => s.related.length)
  const listed = details.matched_skills.filter((s) => s.shown === false).map((s) => s.name)
  return (
    <dl className="space-y-4 text-sm">
      <div>
        <dt className="mb-1.5 text-muted-foreground">Required, found</dt>
        <dd>
          <SkillList skills={required.map((s) => s.name)} tone="green" />
          {details.matched_skills.filter((s) => s.proven_by).map((s) => (
            <p key={s.name} className="mt-1.5 text-[13px] text-muted-foreground">{s.name}: shown by {s.proven_by}</p>
          ))}
          {!!listed.length && <p className="mt-1.5 text-[13px] text-muted-foreground">Only in the skills list, not in the work described: {listed.join(", ")}. These earn fewer points.</p>}
        </dd>
      </div>
      <div>
        <dt className="mb-1.5 text-muted-foreground">Required, not found</dt>
        <dd>
          <SkillList skills={details.missing_required.map((s) => s.name)} tone="red" />
          {related.map((s) => (
            <p key={s.name} className="mt-1.5 text-[13px] text-muted-foreground">{s.name}: has related experience in {s.related.join(", ")}</p>
          ))}
        </dd>
      </div>
      <div>
        <dt className="mb-1.5 text-muted-foreground">Preferred</dt>
        <dd className="flex flex-wrap gap-1.5">
          {!preferred.length && !details.missing_preferred.length && <span className="text-muted-foreground">None asked for</span>}
          {preferred.map((s) => <Badge key={s.name} tone="green">{s.name}</Badge>)}
          {details.missing_preferred.map((s) => <Badge key={s.name} tone="outline">{s.name} not found</Badge>)}
        </dd>
      </div>
    </dl>
  )
}

/** The main reasons for and against, taken from the parts of the score. Adds no judgement of its own. */
export function MatchOverview({ details }: { details: MatchDetails }) {
  const part = (key: Signal["key"]) => details.signals.find((s) => s.key === key)
  const evidence = (part("semantic")?.details.evidence as Evidence[] | undefined) ?? []
  const years = part("experience")?.details as { relevant_years?: number; required_years?: number; dated?: boolean } | undefined
  const education = part("education")
  const shown = details.matched_skills.filter((s) => s.importance === "required" && s.shown !== false).map((s) => s.name)
  const enough = !!years?.required_years && !!years.dated && (years.relevant_years ?? 0) >= years.required_years
  const strengths = [
    shown.length > 0 && `Uses ${shown.slice(0, 6).join(", ")}${shown.length > 6 ? ` and ${shown.length - 6} more` : ""} in the work described`,
    enough && `${formatYears(years!.relevant_years!)} in related roles, ${formatYears(years!.required_years!)} asked for`,
    education?.score === 100 && "Education matches what the job asks for",
    ...evidence.filter((e) => e.strength === "strong").slice(0, 3).map((e) => `Close to “${e.requirement}”`),
  ].filter((x): x is string => !!x)
  const gaps = [
    details.missing_required.length > 0 && `Not found: ${details.missing_required.map((s) => s.name).join(", ")}`,
    !!years?.required_years && !!years.dated && !enough && `${formatYears(years.relevant_years ?? 0)} in related roles, ${formatYears(years.required_years)} asked for`,
    education && education.score !== null && education.score < 60 && education.explanation,
    ...evidence.filter((e) => e.strength === "weak").slice(0, 3).map((e) => `Nothing close to “${e.requirement}”`),
  ].filter((x): x is string => !!x)
  const list = (items: string[], empty: string, Icon: LucideIcon, tone: string) =>
    items.length ? (
      <ul className="space-y-2">{items.map((text) => <li key={text} className="flex gap-2"><Icon className={cn("mt-0.5 size-4 shrink-0", tone)} aria-hidden /><span>{text}</span></li>)}</ul>
    ) : <p className="text-muted-foreground">{empty}</p>
  return (
    <div className="grid gap-x-10 gap-y-6 text-sm sm:grid-cols-2">
      <section><h3 className="mb-2.5 text-sm">Strengths for this job</h3>{list(strengths, "Nothing stands out for this job.", Check, "text-primary")}</section>
      <section><h3 className="mb-2.5 text-sm">Missing or worth asking about</h3>{list(gaps, "Nothing the job asks for is missing.", CircleHelp, "text-warning")}</section>
    </div>
  )
}

export function RelevantRoles({ details }: { details: MatchDetails }) {
  if (!details.relevant_experience.length) return <p className="text-sm text-muted-foreground">No roles could be read from the resume.</p>
  return (
    <ul className="space-y-3 text-sm">
      {details.relevant_experience.map((r, i) => (
        <li key={i} className="flex items-start justify-between gap-4">
          <span>
            <span className="font-medium">{r.title ?? "Untitled role"}</span>
            {r.company && <span className="text-muted-foreground"> at {r.company}</span>}
            <span className="block text-[13px] text-muted-foreground">
              {[formatPeriod(r) || "Dates not found", r.shared_skills.length > 0 && `uses ${r.shared_skills.slice(0, 5).join(", ")}`].filter(Boolean).join(" · ")}
            </span>
          </span>
          <span className={cn("shrink-0 text-[13px] tabular-nums", r.relevance >= 0.45 ? "text-accent-foreground" : "text-muted-foreground")}>{Math.round(r.relevance * 100)}% related</span>
        </li>
      ))}
    </ul>
  )
}
