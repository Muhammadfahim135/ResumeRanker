import { ChevronDown } from "lucide-react"
import { Field } from "@/components/fields"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"

export interface Target { title: string; text: string }
export const targetBody = (t: Target) => (t.text.trim().length >= 40 ? { job_title: t.title.trim() || "This job", job_text: t.text.trim() } : {})

/** An advert the person wants to apply to. It is only used for this comparison. */
export function TargetJob({ value, onChange }: { value: Target; onChange: (t: Target) => void }) {
  const short = value.text.trim().length > 0 && value.text.trim().length < 40
  return (
    <details className="group mb-4 w-full rounded-xl border">
      <summary className="flex list-none items-center justify-between px-5 py-3 text-sm font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden">
        Compare with a job advert (optional)<ChevronDown className="size-4 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <div className="space-y-4 border-t p-5">
        <Field label="Job title">{(p) => <Input maxLength={160} value={value.title} onChange={(e) => onChange({ ...value, title: e.target.value })} {...p} />}</Field>
        <Field label="Advert text" error={short ? "Paste a little more, at least a sentence or two." : undefined} hint="Paste the description and requirements.">{(p) => <Textarea rows={7} maxLength={20000} value={value.text} onChange={(e) => onChange({ ...value, text: e.target.value })} {...p} />}</Field>
      </div>
    </details>
  )
}
