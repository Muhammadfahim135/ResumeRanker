import { AlertCircle, Loader2, type LucideIcon } from "lucide-react"
import { type ComponentProps, type ReactNode, useEffect } from "react"
import { Link } from "react-router"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { errorMessage } from "@/lib/api"
import { stageLabel } from "@/lib/format"
import type { JobStatus, Stage } from "@/lib/types"
import { cn } from "@/lib/utils"

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · ResumeRanker`
  }, [title])
}

export function PageHeader({ title, description, actions, back }: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  back?: { to: string; label: string }
}) {
  useTitle(title)
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div className="min-w-0">
        {back && (
          <Link to={back.to} className="mb-1.5 inline-block text-sm text-muted-foreground hover:text-foreground">
            ← {back.label}
          </Link>
        )}
        <h1 className="text-2xl">{title}</h1>
        {description && <div className="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

export function Panel({ title, description, actions, children, className, flush }: {
  title?: ReactNode
  description?: ReactNode
  actions?: ReactNode
  children?: ReactNode
  className?: string
  /** No inner padding, for tables and lists that reach the edges. */
  flush?: boolean
}) {
  return (
    <section className={cn("min-w-0 rounded-xl border bg-card", className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4 pb-3">
          <div className="min-w-0">
            {title && <h2 className="text-[15px]">{title}</h2>}
            {description && <p className="mt-0.5 text-[13px] text-muted-foreground">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={cn(!flush && "px-5 pb-5", !flush && !title && !actions && "pt-5", flush && title && "border-t")}>
        {children}
      </div>
    </section>
  )
}

export function EmptyState({ icon: Icon, title, children, action, className }: {
  icon: LucideIcon
  title: string
  children?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      <Icon className="mb-3 size-6 text-muted-foreground" strokeWidth={1.5} aria-hidden />
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 max-w-sm text-sm text-muted-foreground">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  return (
    <div role="alert" className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      <AlertCircle className="mb-3 size-6 text-destructive" strokeWidth={1.5} aria-hidden />
      <p className="font-medium">This could not be loaded</p>
      <p className="mt-1 max-w-sm text-sm text-muted-foreground">{errorMessage(error)}</p>
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function LoadingRows({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-3 p-5", className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  )
}

interface QueryLike<T> {
  data: T | undefined
  error: unknown
  isPending: boolean
  refetch: () => unknown
}
/** Loading, error and success in one place, so no page forgets a state. */
export function Loaded<T>({ query, children, rows, loading }: {
  query: QueryLike<T>
  children: (data: T) => ReactNode
  rows?: number
  loading?: ReactNode
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>
  if (query.isPending) return <>{loading ?? <LoadingRows rows={rows} />}</>
  return <ErrorState error={query.error} onRetry={() => query.refetch()} />
}

export function SubmitButton({ pending, children, disabled, ...props }: ComponentProps<typeof Button> & { pending: boolean }) {
  return (
    <Button type="submit" disabled={pending || disabled} {...props}>
      {pending && <Loader2 className="animate-spin" aria-hidden />}
      {children}
    </Button>
  )
}

export function Badge({ tone = "neutral", children, className }: {
  tone?: "neutral" | "green" | "amber" | "red" | "outline"
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium whitespace-nowrap",
        tone === "neutral" && "bg-secondary text-foreground/80",
        tone === "green" && "bg-accent text-accent-foreground",
        tone === "amber" && "bg-warning-surface text-warning",
        tone === "red" && "bg-destructive/8 text-destructive",
        tone === "outline" && "border text-muted-foreground",
        className,
      )}
    >
      {children}
    </span>
  )
}

const STAGE_TONES: Partial<Record<Stage, ComponentProps<typeof Badge>["tone"]>> = {
  shortlisted: "green",
  interview_scheduled: "green",
  selected: "green",
  on_hold: "amber",
  rejected: "red",
}
export const StageBadge = ({ stage }: { stage: Stage }) => (
  <Badge tone={STAGE_TONES[stage] ?? "neutral"}>{stageLabel(stage)}</Badge>
)

export const JobStatusBadge = ({ status }: { status: JobStatus }) => (
  <Badge tone={status === "open" ? "green" : status === "paused" ? "amber" : "neutral"}>
    {status[0].toUpperCase() + status.slice(1)}
  </Badge>
)

/** A score with a bar. A dash means "not assessed", which is different from zero. */
export function Score({ value, className, bar = true, barClass }: { value: number | null; className?: string; bar?: boolean; barClass?: string }) {
  if (value === null) return <span className={cn("text-sm text-muted-foreground", className)}>Not assessed</span>
  return (
    <span className={cn("inline-flex items-center gap-2.5 tabular-nums", className)}>
      <span className="w-10 text-right font-medium">{value.toFixed(1)}</span>
      {bar && (
        <span className={cn("h-1.5 w-16 overflow-hidden rounded-full bg-secondary", barClass)} aria-hidden>
          <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.max(value, 1.5)}%` }} />
        </span>
      )}
    </span>
  )
}

export function SkillList({ skills, tone, empty = "None", max }: {
  skills: string[]
  tone?: ComponentProps<typeof Badge>["tone"]
  empty?: string
  max?: number
}) {
  if (!skills.length) return <span className="text-sm text-muted-foreground">{empty}</span>
  const shown = max ? skills.slice(0, max) : skills
  return (
    <span className="flex flex-wrap gap-1.5">
      {shown.map((s) => (
        <Badge key={s} tone={tone}>
          {s}
        </Badge>
      ))}
      {shown.length < skills.length && (
        <span className="self-center text-xs text-muted-foreground" title={skills.slice(shown.length).join(", ")}>
          and {skills.length - shown.length} more
        </span>
      )}
    </span>
  )
}

export function Stat({ label, value, note, to }: { label: string; value: ReactNode; note?: ReactNode; to?: string }) {
  const body = (
    <>
      <dt className="text-[13px] text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tracking-tight">{value}</dd>
      {note && <dd className="mt-0.5 text-[13px] text-muted-foreground">{note}</dd>}
    </>
  )
  return to ? (
    <Link to={to} className="block px-5 py-4 transition-colors hover:bg-surface focus-visible:-outline-offset-2">
      {body}
    </Link>
  ) : (
    <div className="px-5 py-4">{body}</div>
  )
}

export function StatRow({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <dl className={cn("grid grid-cols-2 divide-border overflow-hidden rounded-xl border bg-card max-lg:gap-y-1 lg:auto-cols-fr lg:grid-flow-col lg:grid-cols-none lg:divide-x", className)}>
      {children}
    </dl>
  )
}

export function Pagination({ page, pageSize, total, onPage }: {
  page: number
  pageSize: number
  total: number
  onPage: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (pages <= 1) return null
  return (
    <nav aria-label="Pages" className="flex items-center justify-between gap-3 border-t px-5 py-3 text-sm text-muted-foreground">
      <span>
        {(page - 1) * pageSize + 1} to {Math.min(page * pageSize, total)} of {total}
      </span>
      <span className="flex gap-2">
        <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </Button>
        <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </Button>
      </span>
    </nav>
  )
}

/** Marks content that software calculated or wrote, as opposed to facts from the resume. */
export const Generated = ({ engine, className }: { engine?: string | null; className?: string }) => (
  <Badge tone="outline" className={className}>
    {engine && engine !== "built-in" ? `Written by ${engine.split(":").pop()}` : "Generated by ResumeRanker"}
  </Badge>
)

export const Notice = ({ children, tone = "neutral", className }: { children: ReactNode; tone?: "neutral" | "amber"; className?: string }) => (
  <div
    role="note"
    className={cn(
      "rounded-lg px-4 py-3 text-sm",
      tone === "amber" ? "bg-warning-surface text-warning" : "bg-surface text-muted-foreground",
      className,
    )}
  >
    {children}
  </div>
)
