import { educationLabel, formatPeriod } from "@/lib/format"
import type { ResumeData } from "@/lib/types"
import { cn } from "@/lib/utils"
import { Badge } from "./common"
import { Tooltip, TooltipContent, TooltipTrigger } from "./ui/tooltip"

const MISSING: Record<string, string> = {
  full_name: "name", email: "email", phone: "phone number", location: "location", summary: "summary", skills: "skills",
  experience: "work experience", education: "education", certifications: "certifications", projects: "projects",
}
export const missingLabel = (key: string) => MISSING[key] ?? key.replace(/_/g, " ")

function Confidence({ value }: { value?: { score: number; reason: string } }) {
  if (!value) return null
  const percent = Math.round(value.score * 100)
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button type="button" className="rounded outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
          <Badge tone={value.score >= 0.75 ? "outline" : "amber"}>{value.score === 1 ? "Checked by hand" : `${percent}% sure`}</Badge>
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{value.reason}</TooltipContent>
    </Tooltip>
  )
}

function Section({ title, confidence, empty, children }: { title: string; confidence?: { score: number; reason: string }; empty: boolean; children: React.ReactNode }) {
  return (
    <section className="border-t py-4 first:border-0 first:pt-0">
      <h3 className="mb-2 flex items-center gap-2 text-sm">
        {title} {!empty && <Confidence value={confidence} />}
      </h3>
      {empty ? <p className="text-sm text-muted-foreground">Not found in the resume.</p> : children}
    </section>
  )
}

/** What was read from the resume, with how sure the parser is about each part. */
export function ResumeDataView({ data, className }: { data: ResumeData; className?: string }) {
  const technical = data.skills.filter((s) => s.kind === "technical")
  const soft = data.skills.filter((s) => s.kind === "soft")
  const categories = [...new Set(technical.map((s) => s.category))]
  const c = data.confidence
  return (
    <div className={cn("text-sm", className)}>
      <Section title="Summary" confidence={c.summary} empty={!data.summary}>
        <p className="leading-relaxed">{data.summary}</p>
      </Section>
      <Section title="Skills" confidence={c.skills} empty={!data.skills.length}>
        <dl className="space-y-2.5">
          {[...categories.map((name) => [name, technical.filter((s) => s.category === name)] as const), ...(soft.length ? [["Soft skills", soft] as const] : [])].map(([name, skills]) => (
            <div key={name} className="grid gap-1.5 sm:grid-cols-[11rem_1fr]">
              <dt className="text-muted-foreground">{name}</dt>
              <dd className="flex flex-wrap gap-1.5">
                {skills.map((s) => (
                  <span key={s.name} title={s.evidence ?? undefined}><Badge>{s.name}</Badge></span>
                ))}
              </dd>
            </div>
          ))}
        </dl>
      </Section>
      <Section title="Experience" confidence={c.experience} empty={!data.experience.length}>
        <ol className="space-y-4">
          {data.experience.map((e, i) => (
            <li key={i}>
              <p className="flex flex-wrap justify-between gap-x-4">
                <span><span className="font-medium">{e.title ?? "Untitled role"}</span>{e.company && <span className="text-muted-foreground"> at {e.company}</span>}</span>
                <span className="text-muted-foreground">{formatPeriod(e) || "Dates not found"}</span>
              </p>
              {!!e.highlights.length && <ul className="mt-1.5 list-disc space-y-1 pl-5 text-foreground/80">{e.highlights.map((h, j) => <li key={j}>{h}</li>)}</ul>}
            </li>
          ))}
        </ol>
      </Section>
      <Section title="Education" confidence={c.education} empty={!data.education.length}>
        <ul className="space-y-2">
          {data.education.map((e, i) => (
            <li key={i} className="flex flex-wrap justify-between gap-x-4">
              <span><span className="font-medium">{e.degree ?? educationLabel(e.level)}{e.field && !e.degree?.includes(e.field) && `, ${e.field}`}</span>{e.institution && <span className="text-muted-foreground"> · {e.institution}</span>}</span>
              <span className="text-muted-foreground">{e.year}</span>
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Projects" confidence={c.projects} empty={!data.projects.length}>
        <ul className="space-y-3">
          {data.projects.map((p, i) => (
            <li key={i}>
              <p className="font-medium">{p.name}</p>
              {p.description && <p className="text-foreground/80">{p.description}</p>}
              {!!p.highlights.length && <ul className="mt-1 list-disc space-y-1 pl-5 text-foreground/80">{p.highlights.map((h, j) => <li key={j}>{h}</li>)}</ul>}
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Certifications" confidence={c.certifications} empty={!data.certifications.length}>
        <ul className="space-y-1">{data.certifications.map((x, i) => <li key={i}>{[x.name, x.issuer, x.year].filter(Boolean).join(" · ")}</li>)}</ul>
      </Section>
      {!!data.languages.length && (
        <Section title="Languages" empty={false}>
          <p>{data.languages.map((l) => (l.level ? `${l.name} (${l.level})` : l.name)).join(", ")}</p>
        </Section>
      )}
    </div>
  )
}
