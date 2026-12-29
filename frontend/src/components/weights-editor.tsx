import { Slider } from "@/components/ui/slider"
import { SIGNALS } from "@/lib/format"
import type { Weights } from "@/lib/types"

export const totalWeight = (weights: Weights) => Object.values(weights).reduce((a, b) => a + b, 0)
/** The share each signal really gets, in whole percent. Weights are scaled to 100% whatever they add up to,
 *  and the points lost to rounding go to the largest remainders so the shares also add up to 100. */
export const weightShare = (weights: Weights, key: keyof Weights) => {
  const total = totalWeight(weights)
  if (!total) return 0
  const exact = SIGNALS.map((s) => ({ key: s.key, value: (weights[s.key] / total) * 100 }))
  const spare = Math.round(100 - exact.reduce((sum, s) => sum + Math.floor(s.value), 0))
  const raised = [...exact].sort((a, b) => (b.value % 1) - (a.value % 1)).slice(0, spare).map((s) => s.key)
  return Math.floor((weights[key] / total) * 100) + (raised.includes(key) ? 1 : 0)
}

export function WeightsEditor({ value, onChange, disabled }: { value: Weights; onChange: (weights: Weights) => void; disabled?: boolean }) {
  return (
    <div className="space-y-4">
      {SIGNALS.map(({ key, label, hint }) => (
        <div key={key}>
          <div className="flex items-baseline justify-between text-sm">
            <span className="font-medium">{label}</span>
            <span className="tabular-nums">{weightShare(value, key)}%</span>
          </div>
          <p className="mb-2 text-[13px] text-muted-foreground">{hint}</p>
          <Slider aria-label={`${label} weight`} min={0} max={100} step={5} disabled={disabled} value={[value[key]]} onValueChange={([v]) => onChange({ ...value, [key]: v })} />
        </div>
      ))}
      {totalWeight(value) === 0 && <p className="text-sm text-destructive">At least one weight must be above zero.</p>}
    </div>
  )
}
