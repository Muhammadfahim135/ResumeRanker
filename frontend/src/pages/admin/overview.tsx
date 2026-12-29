import { useQuery } from "@tanstack/react-query"
import { ChartPanel, TrendChart } from "@/components/charts"
import { Loaded, PageHeader, Panel, Stat, StatRow } from "@/components/common"
import { api } from "@/lib/api"
import { formatBytes, plural, timeAgo } from "@/lib/format"
import type { SystemOverview } from "@/lib/types"

export default function AdminOverviewPage() {
  const query = useQuery({ queryKey: ["system"], queryFn: ({ signal }) => api.get<SystemOverview>("/analytics/system", undefined, signal) })
  return (
    <>
      <PageHeader title="Platform overview" description="Totals for the whole platform. Candidate details stay with the recruiter who owns them." />
      <Loaded query={query} rows={8}>
        {(d) => (
          <div className="space-y-6">
            <StatRow>
              <Stat label="Users" value={d.users.total} note={`${d.users.active_30_days} active in 30 days`} to="/admin/users" />
              <Stat label="Open jobs" value={d.jobs.open} note={`of ${d.jobs.total} in total`} />
              <Stat label="Candidates" value={d.candidates} />
              <Stat label="Resumes" value={d.resumes.total} note={formatBytes(d.resumes.storage_bytes)} />
              <Stat label="Screenings" value={d.screening.runs} note={`${d.screening.runs_30_days} in 30 days`} />
            </StatRow>
            <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
              <ChartPanel title="Activity" description="Last 30 days" columns={["Date", "New users", "Resumes"]} rows={d.activity.map((a) => [a.date, a.signups, a.uploads])} empty={!d.activity.some((a) => a.signups || a.uploads) && "No activity in the last 30 days."}>
                <TrendChart label="New users and resumes per day" data={d.activity} series={[{ key: "uploads", label: "Resumes uploaded" }, { key: "signups", label: "New users" }]} />
              </ChartPanel>
              <Panel title="System">
                <dl className="space-y-2.5 text-sm">
                  {([["Recruiters", d.users.by_role.recruiter ?? 0], ["Candidate accounts", d.users.by_role.candidate ?? 0], ["Administrators", d.users.by_role.admin ?? 0], ["Email not confirmed", d.users.unverified], ["Deactivated", d.users.deactivated],
                    ["Resumes waiting", (d.resumes.by_status.queued ?? 0) + (d.resumes.by_status.processing ?? 0)], ["Resumes that failed", d.resumes.by_status.failed ?? 0],
                    ["Average time to read a resume", d.resumes.average_processing_ms === null ? "None yet" : `${(d.resumes.average_processing_ms / 1000).toFixed(1)} s`], ["Average time per screening", d.screening.average_ms === null ? "None yet" : `${(d.screening.average_ms / 1000).toFixed(1)} s`], ["Assistant conversations", d.assistant_conversations]] as const).map(([label, value]) => (
                    <div key={label} className="flex justify-between gap-4"><dt className="text-muted-foreground">{label}</dt><dd className="font-medium tabular-nums">{value}</dd></div>
                  ))}
                </dl>
              </Panel>
            </div>
            <Panel title="Recruiters" flush>
              <div className="overflow-x-auto"><table className="w-full text-sm">
                <thead><tr className="border-b text-left text-[13px] text-muted-foreground"><th className="px-5 py-2.5 font-medium">Name</th>{["Jobs", "Candidates", "Screenings", "Last signed in"].map((h) => <th key={h} className="px-5 py-2.5 text-right font-medium">{h}</th>)}</tr></thead>
                <tbody>{d.recruiters.map((r) => <tr key={r.id} className="border-b last:border-0"><td className="px-5 py-2.5 font-medium">{r.name}</td><td className="px-5 text-right">{r.jobs}</td><td className="px-5 text-right">{r.candidates}</td><td className="px-5 text-right">{r.screenings}</td><td className="px-5 text-right text-muted-foreground">{r.last_login_at ? timeAgo(r.last_login_at) : "Never"}</td></tr>)}</tbody>
              </table></div>
              {!d.recruiters.length && <p className="px-5 py-8 text-center text-sm text-muted-foreground">No recruiters yet.</p>}
            </Panel>
            <p className="text-[13px] text-muted-foreground">{plural(d.screening.results, "score")} stored.</p>
          </div>
        )}
      </Loaded>
    </>
  )
}
