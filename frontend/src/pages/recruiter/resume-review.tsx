import { useQuery } from "@tanstack/react-query"
import { Pencil, RotateCw } from "lucide-react"
import { useState } from "react"
import { Link, useParams } from "react-router"
import { Loaded, Notice, PageHeader, Panel } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { missingLabel, ResumeDataView } from "@/components/resume-data"
import { ResumeDataForm } from "@/components/resume-data-form"
import { ResumePreview } from "@/components/resume-preview"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { useUser } from "@/lib/auth"
import { plural } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Resume, ResumeData } from "@/lib/types"

interface Stored { resume: Resume; data: ResumeData; version_kind: string; version_no: number; scores_refreshed?: number }

/** The original file beside what was read from it, so mistakes are easy to spot and correct. */
export default function ResumeReviewPage() {
  const { resumeId } = useParams()
  const candidateSide = useUser().role === "candidate"
  const query = useQuery({ queryKey: ["resume-data", resumeId], queryFn: ({ signal }) => api.get<Stored>(`/resumes/${resumeId}/data`, undefined, signal) })
  const back = candidateSide ? { to: "/my/resumes", label: "My resumes" } : { to: "/resumes", label: "Resumes" }
  return <Loaded query={query} rows={8}>{(stored) => <Content key={`${stored.resume.id}-${stored.version_no}`} stored={stored} back={back} candidateSide={candidateSide} />}</Loaded>
}

function Content({ stored, back, candidateSide }: { stored: Stored; back: { to: string; label: string }; candidateSide: boolean }) {
  const { resume, data } = stored
  const [editing, setEditing] = useState(false)
  const save = useAction((body: unknown) => api.put<Stored>(`/resumes/${resume.id}/data`, body), {
    success: (r) => (r.scores_refreshed ? `Saved. ${plural(r.scores_refreshed, "score")} updated.` : "Corrections saved"),
    onDone: () => setEditing(false),
  })
  const again = useAction(() => api.post(`/resumes/${resume.id}/reprocess`), { success: "Reading the file again" })
  return (
    <>
      <PageHeader title={data.full_name ?? resume.filename} back={back} description="Compare what was read with the original, and correct anything that is wrong."
        actions={
          <>
            {!candidateSide && resume.candidate_id && <Button asChild variant="outline"><Link to={`/candidates/${resume.candidate_id}`}>Open profile</Link></Button>}
            {stored.version_kind === "corrected"
              ? <Confirm trigger={<Button variant="outline" disabled={again.isPending}><RotateCw /> Read again</Button>} title="Read the file again?" description="This starts over from the original file. Your corrections will no longer be used, but they stay in the version history." action="Read again" onConfirm={() => again.mutate()} />
              : <Button variant="outline" disabled={again.isPending} onClick={() => again.mutate()}><RotateCw /> Read again</Button>}
            {!editing && <Button onClick={() => setEditing(true)}><Pencil /> Correct details</Button>}
          </>
        }
      />
      {(!!resume.warnings.length || !!data.missing.length) && (
        <Notice tone={resume.warnings.length ? "amber" : "neutral"} className="mb-6">
          {resume.warnings.map((w) => <p key={w}>{w}</p>)}
          {!!data.missing.length && <p>Not found: {data.missing.map(missingLabel).join(", ")}.</p>}
        </Notice>
      )}
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Panel title={editing ? "Correct details" : "Read from the resume"} description={stored.version_kind === "corrected" ? `Corrected by hand, version ${stored.version_no}` : "Extracted automatically"} className="max-xl:order-2">
          {editing ? <ResumeDataForm data={data} saving={save.isPending} onSave={(d) => save.mutate(d)} onCancel={() => setEditing(false)} /> : (
            <>
              <dl className="mb-4 space-y-1.5 border-b pb-4 text-sm">
                {([["Name", data.full_name], ["Title", data.headline], ["Email", data.email], ["Phone", data.phone], ["Location", data.location]] as const).map(([label, value]) => (
                  <div key={label} className="flex gap-2"><dt className="w-16 shrink-0 text-muted-foreground">{label}</dt><dd className="min-w-0 break-words">{value ?? <span className="text-muted-foreground">Not found</span>}</dd></div>
                ))}
              </dl>
              <ResumeDataView data={data} />
            </>
          )}
        </Panel>
        <ResumePreview resume={resume} className="xl:sticky xl:top-6" />
      </div>
    </>
  )
}
