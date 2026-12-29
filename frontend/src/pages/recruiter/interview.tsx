import { useQuery } from "@tanstack/react-query"
import { ChevronDown, Copy, Loader2, MessagesSquare, Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"
import { Badge, EmptyState, ErrorState, Generated, LoadingRows, Notice, PageHeader, Panel } from "@/components/common"
import { PairPicker } from "@/components/pickers"
import { Button } from "@/components/ui/button"
import { useFilters } from "@/hooks/use-params"
import { api } from "@/lib/api"
import { useAction } from "@/lib/queries"
import type { InterviewQuestion, QuestionCategory, QuestionSet } from "@/lib/types"
import { cn } from "@/lib/utils"

const CATEGORIES: { value: QuestionCategory; label: string }[] = [{ value: "technical", label: "Technical" }, { value: "project", label: "Projects" }, { value: "behavioral", label: "Behavioural" }, { value: "scenario", label: "Scenarios" }, { value: "hr", label: "HR" }]
const LEVEL = { foundation: "Foundation", intermediate: "Intermediate", advanced: "Advanced" }

export default function InterviewPage() {
  const { values, set } = useFilters("candidate", "job")
  const [chosen, setChosen] = useState<QuestionCategory[]>(CATEGORIES.map((c) => c.value))
  const ready = !!(values.candidate && values.job)
  const pair = { candidate_id: values.candidate, job_id: values.job }
  const query = useQuery({ queryKey: ["questions", pair], queryFn: ({ signal }) => api.get<QuestionSet>("/interview-questions", pair, signal), enabled: ready })
  const run = useAction(() => api.post<QuestionSet>("/interview-questions", { ...pair, categories: chosen }), { success: "Questions ready" })
  const questions = query.data?.questions ?? []
  const copy = () => navigator.clipboard.writeText(CATEGORIES.flatMap((c) => { const list = questions.filter((q) => q.category === c.value); return list.length ? [`${c.label}\n${list.map((q, i) => `${i + 1}. ${q.question}`).join("\n")}`] : [] }).join("\n\n")).then(() => toast.success("Questions copied"), () => toast.error("Copying is blocked in this browser."))
  return (
    <>
      <PageHeader title="Interview questions" description="Based on this job and this resume, with what to listen for in an answer." actions={!!questions.length && <Button variant="outline" onClick={copy}><Copy /> Copy all</Button>} />
      <PairPicker candidate={values.candidate} job={values.job} onChange={set} />
      <div className="mb-6 flex flex-wrap items-center gap-2" role="group" aria-label="Kinds of questions">
        {CATEGORIES.map((c) => { const on = chosen.includes(c.value); return <button key={c.value} type="button" aria-pressed={on} onClick={() => setChosen(on ? chosen.filter((x) => x !== c.value) : [...chosen, c.value])} className={cn("rounded-md border px-3 py-1.5 text-sm", on ? "border-primary bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-secondary")}>{c.label}</button> })}
        <Button disabled={!ready || !chosen.length || run.isPending} onClick={() => run.mutate()}>{run.isPending && <Loader2 className="animate-spin" />}{questions.length ? "Write new questions" : "Write questions"}</Button>
      </div>
      {!ready ? <Panel><EmptyState icon={MessagesSquare} title="Choose a candidate and a job" /></Panel>
        : query.isPending ? <Panel flush><LoadingRows /></Panel>
        : query.isError ? <Panel><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>
        : !questions.length ? <Panel><EmptyState icon={MessagesSquare} title="No questions yet">Choose the kinds you need and press Write questions. New questions replace old ones of the same kind.</EmptyState></Panel>
        : (
          <div className="space-y-6">
            <p className="flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground"><Generated engine={questions[0].engine} />Ask every candidate for a job the same core questions, so their answers can be compared fairly.</p>
            {run.data?.notice && <Notice>{run.data.notice}</Notice>}
            {CATEGORIES.map((c) => { const list = questions.filter((q) => q.category === c.value); return list.length ? <Panel key={c.value} title={c.label} flush><ul className="divide-y">{list.map((q) => <Question key={q.id} question={q} />)}</ul></Panel> : null })}
          </div>
        )}
    </>
  )
}

function Question({ question: q }: { question: InterviewQuestion }) {
  const remove = useAction(() => api.delete(`/interview-questions/${q.id}`))
  return (
    <li className="flex items-start gap-2 px-5 py-3.5 text-sm">
      <details className="group min-w-0 flex-1">
        <summary className="flex list-none items-start gap-3 rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden">
          <ChevronDown className="mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden />
          <span className="flex-1"><span className="font-medium">{q.question}</span><span className="mt-0.5 block text-[13px] text-muted-foreground">{q.based_on}</span></span>
          <Badge>{LEVEL[q.difficulty]}</Badge>
        </summary>
        <div className="mt-3 ml-7 grid gap-4 rounded-lg bg-surface p-4 sm:grid-cols-2">
          <div><h3 className="mb-1 text-[13px]">What to look for</h3><ul className="list-disc space-y-1 pl-4">{q.evaluation_criteria.map((x) => <li key={x}>{x}</li>)}</ul></div>
          <div><h3 className="mb-1 text-[13px]">A good answer</h3><p>{q.answer_guidance}</p></div>
        </div>
      </details>
      <Button variant="ghost" size="icon-sm" aria-label="Delete question" disabled={remove.isPending} onClick={() => remove.mutate()}><Trash2 /></Button>
    </li>
  )
}
