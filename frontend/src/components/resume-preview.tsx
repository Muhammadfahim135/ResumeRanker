import { useQuery } from "@tanstack/react-query"
import { Download, FileText, Loader2 } from "lucide-react"
import { useEffect, useRef } from "react"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import type { Resume } from "@/lib/types"
import { cn } from "@/lib/utils"
import { ErrorState } from "./common"
import { useDownload } from "./download-menu"

/** The original file. PDFs open in place. Word and text files show the text that was read, beside a download. */
export function ResumePreview({ resume, className }: { resume: Resume; className?: string }) {
  const isPdf = resume.content_type === "application/pdf"
  const { busy, start } = useDownload()
  const query = useQuery({
    queryKey: ["resume-file", resume.id],
    queryFn: () => api.blob(`/resumes/${resume.id}/file`, { disposition: "inline" }),
    enabled: isPdf,
    staleTime: Infinity,
    gcTime: 60_000,
  })
  const text = useQuery({
    queryKey: ["resume-data", resume.id],
    queryFn: ({ signal }) => api.get<{ raw_text: string | null }>(`/resumes/${resume.id}/data`, undefined, signal),
    enabled: !isPdf && resume.status === "parsed",
  })
  const frame = useRef<HTMLIFrameElement>(null)
  useEffect(() => {
    if (!query.data || !frame.current) return
    const url = URL.createObjectURL(new Blob([query.data], { type: "application/pdf" }))
    frame.current.src = url
    return () => URL.revokeObjectURL(url)
  }, [query.data])
  return (
    <div className={cn("flex h-[75vh] flex-col overflow-hidden rounded-xl border", className)}>
      <div className="flex items-center justify-between gap-3 border-b bg-surface px-4 py-2 text-sm">
        <span className="truncate font-medium" title={resume.filename}>{resume.filename}</span>
        <Button variant="ghost" size="sm" disabled={busy} onClick={() => void start(`/resumes/${resume.id}/file`)}>
          <Download /> Download
        </Button>
      </div>
      {!isPdf && text.data?.raw_text ? (
        <>
          {resume.content_type !== "text/plain" && <p className="border-b px-4 py-2 text-xs text-muted-foreground">Text of the Word file. Download it to see the original layout.</p>}
          <div className="flex-1 overflow-y-auto whitespace-pre-wrap break-words p-5 text-sm leading-relaxed" tabIndex={0} role="region" aria-label={`Text of ${resume.filename}`}>{text.data.raw_text}</div>
        </>
      ) : !isPdf ? (
        <div className="grid flex-1 place-items-center p-6 text-center text-sm text-muted-foreground">
          <div>
            <FileText className="mx-auto mb-2 size-6" strokeWidth={1.5} aria-hidden />
            This file cannot be shown in the browser. Download it to see the original.
          </div>
        </div>
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : query.data ? (
        <iframe ref={frame} title={`Original resume, ${resume.filename}`} className="w-full flex-1" />
      ) : (
        <div className="grid flex-1 place-items-center" role="status" aria-label="Loading the file"><Loader2 className="size-5 animate-spin text-muted-foreground" /></div>
      )}
    </div>
  )
}
