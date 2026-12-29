import { useQuery, useQueryClient } from "@tanstack/react-query"
import { motion } from "framer-motion"
import { CheckCircle2, FileText, Loader2, RotateCw, UploadCloud, XCircle } from "lucide-react"
import { type DragEvent, useEffect, useRef, useState } from "react"
import { Link } from "react-router"
import { Button } from "@/components/ui/button"
import { api, errorMessage } from "@/lib/api"
import { formatBytes, plural } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Resume } from "@/lib/types"
import { cn } from "@/lib/utils"

interface FileResult { filename: string; accepted: boolean; error: string | null; resume_id: string | null }
interface UploadResult { batch_id: string; accepted: number; rejected: number; files: FileResult[] }
interface Limits { max_mb: number; max_files: number }

const TYPES = /\.(pdf|docx|txt)$/i
const ACCEPT = ".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
export const isWaiting = (r: Resume) => r.status === "queued" || r.status === "processing"

/** Mistakes that are clear before anything is sent. The server checks every file again by its content. */
function problemWith(file: File, limits: Limits) {
  if (!TYPES.test(file.name)) return "Only PDF, DOCX and TXT files are supported."
  if (!file.size) return "The file is empty."
  if (file.size > limits.max_mb * 1024 * 1024) return `The file is larger than ${limits.max_mb} MB.`
  return null
}

export function Uploader({ jobId, candidateId, single, reviewPath = "/resumes", onProcessed }: {
  jobId?: string
  candidateId?: string
  single?: boolean
  reviewPath?: string
  onProcessed?: (resumes: Resume[]) => void
}) {
  const client = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [sending, setSending] = useState<{ count: number; share: number } | null>(null)
  const cancel = useRef<AbortController | null>(null)
  const [failed, setFailed] = useState<{ message: string; files: File[] } | null>(null)
  const [refused, setRefused] = useState<FileResult[]>([])
  const [result, setResult] = useState<UploadResult | null>(null)
  const reported = useRef<string | null>(null)

  const { data: batch } = useQuery({
    queryKey: ["batch", result?.batch_id],
    queryFn: ({ signal }) => api.get<Resume[]>(`/resumes/batches/${result!.batch_id}`, undefined, signal),
    enabled: !!result?.accepted,
    refetchInterval: (query) => (query.state.data?.every((r) => !isWaiting(r)) ? false : 1000),
  })
  const done = !!result?.accepted && !!batch?.length && batch.every((r) => !isWaiting(r))
  useEffect(() => {
    if (!done || !batch || reported.current === result!.batch_id) return
    reported.current = result!.batch_id
    void client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "batch" })
    onProcessed?.(batch)
  }, [done, batch, client, onProcessed, result])
  const readAgain = useAction((id: string) => api.post(`/resumes/${id}/reprocess`), { onDone: () => { reported.current = null } })

  const send = async (list: FileList | File[]) => {
    const files = [...list].slice(0, single ? 1 : undefined)
    if (!files.length || sending) return
    setFailed(null)
    setResult(null)
    setRefused([])
    setSending({ count: files.length, share: 0 })
    cancel.current = new AbortController()
    try {
      // Asking first also renews an expired session, so a large upload is not sent twice.
      const limits = await api.get<Limits>("/resumes/limits", undefined, cancel.current.signal)
      if (files.length > limits.max_files) throw new Error(`Upload at most ${limits.max_files} files at a time.`)
      const problems = files.map((f) => problemWith(f, limits))
      setRefused(files.flatMap((f, i) => (problems[i] ? [{ filename: f.name, accepted: false, error: problems[i], resume_id: null }] : [])))
      const good = files.filter((_, i) => !problems[i])
      if (!good.length) return
      const form = new FormData()
      good.forEach((f) => form.append("files", f))
      if (jobId) form.set("job_id", jobId)
      if (candidateId) form.set("candidate_id", candidateId)
      setResult(await api.upload<UploadResult>("/resumes", form, (share) => setSending({ count: good.length, share }), cancel.current.signal))
    } catch (e) {
      if ((e as Error).name !== "AbortError") setFailed({ message: errorMessage(e), files })
    } finally {
      setSending(null)
      if (input.current) input.current.value = ""
    }
  }
  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    setOver(false)
    void send(event.dataTransfer.files)
  }
  const rows = [...refused, ...(result?.files ?? [])]
  const percent = Math.round((sending?.share ?? 0) * 100)
  const read = batch?.filter((r) => !isWaiting(r)).length ?? 0

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn("flex flex-col items-center rounded-xl border border-dashed border-input px-6 py-10 text-center transition-colors", over && "border-primary bg-accent")}
      >
        <UploadCloud className="mb-3 size-7 text-primary" strokeWidth={1.5} aria-hidden />
        {sending ? (
          <>
            <p className="font-medium">{percent < 100 ? `Uploading ${plural(sending.count, "file")}` : "Checking the files"}</p>
            <div role="progressbar" aria-label="Upload" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} className="mt-3 h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-secondary">
              <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${percent}%` }} />
            </div>
            <p className="mt-2 text-sm text-muted-foreground tabular-nums">{percent}%</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => cancel.current?.abort()}>Cancel</Button>
          </>
        ) : (
          <>
            <p className="font-medium">{single ? "Drop your resume here" : "Drop resumes here"}</p>
            <p className="mt-1 text-sm text-muted-foreground">PDF, DOCX or TXT, including scanned pages{single ? "" : ". You can add several at once"}.</p>
            <Button className="mt-4" onClick={() => input.current?.click()}>{single ? "Choose a file" : "Choose files"}</Button>
          </>
        )}
        <input ref={input} type="file" accept={ACCEPT} multiple={!single} className="sr-only" tabIndex={-1} aria-label="Resume files" onChange={(e) => e.target.files && void send(e.target.files)} />
      </div>
      {failed && (
        <div role="alert" className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-destructive/8 px-3 py-2 text-sm text-destructive">
          {failed.message}
          <Button variant="outline" size="sm" className="text-foreground" onClick={() => void send(failed.files)}><RotateCw /> Try again</Button>
        </div>
      )}
      {!!result?.accepted && result.accepted > 1 && <p className="mt-4 text-sm text-muted-foreground" role="status">{read} of {result.accepted} read</p>}
      {!!rows.length && (
        <ul className="mt-3 divide-y rounded-xl border" aria-live="polite">
          {rows.map((file, i) => {
            const resume = batch?.find((r) => r.id === file.resume_id)
            const bad = !file.accepted || resume?.status === "failed"
            const ready = resume?.status === "parsed"
            return (
              <motion.li key={i} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i * 0.03, 0.3), duration: 0.2 }} className="flex items-start gap-3 px-4 py-3 text-sm">
                {bad ? <XCircle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
                  : ready ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
                  : <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-muted-foreground" aria-hidden />}
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{file.filename}</span>
                  <span className={cn("block text-[13px]", bad ? "text-destructive" : "text-muted-foreground")}>
                    {bad ? (file.error ?? resume?.error) : ready ? summary(resume) : resume?.status === "processing" ? "Reading the resume" : "Waiting"}
                  </span>
                </span>
                {ready && (
                  <Button asChild variant="outline" size="sm">
                    <Link to={`${reviewPath}/${resume.id}`}>Review</Link>
                  </Button>
                )}
                {resume?.status === "failed" && (
                  <Button variant="outline" size="sm" disabled={readAgain.isPending} onClick={() => readAgain.mutate(resume.id)}><RotateCw /> Try again</Button>
                )}
              </motion.li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

const summary = (r: Resume) =>
  [r.candidate_name, r.ocr_used && "read from a scan", r.missing.length > 0 && `not found: ${r.missing.map((m) => m.replace("_", " ")).join(", ")}`].filter(Boolean).join(" · ") || "Ready"

export const FileLine = ({ resume }: { resume: Resume }) => (
  <span className="flex min-w-0 items-center gap-2">
    <FileText className="size-4 shrink-0 text-muted-foreground" aria-hidden />
    <span className="truncate" title={resume.filename}>{resume.filename}</span>
    <span className="shrink-0 text-xs text-muted-foreground">{formatBytes(resume.size_bytes)}</span>
  </span>
)
