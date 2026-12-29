import { useQuery } from "@tanstack/react-query"
import { FileUp, Plus } from "lucide-react"
import { Link } from "react-router"
import { BarList, ChartPanel, ColumnChart, TrendChart } from "@/components/charts"
import { Badge, EmptyState, Loaded, PageHeader, Panel, Score, StageBadge, Stat, StatRow } from "@/components/common"
import { CandidateLink } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { useUser } from "@/lib/auth"
import { actionLabel, plural, stageLabel, timeAgo } from "@/lib/format"
import type { Dashboard } from "@/lib/types"

export default function DashboardPage() {
  const user = useUser()
  const query = useQuery({ queryKey: ["dashboard"], queryFn: ({ signal }) => api.get<Dashboard>("/analytics/dashboard", undefined, signal) })
  return (
    <>
      <PageHeader
        title="Dashboard"
        description={`Welcome back, ${user.full_name.split(" ")[0]}.`}
        actions={
          <>
            <Button asChild variant="outline"><Link to="/jobs/new"><Plus /> New job</Link></Button>
            <Button asChild><Link to="/resumes"><FileUp /> Upload resumes</Link></Button>
          </>
        }
      />
      <Loaded query={query} rows={8}>{(data) => <Content data={data} />}</Loaded>
    </>
  )
}

function Content({ data }: { data: Dashboard }) {
  const t = data.totals
  if (!t.jobs && !t.candidates && !t.resumes_failed)
    return (
      <Panel>
        <EmptyState icon={FileUp} title="Start with a job, then add resumes" action={<Button asChild><Link to="/jobs/new">Create a job</Link></Button>}>
          Uploaded resumes are read, scored against the job and listed here.
        </EmptyState>
      </Panel>
    )
  const attention = [
    t.needs_review > 0 && { to: "/screenings", text: `${plural(t.needs_review, "result")} to check by hand` },
    t.resumes_failed > 0 && { to: "/resumes?status=failed", text: `${plural(t.resumes_failed, "resume")} could not be read` },
    t.resumes_waiting > 0 && { to: "/resumes", text: `${plural(t.resumes_waiting, "resume")} being read` },
  ].filter((x) => !!x)
  return (
    <div className="space-y-6">
      <StatRow>
        <Stat label="Candidates" value={t.candidates} note={`${t.candidates_this_week} added this week`} to="/candidates" />
        <Stat label="Resumes read" value={t.resumes_processed} note={t.resumes_failed ? `${t.resumes_failed} could not be read` : t.resumes_waiting ? `${t.resumes_waiting} being read` : "none failed"} to="/resumes" />
        <Stat label="Open jobs" value={t.active_jobs} note={`of ${t.jobs} in total`} to="/jobs" />
        <Stat label="Shortlisted" value={t.shortlisted} note={`${t.interviews} with an interview, ${t.selected} selected`} to="/candidates?status=shortlisted" />
        <Stat label="Average match" value={t.average_score === null ? "None yet" : t.average_score.toFixed(1)} note="across all applications" to="/analytics" />
      </StatRow>
      {!!attention.length && (
        <ul className="flex flex-wrap gap-x-6 gap-y-1 rounded-xl bg-warning-surface px-5 py-3 text-sm text-warning">
          {attention.map((a) => <li key={a.text}><Link to={a.to} className="underline-offset-4 hover:underline">{a.text}</Link></li>)}
        </ul>
      )}
      <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Panel title="Highest matches" description="In open jobs. A score compares a resume with a job, not one person with another." flush>
          {data.top_candidates.length ? (
            <ul className="divide-y">
              {data.top_candidates.map((c) => (
                <li key={`${c.candidate_id}${c.job_id}`} className="flex items-center gap-4 px-5 py-3 text-sm">
                  <span className="min-w-0 flex-1">
                    <CandidateLink id={c.candidate_id} job={c.job_id}>{c.name}</CandidateLink>
                    <span className="block truncate text-[13px] text-muted-foreground">{c.job_title}</span>
                  </span>
                  <span className="flex items-center gap-2 max-sm:hidden">{c.needs_review && <Badge tone="amber">Check</Badge>}<StageBadge stage={c.status} /></span>
                  <Score value={c.score} />
                </li>
              ))}
            </ul>
          ) : <EmptyState icon={FileUp} title="No scores yet">Upload resumes to an open job to see matches.</EmptyState>}
        </Panel>
        <ChartPanel title="Pipeline" description="Applications by stage" columns={["Stage", "Applications"]} rows={data.pipeline.map((p) => [stageLabel(p.status), p.count])}>
          <BarList items={data.pipeline.map((p) => ({ label: stageLabel(p.status), value: p.count }))} />
        </ChartPanel>
      </div>
      <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
        <ChartPanel title="New applications" description="Last 30 days" columns={["Date", "Applications"]} rows={data.applications.map((a) => [a.date, a.count])}
          empty={!data.applications.some((a) => a.count) && "No applications in the last 30 days."}>
          <TrendChart label="New applications per day" data={data.applications} series={[{ key: "count", label: "applications" }]} />
        </ChartPanel>
        <ChartPanel title="Match scores" description="Everyone in your jobs, by score" columns={["Score", "Applications"]} rows={data.scores.map((s) => [s.band, s.count])}
          empty={!data.scores.some((s) => s.count) && "No scores yet."}>
          <ColumnChart label="Applications per score band" data={data.scores} x="band" series={{ key: "count", label: "applications" }} />
        </ChartPanel>
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Panel title="Open jobs" flush actions={<Button asChild variant="ghost" size="sm"><Link to="/jobs">All jobs</Link></Button>}>
          <ul className="divide-y">
            {data.active_jobs.map((j) => (
              <li key={j.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 px-5 py-3 text-sm">
                <Link to={`/jobs/${j.id}`} className="font-medium underline-offset-4 hover:text-primary hover:underline">{j.title}</Link>
                <span className="text-[13px] text-muted-foreground">
                  {[j.department, plural(j.candidates, "candidate"), `${j.advanced} shortlisted or further`].filter(Boolean).join(" · ")}
                </span>
              </li>
            ))}
            {!data.active_jobs.length && <li className="px-5 py-8 text-center text-sm text-muted-foreground">No open jobs.</li>}
          </ul>
        </Panel>
        <Panel title="Recent activity" flush>
          <ul className="divide-y">
            {data.activity.slice(0, 7).map((a) => (
              <li key={a.id} className="flex justify-between gap-3 px-5 py-2.5 text-sm">
                <span className="min-w-0 truncate">{actionLabel(a.action)}{a.entity_label && <span className="text-muted-foreground"> · {a.entity_label}</span>}</span>
                <span className="shrink-0 text-[13px] text-muted-foreground">{timeAgo(a.created_at)}</span>
              </li>
            ))}
            {!data.activity.length && <li className="px-5 py-8 text-center text-sm text-muted-foreground">Nothing yet.</li>}
          </ul>
        </Panel>
      </div>
    </div>
  )
}
