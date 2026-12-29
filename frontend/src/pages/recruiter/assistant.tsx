import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowUp, MessageSquareText, Plus, Trash2 } from "lucide-react"
import { type FormEvent, useEffect, useState } from "react"
import { Link } from "react-router"
import { toast } from "sonner"
import { Generated, LoadingRows, PageHeader } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { Button } from "@/components/ui/button"
import { useFilters } from "@/hooks/use-params"
import { api, ApiError, errorMessage } from "@/lib/api"
import { timeAgo } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { AssistantMessage } from "@/lib/types"
import { cn } from "@/lib/utils"

interface Conversation { id: string; title: string; updated_at: string }
interface Reply { conversation_id: string; question: AssistantMessage; answer: AssistantMessage }
const STARTERS = ["Show the top candidates for my newest job", "Who knows Python and SQL?", "Which candidates need a manual check?", "Who has more than 5 years of experience?", "How many candidates are shortlisted?"]

export default function AssistantPage() {
  const { values, set } = useFilters("conversation")
  const id = values.conversation
  const client = useQueryClient()
  const [text, setText] = useState("")
  const list = useQuery({ queryKey: ["conversations"], queryFn: ({ signal }) => api.get<Conversation[]>("/assistant/conversations", undefined, signal) })
  const chat = useQuery({ queryKey: ["conversation", id], queryFn: ({ signal }) => api.get<{ messages: AssistantMessage[] }>(`/assistant/conversations/${id}`, undefined, signal), enabled: !!id })
  const ask = useMutation({
    mutationFn: (question: string) => api.post<Reply>("/assistant/ask", { question, ...(id && { conversation_id: id }) }),
    onSuccess: (r) => {
      client.setQueryData<{ messages: AssistantMessage[] }>(["conversation", r.conversation_id], (old) => ({ ...old, messages: [...(old?.messages ?? []), r.question, r.answer] }))
      void client.invalidateQueries({ queryKey: ["conversations"] })
      if (!id) set({ conversation: r.conversation_id })
    },
    onError: (error, question) => { toast.error(errorMessage(error)); setText(question) },
  })
  const remove = useAction((c: string) => api.delete(`/assistant/conversations/${c}`), { success: "Conversation deleted", onDone: (_, c) => c === id && set({ conversation: "" }) })
  const messages = id ? (chat.data?.messages ?? []) : []
  const send = (question: string) => { const q = question.trim(); if (q && !ask.isPending) { setText(""); ask.mutate(q) } }
  useEffect(() => { if (messages.length || ask.isPending) window.scrollTo({ top: document.documentElement.scrollHeight }) }, [messages.length, ask.isPending])
  const suggestions = messages.at(-1)?.payload?.suggestions ?? (messages.length ? [] : STARTERS)

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_15rem]">
      <div className="flex min-h-[calc(100dvh-8rem)] min-w-0 flex-col">
        <PageHeader title="Assistant" description="Ask about your own jobs and candidates. Answers are looked up in your data; people make the decisions." />
        <div className="flex-1 space-y-6" aria-live="polite">
          {id && chat.isPending && <LoadingRows rows={3} className="px-0" />}
          {id && chat.isError && <p className="text-sm text-muted-foreground">{chat.error instanceof ApiError && chat.error.status === 404 ? "This conversation no longer exists." : errorMessage(chat.error)}</p>}
          {!id && !ask.isPending && <div className="flex flex-col items-center py-12 text-center"><MessageSquareText className="mb-3 size-6 text-primary" strokeWidth={1.5} aria-hidden /><p className="font-medium">What would you like to know?</p></div>}
          {messages.map((m) => <Message key={m.id} message={m} />)}
          {ask.isPending && <><p className="ml-auto w-fit max-w-[85%] rounded-xl bg-accent px-4 py-2.5 text-sm">{ask.variables}</p><p className="text-sm text-muted-foreground" role="status">Looking that up</p></>}
        </div>
        <div className="sticky bottom-0 bg-background pt-4 pb-2">
          {!!suggestions.length && !ask.isPending && <ul className="mb-3 flex flex-wrap gap-2">{suggestions.map((s) => <li key={s}><button type="button" onClick={() => send(s)} className="rounded-lg border bg-card px-3 py-1.5 text-left text-[13px] hover:bg-secondary">{s}</button></li>)}</ul>}
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(text) }} className="flex items-center gap-2 rounded-xl border border-input bg-card p-1.5 pl-4 shadow-sm focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50">
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Ask a question" aria-label="Your question" className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
            <Button type="submit" size="icon" aria-label="Send" disabled={!text.trim() || ask.isPending}><ArrowUp /></Button>
          </form>
        </div>
      </div>
      <aside className="max-lg:border-t max-lg:pt-4 lg:pt-1">
        <Button variant="outline" className="mb-3 w-full" onClick={() => set({ conversation: "" })}><Plus /> New conversation</Button>
        <ul className="space-y-0.5">
          {list.data?.map((c) => (
            <li key={c.id} className={cn("group flex items-center rounded-md hover:bg-secondary", c.id === id && "bg-accent")}>
              <button type="button" onClick={() => set({ conversation: c.id })} className="min-w-0 flex-1 px-2.5 py-1.5 text-left text-sm"><span className="block truncate">{c.title}</span><span className="block text-xs text-muted-foreground">{timeAgo(c.updated_at)}</span></button>
              <Confirm trigger={<Button variant="ghost" size="icon-xs" className="mr-1 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 max-lg:opacity-100" aria-label={`Delete ${c.title}`}><Trash2 /></Button>} title="Delete this conversation?" description="Its questions and answers are removed. Your jobs and candidates are not affected." action="Delete" onConfirm={() => remove.mutate(c.id)} />
            </li>
          ))}
        </ul>
      </aside>
    </div>
  )
}

export function Message({ message: m }: { message: AssistantMessage }) {
  if (m.author === "user") return <p className="ml-auto w-fit max-w-[85%] rounded-xl bg-accent px-4 py-2.5 text-sm whitespace-pre-line">{m.content}</p>
  const p = m.payload
  return (
    <div className="max-w-3xl text-sm">
      <p className="leading-relaxed whitespace-pre-line">{m.content}</p>
      {!!p?.rows.length && (
        <div className="mt-3 overflow-x-auto rounded-xl border">
          <table className="w-full">
            <thead><tr className="border-b bg-surface text-left text-[13px] text-muted-foreground">{p.columns.map((c, i) => <th key={i} className="px-4 py-2 font-medium">{c}</th>)}</tr></thead>
            <tbody>{p.rows.map((r, i) => <tr key={i} className="border-b align-top last:border-0">{r.cells.map((cell, j) => <td key={j} className="px-4 py-2">{j === 0 && r.link ? <Link to={r.link} className="font-medium hover:text-primary hover:underline">{cell}</Link> : cell}</td>)}</tr>)}</tbody>
          </table>
        </div>
      )}
      {p && p.engine !== "built-in" && <Generated engine={p.engine} className="mt-2" />}
      {p?.notice && <p className="mt-2 text-[13px] text-muted-foreground">{p.notice}</p>}
    </div>
  )
}
