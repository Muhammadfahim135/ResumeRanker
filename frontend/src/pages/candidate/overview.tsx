import { useQuery } from "@tanstack/react-query"
import { ArrowRight, FileUp } from "lucide-react"
import { type FormEvent, useState } from "react"
import { Link } from "react-router"
import { EmptyState, Loaded, PageHeader, Panel, SkillList, SubmitButton } from "@/components/common"
import { Field } from "@/components/fields"
import { missingLabel } from "@/components/resume-data"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { useUser } from "@/lib/auth"
import { educationLabel, formatYears } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { CandidatePortalProfile } from "@/lib/types"

export const useMyProfile = () => useQuery({ queryKey: ["my-profile"], queryFn: ({ signal }) => api.get<CandidatePortalProfile>("/me/profile", undefined, signal) })

export default function OverviewPage() {
  const user = useUser()
  const query = useMyProfile()
  return (
    <>
      <PageHeader title={`Hello, ${user.full_name.split(" ")[0]}`} description="Your resume, what it says about you, and how to make it clearer. Only you can see this." />
      <Loaded query={query}>{(p) => <Content profile={p} />}</Loaded>
    </>
  )
}

function Content({ profile: p }: { profile: CandidatePortalProfile }) {
  const [editing, setEditing] = useState(false)
  const technical = p.data?.skills.filter((s) => s.kind === "technical").map((s) => s.name) ?? []
  if (!p.resume_id)
    return <Panel><EmptyState icon={FileUp} title="Add your resume to begin" action={<Button asChild><Link to="/my/resumes">Upload a resume</Link></Button>}>You will see what software reads from it, then get suggestions you can accept or ignore.</EmptyState></Panel>
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1.6fr_1fr]">
      <Panel title="Your profile" description="Filled in from your resume. You can change any of it." actions={!editing && <Button variant="outline" size="sm" onClick={() => setEditing(true)}>Edit</Button>}>
        {editing ? <ProfileForm profile={p} onDone={() => setEditing(false)} /> : (
          <dl className="space-y-3 text-sm">
            {([["Name", p.full_name], ["Title", p.headline], ["Email", p.email], ["Phone", p.phone], ["Location", p.location], ["Experience", formatYears(p.experience_years)], ["Education", educationLabel(p.education_level)], ["Summary", p.summary]] as const).map(([label, value]) => (
              <div key={label} className="grid gap-0.5 sm:grid-cols-[8rem_1fr]"><dt className="text-muted-foreground">{label}</dt><dd>{value || <span className="text-muted-foreground">Not added</span>}</dd></div>
            ))}
            <div className="grid gap-1.5 sm:grid-cols-[8rem_1fr]"><dt className="text-muted-foreground">Skills</dt><dd><SkillList skills={technical} max={18} empty="None found" /></dd></div>
          </dl>
        )}
      </Panel>
      <div className="space-y-6">
        <Panel title="Profile completeness">
          <div className="flex items-center gap-3 text-sm"><span className="h-2 flex-1 overflow-hidden rounded-full bg-secondary" role="progressbar" aria-label="Profile completeness" aria-valuenow={p.completeness} aria-valuemin={0} aria-valuemax={100}><span className="block h-full rounded-full bg-primary" style={{ width: `${p.completeness}%` }} /></span><span className="font-medium tabular-nums">{p.completeness}%</span></div>
          <p className="mt-3 text-sm text-muted-foreground">{p.missing_fields.length ? `Still missing: ${p.missing_fields.map(missingLabel).join(", ")}.` : "Everything recruiters usually look for is there."}</p>
        </Panel>
        <Panel title="Next steps" flush>
          <ul className="divide-y text-sm">
            {([["/my/analysis", p.analyses ? "See your resume analysis" : "Analyse your resume", "Ten areas with concrete checks"], ["/my/improve", "Improve the wording", "Clearer sentences for the same facts"], [`/my/resumes/${p.resume_id}`, "Check what was read", "Correct anything that is wrong"]] as const).map(([to, title, text]) => (
              <li key={to}><Link to={to} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-surface"><span><span className="font-medium">{title}</span><span className="block text-muted-foreground">{text}</span></span><ArrowRight className="size-4 text-muted-foreground" aria-hidden /></Link></li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  )
}

function ProfileForm({ profile, onDone }: { profile: CandidatePortalProfile; onDone: () => void }) {
  const save = useAction((body: object) => api.patch("/me/profile", body), { success: "Profile saved", onDone })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    save.mutate(Object.fromEntries(["full_name", "headline", "email", "phone", "location", "summary"].map((k) => [k, (f.get(k) as string).trim() || null])))
  }
  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
      <Field label="Name">{(x) => <Input name="full_name" required defaultValue={profile.full_name ?? ""} {...x} />}</Field>
      <Field label="Title">{(x) => <Input name="headline" defaultValue={profile.headline ?? ""} {...x} />}</Field>
      <Field label="Email">{(x) => <Input name="email" type="email" defaultValue={profile.email ?? ""} {...x} />}</Field>
      <Field label="Phone">{(x) => <Input name="phone" defaultValue={profile.phone ?? ""} {...x} />}</Field>
      <Field label="Location" className="sm:col-span-2">{(x) => <Input name="location" defaultValue={profile.location ?? ""} {...x} />}</Field>
      <Field label="Summary" className="sm:col-span-2">{(x) => <Textarea name="summary" rows={4} defaultValue={profile.summary ?? ""} {...x} />}</Field>
      <div className="flex gap-2 sm:col-span-2"><SubmitButton pending={save.isPending}>Save</SubmitButton><Button type="button" variant="outline" onClick={onDone}>Cancel</Button></div>
    </form>
  )
}
