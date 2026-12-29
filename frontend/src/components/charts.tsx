import { type ReactNode, useState } from "react"
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Button } from "@/components/ui/button"
import { formatShortDate } from "@/lib/format"
import { cn } from "@/lib/utils"
import { Panel } from "./common"

/** One hue for a single series; the second colour is only used when two series share a chart. */
const SERIES = ["var(--chart-1)", "var(--chart-2)"]
const GRID = "var(--chart-grid)"
const TICK = { fontSize: 12, fill: "var(--muted-foreground)" }
/** Marks "not found" by pattern as well as colour. */
const HATCH = "border border-chart-1/60 bg-[repeating-linear-gradient(45deg,transparent_0_2px,color-mix(in_srgb,var(--chart-1)_35%,transparent)_2px_3px)]"

export interface Series {
  key: string
  label: string
}
type Row = Record<string, string | number | null>

/** A titled chart with the same numbers available as a table. */
export function ChartPanel({ title, description, columns, rows, children, empty, className, actions }: {
  title: string
  description?: string
  columns: string[]
  rows: (string | number | null)[][]
  children: ReactNode
  empty?: string | false
  className?: string
  actions?: ReactNode
}) {
  const [table, setTable] = useState(false)
  return (
    <Panel
      title={title}
      description={description}
      className={className}
      actions={
        !empty && (
          <>
            {actions}
            <Button variant="ghost" size="xs" className="text-muted-foreground" aria-pressed={table} onClick={() => setTable(!table)}>
              {table ? "Show chart" : "Show table"}
            </Button>
          </>
        )
      }
    >
      {empty ? (
        <p className="py-10 text-center text-sm text-muted-foreground">{empty}</p>
      ) : table ? (
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                {columns.map((c, i) => (
                  <th key={c} scope="col" className={cn("py-1.5 font-medium", i > 0 && "text-right")}>
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i} className="border-b last:border-0">
                  {row.map((cell, j) => (
                    <td key={j} className={cn("py-1.5", j > 0 && "text-right")}>
                      {cell ?? "Not assessed"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        children
      )}
    </Panel>
  )
}

function ChartTooltip({ active, payload, label, series, format }: {
  active?: boolean
  payload?: { dataKey?: unknown; value?: unknown }[]
  label?: string | number
  series: Series[]
  format?: (label: string) => string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-[13px] shadow-lg">
      <p className="text-muted-foreground">{format ? format(String(label)) : label}</p>
      {payload.map((p) => {
        const index = series.findIndex((s) => s.key === p.dataKey)
        return (
          <p key={String(p.dataKey)} className="flex items-center gap-1.5 font-medium tabular-nums">
            <span className="size-2 rounded-full" style={{ background: SERIES[index] }} aria-hidden />
            {String(p.value)} <span className="font-normal text-muted-foreground">{series[index]?.label}</span>
          </p>
        )
      })}
    </div>
  )
}

const Legend = ({ series }: { series: Series[] }) =>
  series.length < 2 ? null : (
    <ul className="mb-2 flex flex-wrap gap-4 text-[13px] text-muted-foreground">
      {series.map((s, i) => (
        <li key={s.key} className="flex items-center gap-1.5">
          <span className="h-0.5 w-3.5 rounded-full" style={{ background: SERIES[i] }} aria-hidden />
          {s.label}
        </li>
      ))}
    </ul>
  )

export function TrendChart({ data, series, height = 220, label }: { data: Row[]; series: Series[]; height?: number; label: string }) {
  return (
    <figure aria-label={label}>
      <Legend series={series} />
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -20 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="date" tickFormatter={formatShortDate} tick={TICK} tickLine={false} axisLine={{ stroke: GRID }} minTickGap={40} />
          <YAxis allowDecimals={false} tick={TICK} tickLine={false} axisLine={false} width={48} />
          <Tooltip cursor={{ stroke: "var(--chart-cursor)" }} content={<ChartTooltip series={series} format={formatShortDate} />} />
          {series.map((s, i) => (
            <Line key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={SERIES[i]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  )
}

export function ColumnChart({ data, x, series, height = 220, label }: { data: Row[]; x: string; series: Series; height?: number; label: string }) {
  return (
    <figure aria-label={label}>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -20 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey={x} tick={TICK} tickLine={false} axisLine={{ stroke: GRID }} interval={0} />
          <YAxis allowDecimals={false} tick={TICK} tickLine={false} axisLine={false} width={48} />
          <Tooltip cursor={{ fill: "var(--secondary)" }} content={<ChartTooltip series={[series]} />} />
          <Bar dataKey={series.key} name={series.label} fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </figure>
  )
}

/** Horizontal bars with a direct label on every row. Built in HTML so long names wrap and stay readable. */
export function BarList({ items, max, format = String, className }: {
  items: { label: ReactNode; value: number | null; key?: string; note?: string }[]
  max?: number
  format?: (value: number) => string
  className?: string
}) {
  const top = max ?? Math.max(1, ...items.map((i) => i.value ?? 0))
  return (
    <ul className={cn("space-y-2.5", className)}>
      {items.map((item, i) => (
        <li key={item.key ?? i} className="group grid grid-cols-[minmax(6.5rem,42%)_1fr_auto] items-center gap-3 text-sm" title={item.note}>
          <span className="leading-snug text-foreground/85">{item.label}</span>
          <span className="h-3 overflow-hidden rounded-r-[4px]" aria-hidden>
            {item.value !== null && item.value > 0 && (
              <span className="block h-full rounded-r-[4px] bg-chart-1 transition-opacity group-hover:opacity-80" style={{ width: `${Math.max((item.value / top) * 100, 1)}%` }} />
            )}
          </span>
          <span className="min-w-8 text-right text-[13px] font-medium tabular-nums">
            {item.value === null ? <span className="font-normal text-muted-foreground">Not assessed</span> : format(item.value)}
          </span>
        </li>
      ))}
    </ul>
  )
}

/** Matched against total, as two stacked parts with a gap. */
export function CoverageBars({ items }: { items: { label: string; matched: number; missing: number }[] }) {
  const top = Math.max(1, ...items.map((i) => i.matched + i.missing))
  return (
    <div>
      <ul className="mb-3 flex gap-4 text-[13px] text-muted-foreground">
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-[3px] bg-chart-1" aria-hidden /> Found in the resume
        </li>
        <li className="flex items-center gap-1.5">
          <span className={cn("size-2.5 rounded-[3px]", HATCH)} aria-hidden /> Not found
        </li>
      </ul>
      <ul className="space-y-2.5">
        {items.map((item) => (
          <li key={item.label} className="grid grid-cols-[minmax(7rem,34%)_1fr_auto] items-center gap-3 text-sm">
            <span className="truncate text-foreground/85" title={item.label}>{item.label}</span>
            <span className="flex h-3 gap-0.5" aria-hidden>
              {item.matched > 0 && <span className="rounded-[3px] bg-chart-1" style={{ width: `${(item.matched / top) * 100}%` }} />}
              {item.missing > 0 && (
                <span className={cn("rounded-[3px]", HATCH)} style={{ width: `${(item.missing / top) * 100}%` }} />
              )}
            </span>
            <span className="text-[13px] tabular-nums">
              {item.matched} of {item.matched + item.missing}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
