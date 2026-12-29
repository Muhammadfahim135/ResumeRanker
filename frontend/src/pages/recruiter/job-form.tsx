import { zodResolver } from "@hookform/resolvers/zod"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { Loader2, Sparkles } from "lucide-react"
import { useState } from "react"
import { Controller, useForm } from "react-hook-form"
import { useNavigate, useParams } from "react-router"
import { toast } from "sonner"
import { z } from "zod"
import { Generated, Loaded, Notice, PageHeader, Panel, SubmitButton } from "@/components/common"
import { Choice, Field, SkillInput } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { useDebounced } from "@/hooks/use-params"
import { api, ApiError, errorMessage } from "@/lib/api"
import { EDUCATION, EMPLOYMENT_TYPES, JOB_STATUSES, LEVELS, plural } from "@/lib/format"
import { useAction, useJob } from "@/lib/queries"
import type { Job } from "@/lib/types"
import { type Advert, AdvertDialog } from "./advert-dialog"

const years = z.string().trim().regex(/^$|^\d{1,2}(\.\d)?$/, "Enter a number of years.")
const schema = z
  .object({
    title: z.string().trim().min(1, "Give the job a title.").max(160),
    department: z.string().trim().max(160), location: z.string().trim().max(160),
    employment_type: z.string(), experience_level: z.string(), min_years: years, max_years: years,
    education_level: z.string(), education_fields: z.array(z.string()).max(10, "Use at most 10 fields."),
    description: z.string().trim().min(20, "Write at least a sentence or two.").max(20000),
    responsibilities: z.string(), qualifications: z.string(),
    required_skills: z.array(z.string()).max(40), preferred_skills: z.array(z.string()).max(40), status: z.string(),
  })
  .refine((v) => !v.max_years || Number(v.max_years) >= Number(v.min_years || 0), { path: ["max_years"], message: "This must not be below the minimum." })
type Values = z.infer<typeof schema>

const EMPTY: Values = { title: "", department: "", location: "", employment_type: "full_time", experience_level: "", min_years: "", max_years: "", education_level: "none", education_fields: [], description: "", responsibilities: "", qualifications: "", required_skills: [], preferred_skills: [], status: "open" }
const lines = (text: string) => text.split("\n").map((l) => l.replace(/^[•\-*]\s*/, "").trim()).filter(Boolean)
const toForm = (j: Job): Values => ({
  title: j.title, department: j.department ?? "", location: j.location ?? "", employment_type: j.employment_type ?? "", experience_level: j.experience_level ?? "",
  min_years: j.min_years ? String(j.min_years) : "", max_years: j.max_years ? String(j.max_years) : "", education_level: j.education_level, education_fields: j.education_fields,
  description: j.description, responsibilities: j.responsibilities.join("\n"), qualifications: j.qualifications.join("\n"),
  required_skills: j.required_skills, preferred_skills: j.preferred_skills, status: j.status,
})

export default function JobFormPage() {
  const { jobId } = useParams()
  const job = useJob(jobId)
  if (!jobId) return <JobForm />
  return <Loaded query={job}>{(data) => <JobForm key={data.id} job={data} />}</Loaded>
}

interface Draft {
  description: string; responsibilities: string[]; required_qualifications: string[]; preferred_qualifications: string[]
  experience_expectations: string; min_years: number; engine: string; notice: string | null
}

function JobForm({ job }: { job?: Job }) {
  const navigate = useNavigate()
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: job ? toForm(job) : EMPTY })
  const { register, control, setError, getValues, setValue, formState: { errors } } = form
  const [draft, setDraft] = useState<Draft | null>(null)
  const save = useAction(
    (v: Values) => {
      const body = {
        ...v, department: v.department || null, location: v.location || null, employment_type: v.employment_type || null, experience_level: v.experience_level || null,
        min_years: Number(v.min_years || 0), max_years: v.max_years ? Number(v.max_years) : null, responsibilities: lines(v.responsibilities), qualifications: lines(v.qualifications),
        weights: job?.weights ?? null,
      }
      return job ? api.put<Job>(`/jobs/${job.id}`, body) : api.post<Job>("/jobs", body)
    },
    { success: job ? "Job saved" : "Job created", onDone: (saved) => navigate(`/jobs/${saved.id}`), quiet: true },
  )
  const submit = form.handleSubmit((values) =>
    save.mutate(values, {
      onError: (error) => {
        const known = error instanceof ApiError ? Object.entries(error.fields).filter(([key]) => key in values) : []
        known.forEach(([key, message]) => setError(key as keyof Values, { message }))
        if (!known.length) toast.error(errorMessage(error))
      },
    }),
  )
  const generate = useAction(
    () => {
      const v = getValues()
      return api.post<Draft>("/jobs/generate", {
        title: v.title.trim(), department: v.department || null, location: v.location || null, experience_level: v.experience_level || null, required_skills: v.required_skills,
        preferred_skills: v.preferred_skills, education_level: v.education_level, education_fields: v.education_fields, responsibilities: lines(v.responsibilities),
      })
    },
    {
      onDone: (d) => {
        setValue("description", `${d.description}\n\n${d.experience_expectations}`.trim(), { shouldValidate: true })
        setValue("responsibilities", d.responsibilities.join("\n"))
        setValue("qualifications", [...d.required_qualifications, ...d.preferred_qualifications.map((q) => `Preferred: ${q.replace(/^preferred:\s*/i, "")}`)].join("\n"))
        if (!getValues("min_years") && d.min_years) setValue("min_years", String(d.min_years))
        setDraft(d)
      },
    },
  )
  const [advert, setAdvert] = useState("")
  /** Fills only what the advert mentions, so nothing already typed is emptied. */
  const fillFrom = (a: Advert) => {
    const found: [string, Partial<Values>][] = [
      ["title", a.title ? { title: a.title } : {}], ["location", a.location ? { location: a.location } : {}],
      ["employment type", a.employment_type ? { employment_type: a.employment_type } : {}],
      ["experience", a.min_years ? { min_years: String(a.min_years), max_years: a.max_years ? String(a.max_years) : "" } : {}],
      ["education", a.education_level !== "none" ? { education_level: a.education_level } : {}],
      ["fields of study", a.education_fields.length ? { education_fields: a.education_fields } : {}],
      [plural(a.required_skills.length, "required skill"), a.required_skills.length ? { required_skills: a.required_skills } : {}],
      [plural(a.preferred_skills.length, "preferred skill"), a.preferred_skills.length ? { preferred_skills: a.preferred_skills } : {}],
      ["description", a.description ? { description: a.description } : {}],
      ["responsibilities", a.responsibilities.length ? { responsibilities: a.responsibilities.join("\n") } : {}],
      ["qualifications", a.qualifications.length ? { qualifications: a.qualifications.join("\n") } : {}],
    ]
    const names = found.flatMap(([name, values]) => {
      const entries = Object.entries(values) as [keyof Values, string | string[]][]
      entries.forEach(([key, value]) => setValue(key, value, { shouldDirty: true }))
      return entries.length ? [name] : []
    })
    form.clearErrors()
    setAdvert(names.length ? `Filled in from the advert: ${names.join(", ")}. Check each field before you save.` : "Nothing could be read from this text. Fill in the fields yourself.")
  }
  const write = () => {
    if (!getValues("title").trim()) return setError("title", { message: "Give the job a title first." }, { shouldFocus: true })
    generate.mutate()
  }
  return (
    <>
      <PageHeader title={job ? "Edit job" : "New job"} back={job ? { to: `/jobs/${job.id}`, label: job.title } : { to: "/jobs", label: "Jobs" }}
        description={job ? "Changes to the requirements mark existing scores as out of date until you run the screening again." : "Fill in what you know, or paste an advert you already have. The description can be drafted for you."}
        actions={!job && <AdvertDialog onRead={fillFrom} />} />
      {advert && <Notice className="mb-6"><span role="status">{advert}</span></Notice>}
      <form onSubmit={submit} noValidate className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="min-w-0 space-y-6">
          <Panel title="Role">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Title" error={errors.title?.message} className="sm:col-span-2">{(p) => <Input autoFocus={!job} {...p} {...register("title")} />}</Field>
              <Field label="Department" optional>{(p) => <Input {...p} {...register("department")} />}</Field>
              <Field label="Location" optional>{(p) => <Input {...p} {...register("location")} />}</Field>
              <Controller control={control} name="employment_type" render={({ field }) => <Field label="Employment type">{(p) => <Choice options={EMPLOYMENT_TYPES} allLabel="Not specified" value={field.value} onChange={field.onChange} {...p} />}</Field>} />
              <Controller control={control} name="experience_level" render={({ field }) => <Field label="Level">{(p) => <Choice options={LEVELS} allLabel="Not specified" value={field.value} onChange={field.onChange} {...p} />}</Field>} />
            </div>
          </Panel>
          <Panel title="Requirements" description="These drive the skills, experience and education parts of the match.">
            <div className="grid gap-4 sm:grid-cols-2">
              <Controller control={control} name="required_skills" render={({ field }) => <Field label="Required skills" className="sm:col-span-2">{(p) => <SkillInput value={field.value} onChange={field.onChange} {...p} />}</Field>} />
              <Controller control={control} name="preferred_skills" render={({ field }) => <Field label="Preferred skills" optional className="sm:col-span-2">{(p) => <SkillInput value={field.value} onChange={field.onChange} {...p} />}</Field>} />
              <Field label="Minimum years" error={errors.min_years?.message}>{(p) => <Input inputMode="decimal" placeholder="0" {...p} {...register("min_years")} />}</Field>
              <Field label="Maximum years" optional error={errors.max_years?.message} hint="More experience never lowers a score.">{(p) => <Input inputMode="decimal" {...p} {...register("max_years")} />}</Field>
              <Controller control={control} name="education_level" render={({ field }) => <Field label="Education">{(p) => <Choice options={EDUCATION} value={field.value} onChange={field.onChange} {...p} />}</Field>} />
              <Controller control={control} name="education_fields" render={({ field }) => <Field label="Fields of study" optional error={errors.education_fields?.message}>{(p) => <SkillInput suggest={false} placeholder="Such as Computer Science" value={field.value} onChange={field.onChange} {...p} />}</Field>} />
            </div>
          </Panel>
          <Panel title="Description" actions={<Button type="button" variant="outline" size="sm" onClick={write} disabled={generate.isPending}>{generate.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />} {getValues("description") ? "Write again" : "Write a draft"}</Button>}>
            <div className="space-y-4">
              {draft && <Notice><span className="flex flex-wrap items-center gap-2"><Generated engine={draft.engine} /> {draft.notice ?? "Based on the title, level and skills above. Check it before you save."}</span></Notice>}
              <Field label="About the role" error={errors.description?.message}>{(p) => <Textarea rows={8} {...p} {...register("description")} />}</Field>
              <Field label="Responsibilities" hint="One per line">{(p) => <Textarea rows={6} {...p} {...register("responsibilities")} />}</Field>
              <Field label="Qualifications" hint="One per line">{(p) => <Textarea rows={5} {...p} {...register("qualifications")} />}</Field>
            </div>
          </Panel>
        </div>
        <aside className="space-y-6 lg:sticky lg:top-6">
          <Panel title="Publish">
            <Controller control={control} name="status" render={({ field }) => <Field label="Status">{(p) => <Choice options={JOB_STATUSES} value={field.value} onChange={field.onChange} {...p} />}</Field>} />
            <SubmitButton pending={save.isPending} className="mt-4 w-full">{job ? "Save changes" : "Create job"}</SubmitButton>
          </Panel>
          <LanguageCheck text={[form.watch("title"), form.watch("description"), form.watch("responsibilities"), form.watch("qualifications")].join("\n")} />
        </aside>
      </form>
    </>
  )
}

/** Points out wording that may put people off. It only suggests; it never blocks saving. */
function LanguageCheck({ text }: { text: string }) {
  const settled = useDebounced(text.trim(), 700).slice(0, 30000)
  const { data } = useQuery({
    queryKey: ["language-check", settled],
    queryFn: () => api.post<{ notes: { term: string; suggestion: string }[] }>("/jobs/language-check", { text: settled }),
    enabled: !!settled,
    placeholderData: keepPreviousData,
    gcTime: 0,
  })
  const notes = settled ? (data?.notes ?? []) : []
  return (
    <Panel title="Inclusive wording">
      {notes.length ? (
        <ul className="space-y-2 text-sm">{notes.map((n) => <li key={n.term}><span className="font-medium">“{n.term}”</span><span className="block text-muted-foreground">{n.suggestion}</span></li>)}</ul>
      ) : <p className="text-sm text-muted-foreground">No wording found that is likely to put people off.</p>}
    </Panel>
  )
}
