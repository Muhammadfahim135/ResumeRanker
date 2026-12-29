import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { BarChart3 } from "lucide-react"
import { Link } from "react-router"
import { BarList, ChartPanel, ColumnChart, TrendChart } from "@/components/charts"
import { EmptyState, Loaded, PageHeader, Panel, Stat, StatRow } from "@/components/common"
import { DownloadMenu } from "@/components/download-menu"
import { Choice } from "@/components/fields"
import { JobPicker } from "@/components/pickers"
import { Input } from "@/components/ui/input"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { educationLabel, plural, signalLabel, stageLabel } from "@/lib/format"
import type { Overview } from "@/lib/types"

const RANGES = [{ value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }, { value: "365", label: "Last year" }, { value: "custom", label: "Choose dates" }]
const iso = (date: Date) => date.toISOString().slice(0, 10)
const daysAgo = (days: number) => iso(new Date(Date.now() - days * 86_400_000))

export default function AnalyticsPage() {
  const { values, set } = useFilters("range", "start", "end", "job")
  const range = values.range || "90"
  const period = range === "custom" ? { start: values.start, end: values.end } : { start: daysAgo(Number(range) - 1), end: iso(new Date()) }
  const filters = { ...period, job_id: values.job }
  const query = useQuery({ queryKey: ["overview", filters], queryFn: ({ signal }) => api.get<Overview>("/analytics/overview", filters, signal), placeholderData: keepPreviousData })
  return (
    <>
      <PageHeader title="Analytics" description="Calculated from your records each time you open this page." actions={<DownloadMenu path="/reports/analytics" query={filters} />} />
      <div className="mb-6 flex flex-wrap gap-2">
        <Choice aria-label="Period" className="w-40" value={range} options={RANGES} onChange={(v) => set({ range: v === "90" ? "" : v, start: v === "custom" ? period.start : "", end: v === "custom" ? period.end : "" })} />
        {range === "custom" && <><Input type="date" aria-label="From" className="w-40 bg-card" max={values.end} value={values.start} onChange={(e) => set({ start: e.target.value })} /><Input type="date" aria-label="To" className="w-40 bg-card" min={values.start} value={values.end} onChange={(e) => set({ end: e.target.value })} /></>}
        <JobPicker value={values.job} onChange={(job) => set({ job })} allLabel="All jobs" />
      </div>
      <Loaded query={query} rows={8}>{(data) => <Content data={data} />}</Loaded>
    </>
  )
}

const none = "Nothing to show for this period."

function Content({ data }: { data: Overview }) {
  const t = data.totals
  const p = data.performance
  if (!t.applications && !p.resumes) return <Panel><EmptyState icon={BarChart3} title="No activity in this period">Try a longer period or another job.</EmptyState></Panel>
  return (
    <div className="space-y-6">
      <StatRow>
        <Stat label="Applications" value={t.applications} note={plural(t.candidates, "candidate")} />
        <Stat label="Average match" value={t.average_score?.toFixed(1) ?? "None"} note={t.median_score === null ? undefined : `Median ${t.median_score.toFixed(1)}`} />
        <Stat label="Shortlisted or further" value={p.advance_rate === null ? "None" : `${Math.round(p.advance_rate)}%`} />
        <Stat label="Days to a decision" value={p.average_days_to_decision?.toFixed(1) ?? "None yet"} note="selected or rejected" />
        <Stat label="Need a manual check" value={t.needs_review} />
      </StatRow>
      <ChartPanel title="Applications over time" columns={["Date", "Applications"]} rows={data.applications.map((a) => [a.date, a.count])} empty={!t.applications && none}>
        <TrendChart label="Applications over time" data={data.applications} series={[{ key: "count", label: "applications" }]} />
      </ChartPanel>
      <div className="grid gap-6 lg:grid-cols-2">
        <ChartPanel title="Match scores" description="Applications by score" columns={["Score", "Applications"]} rows={data.scores.map((s) => [s.band, s.count])} empty={!t.screened && none}>
          <ColumnChart label="Applications by score" data={data.scores} x="band" series={{ key: "count", label: "applications" }} />
        </ChartPanel>
        <ChartPanel title="Average by part of the score" description="Where candidates match well or less well" columns={["Part", "Average"]} rows={data.signals.map((s) => [signalLabel(s.key), s.average])} empty={!t.screened && none}>
          <BarList max={100} format={(v) => v.toFixed(1)} items={data.signals.map((s) => ({ label: signalLabel(s.key), value: s.average }))} className="pt-2" />
        </ChartPanel>
        <ChartPanel title="Pipeline" columns={["Stage", "Applications"]} rows={data.pipeline.map((x) => [stageLabel(x.status), x.count])} empty={!t.applications && none}>
          <BarList items={data.pipeline.map((x) => ({ label: stageLabel(x.status), value: x.count }))} />
        </ChartPanel>
        <ChartPanel title="Most common skills" description="Candidates who have each skill" columns={["Skill", "Candidates"]} rows={data.skills.map((s) => [s.skill, s.candidates])} empty={!data.skills.length && none}>
          <BarList items={data.skills.slice(0, 10).map((s) => ({ label: s.skill, value: s.candidates, note: s.category }))} />
        </ChartPanel>
        <ChartPanel title="Skills your jobs ask for" description="Candidates who have each requested skill" columns={["Skill", "Jobs asking", "Candidates"]} rows={data.skill_demand.map((s) => [s.skill, s.jobs, s.candidates])} empty={!data.skill_demand.length && none}>
          <BarList items={data.skill_demand.slice(0, 10).map((s) => ({ label: s.skill, value: s.candidates, note: `Asked for by ${plural(s.jobs, "job")}` }))} />
        </ChartPanel>
        <div className="grid gap-6">
          <ChartPanel title="Experience" columns={["Years", "Candidates"]} rows={data.experience.map((x) => [x.band, x.count])} empty={!t.candidates && none}>
            <BarList items={data.experience.map((x) => ({ label: x.band, value: x.count }))} />
          </ChartPanel>
          <ChartPanel title="Education" description="Highest level found" columns={["Level", "Candidates"]} rows={data.education.map((x) => [educationLabel(x.level), x.count])} empty={!t.candidates && none}>
            <BarList items={data.education.map((x) => ({ label: x.level === "none" ? "Not found" : educationLabel(x.level), value: x.count }))} />
          </ChartPanel>
        </div>
      </div>
      {!!data.jobs.length && (
        <Panel title="Jobs" flush>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-[13px] text-muted-foreground"><th className="px-5 py-2.5 font-medium">Job</th>{["Applications", "Average match", "Shortlisted or further", "Selected"].map((h) => <th key={h} className="px-4 py-2.5 text-right font-medium">{h}</th>)}</tr></thead>
              <tbody>{data.jobs.map((j) => <tr key={j.id} className="border-b last:border-0"><td className="px-5 py-2.5"><Link to={`/jobs/${j.id}`} className="font-medium hover:text-primary hover:underline">{j.title}</Link></td><td className="px-4 text-right">{j.applications}</td><td className="px-4 text-right">{j.average_score?.toFixed(1) ?? "None"}</td><td className="px-4 text-right">{j.advanced}</td><td className="px-4 text-right">{j.selected}</td></tr>)}</tbody>
            </table>
          </div>
        </Panel>
      )}
      <StatRow>
        <Stat label="Resumes uploaded" value={p.resumes} />
        <Stat label="Read successfully" value={p.parsed} note={p.failed ? `${p.failed} failed` : undefined} />
        <Stat label="Average reading time" value={p.average_processing_ms === null ? "None" : `${(p.average_processing_ms / 1000).toFixed(1)} s`} />
        <Stat label="Read from scans" value={p.ocr_resumes} />
      </StatRow>
    </div>
  )
}
