import { ListOrdered } from "lucide-react"
import { Link, Navigate } from "react-router"
import { EmptyState, Loaded, PageHeader, Panel } from "@/components/common"
import { Button } from "@/components/ui/button"
import { useJobs } from "@/lib/queries"

/** Opens the ranking of the job that most likely matters: open, with the most candidates. */
export default function RankingHome() {
  return (
    <Loaded query={useJobs({ page_size: 100 })}>
      {({ items }) => {
        const best = [...items].sort((a, b) => Number(b.status === "open") - Number(a.status === "open") || b.stats.candidates - a.stats.candidates)[0]
        if (best) return <Navigate to={`/jobs/${best.id}/ranking`} replace />
        return (
          <>
            <PageHeader title="Ranking" />
            <Panel><EmptyState icon={ListOrdered} title="Create a job to rank candidates" action={<Button asChild size="sm"><Link to="/jobs/new">Create a job</Link></Button>} /></Panel>
          </>
        )
      }}
    </Loaded>
  )
}
