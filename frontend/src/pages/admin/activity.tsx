import { ActivityTable } from "@/components/activity-table"
import { PageHeader } from "@/components/common"

export default function ActivityPage() {
  return (
    <>
      <PageHeader title="Activity log" description="Who did what, and when. Candidate names are left out." />
      <ActivityTable path="/admin/activity" showActor />
    </>
  )
}
