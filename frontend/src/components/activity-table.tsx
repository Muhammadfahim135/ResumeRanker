import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { Activity } from "lucide-react"
import { useState } from "react"
import { api } from "@/lib/api"
import { actionLabel, formatDateTime } from "@/lib/format"
import type { ActivityItem, Page } from "@/lib/types"
import { EmptyState, Loaded, Pagination, Panel } from "./common"

export function ActivityTable({ path, title, showActor }: { path: string; title?: string; showActor?: boolean }) {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ["activity", path, page], queryFn: ({ signal }) => api.get<Page<ActivityItem>>(path, { page }, signal), placeholderData: keepPreviousData })
  return (
    <Panel title={title} flush>
      <Loaded query={query}>
        {(data) => data.items.length ? (
          <>
            <ul className="divide-y">
              {data.items.map((a) => (
                <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5 px-5 py-2.5 text-sm">
                  <span>{showActor && <span className="font-medium">{a.actor ?? "Someone"} </span>}<span className={showActor ? "text-muted-foreground" : undefined}>{actionLabel(a.action)}</span>{a.entity_label && <span className="text-muted-foreground"> · {a.entity_label}</span>}</span>
                  <span className="text-[13px] text-muted-foreground">{formatDateTime(a.created_at)}</span>
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        ) : <EmptyState icon={Activity} title="Nothing recorded yet" />}
      </Loaded>
    </Panel>
  )
}
