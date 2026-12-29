import { zodResolver } from "@hookform/resolvers/zod"
import { Plus, Trash2 } from "lucide-react"
import { type ReactNode } from "react"
import { Controller, useFieldArray, useForm } from "react-hook-form"
import { z } from "zod"
import { SubmitButton } from "@/components/common"
import { Choice, Field, SkillInput } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { EDUCATION } from "@/lib/format"
import type { ResumeData } from "@/lib/types"

const month = z.string().trim().regex(/^$|^\d{4}(-(0[1-9]|1[0-2]))?$/, "Use a year or year-month, such as 2021-03.")
const schema = z.object({
  full_name: z.string().trim(),
  email: z.union([z.literal(""), z.email("Enter a valid email address.")]),
  phone: z.string().trim(),
  location: z.string().trim(),
  headline: z.string().trim(),
  summary: z.string().trim(),
  skills: z.array(z.string()),
  experience: z.array(z.object({ title: z.string().trim(), company: z.string().trim(), start: month, end: month, is_current: z.boolean(), highlights: z.string() })),
  education: z.array(z.object({ degree: z.string().trim(), level: z.string(), field: z.string().trim(), institution: z.string().trim(), year: z.string().trim() })),
  projects: z.array(z.object({ name: z.string().trim().min(1, "Give the project a name."), description: z.string().trim(), highlights: z.string(), technologies: z.array(z.string()) })),
  certifications: z.array(z.object({ name: z.string().trim().min(1, "Enter the certificate's name."), issuer: z.string().trim(), year: z.string().trim() })),
})
type Values = z.infer<typeof schema>
const lines = (text: string) => text.split("\n").map((l) => l.replace(/^[•\-*]\s*/, "").trim()).filter(Boolean)
const s = (value: string | null) => value ?? ""

export const toForm = (d: ResumeData): Values => ({
  full_name: s(d.full_name), email: s(d.email), phone: s(d.phone), location: s(d.location), headline: s(d.headline), summary: s(d.summary),
  skills: d.skills.map((x) => x.name),
  experience: d.experience.map((e) => ({ title: s(e.title), company: s(e.company), start: s(e.start), end: s(e.end), is_current: e.is_current, highlights: e.highlights.join("\n") })),
  education: d.education.map((e) => ({ degree: s(e.degree), level: e.level, field: s(e.field), institution: s(e.institution), year: s(e.year) })),
  projects: d.projects.map((p) => ({ name: p.name, description: p.description ?? "", highlights: p.highlights.join("\n"), technologies: p.technologies })),
  certifications: d.certifications.map((c) => ({ name: c.name, issuer: s(c.issuer), year: s(c.year) })),
})
/** Keeps what the form does not show (evidence, languages, links) from the current version. */
export const fromForm = (v: Values, original: ResumeData) => ({
  ...original,
  full_name: v.full_name || null, email: v.email || null, phone: v.phone || null, location: v.location || null, headline: v.headline || null, summary: v.summary || null,
  skills: v.skills.map((name) => original.skills.find((x) => x.name === name) ?? { name }),
  experience: v.experience.map((e) => ({ title: e.title || null, company: e.company || null, start: e.start || null, end: e.is_current ? null : e.end || null, is_current: e.is_current, highlights: lines(e.highlights) })),
  education: v.education.map((e) => ({ degree: e.degree || null, level: e.level, field: e.field || null, institution: e.institution || null, year: e.year || null })),
  projects: v.projects.map((p) => ({ ...p, highlights: lines(p.highlights) })),
  certifications: v.certifications.map((c) => ({ name: c.name, issuer: c.issuer || null, year: c.year || null })),
})

function Group({ title, onAdd, addLabel, children }: { title: string; onAdd?: () => void; addLabel?: string; children: ReactNode }) {
  return (
    <fieldset className="border-t py-5 first:border-0 first:pt-0">
      <legend className="float-left mb-3 text-sm font-semibold">{title}</legend>
      {onAdd && <Button type="button" variant="ghost" size="sm" className="float-right -mt-1.5" onClick={onAdd}><Plus /> {addLabel}</Button>}
      <div className="clear-both space-y-3">{children}</div>
    </fieldset>
  )
}
const Item = ({ onRemove, label, children }: { onRemove: () => void; label: string; children: ReactNode }) => (
  <div className="relative rounded-lg border p-4 pr-12">
    <Button type="button" variant="ghost" size="icon-sm" className="absolute top-2 right-2 text-muted-foreground" aria-label={`Remove ${label}`} onClick={onRemove}><Trash2 /></Button>
    <div className="grid gap-3 sm:grid-cols-2">{children}</div>
  </div>
)

export function ResumeDataForm({ data, onSave, onCancel, saving, focus }: { data: ResumeData; onSave: (data: unknown) => void; onCancel: () => void; saving: boolean; focus?: string }) {
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toForm(data) })
  const { register, control, formState: { errors } } = form
  const experience = useFieldArray({ control, name: "experience" })
  const education = useFieldArray({ control, name: "education" })
  const projects = useFieldArray({ control, name: "projects" })
  const certifications = useFieldArray({ control, name: "certifications" })
  return (
    <form onSubmit={form.handleSubmit((v) => onSave(fromForm(v, data)))} noValidate>
      <Group title="Contact">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Full name">{(p) => <Input autoFocus={focus === "full_name"} {...p} {...register("full_name")} />}</Field>
          <Field label="Current title">{(p) => <Input {...p} {...register("headline")} />}</Field>
          <Field label="Email" error={errors.email?.message}>{(p) => <Input type="email" {...p} {...register("email")} />}</Field>
          <Field label="Phone">{(p) => <Input {...p} {...register("phone")} />}</Field>
          <Field label="Location">{(p) => <Input {...p} {...register("location")} />}</Field>
        </div>
        <Field label="Summary">{(p) => <Textarea rows={3} {...p} {...register("summary")} />}</Field>
      </Group>
      <Group title="Skills">
        <Controller control={control} name="skills" render={({ field }) => <Field label="Skills in this resume">{(p) => <SkillInput value={field.value} onChange={field.onChange} {...p} />}</Field>} />
      </Group>
      <Group title="Experience" addLabel="Add role" onAdd={() => experience.append({ title: "", company: "", start: "", end: "", is_current: false, highlights: "" })}>
        {experience.fields.map((row, i) => {
          const e = errors.experience?.[i]
          return (
            <Item key={row.id} label="role" onRemove={() => experience.remove(i)}>
              <Field label="Job title">{(p) => <Input {...p} {...register(`experience.${i}.title`)} />}</Field>
              <Field label="Company">{(p) => <Input {...p} {...register(`experience.${i}.company`)} />}</Field>
              <Field label="Start" error={e?.start?.message}>{(p) => <Input placeholder="2021-03" {...p} {...register(`experience.${i}.start`)} />}</Field>
              <Field label="End" error={e?.end?.message}>{(p) => <Input placeholder="2023-08" disabled={form.watch(`experience.${i}.is_current`)} {...p} {...register(`experience.${i}.end`)} />}</Field>
              <label className="flex items-center gap-2 text-sm sm:col-span-2">
                <Controller control={control} name={`experience.${i}.is_current`} render={({ field }) => <Checkbox checked={field.value} onCheckedChange={(v) => field.onChange(v === true)} />} />
                Current role
              </label>
              <Field label="What they did" hint="One point per line" className="sm:col-span-2">{(p) => <Textarea rows={4} {...p} {...register(`experience.${i}.highlights`)} />}</Field>
            </Item>
          )
        })}
      </Group>
      <Group title="Education" addLabel="Add education" onAdd={() => education.append({ degree: "", level: "bachelor", field: "", institution: "", year: "" })}>
        {education.fields.map((row, i) => (
          <Item key={row.id} label="education" onRemove={() => education.remove(i)}>
            <Field label="Degree">{(p) => <Input {...p} {...register(`education.${i}.degree`)} />}</Field>
            <Controller control={control} name={`education.${i}.level`} render={({ field }) => <Field label="Level">{(p) => <Choice options={EDUCATION} value={field.value} onChange={field.onChange} {...p} />}</Field>} />
            <Field label="Field of study">{(p) => <Input {...p} {...register(`education.${i}.field`)} />}</Field>
            <Field label="Institution">{(p) => <Input {...p} {...register(`education.${i}.institution`)} />}</Field>
            <Field label="Year">{(p) => <Input {...p} {...register(`education.${i}.year`)} />}</Field>
          </Item>
        ))}
      </Group>
      <Group title="Projects" addLabel="Add project" onAdd={() => projects.append({ name: "", description: "", highlights: "", technologies: [] })}>
        {projects.fields.map((row, i) => (
          <Item key={row.id} label="project" onRemove={() => projects.remove(i)}>
            <Field label="Name" error={errors.projects?.[i]?.name?.message}>{(p) => <Input {...p} {...register(`projects.${i}.name`)} />}</Field>
            <Field label="Description">{(p) => <Input {...p} {...register(`projects.${i}.description`)} />}</Field>
            <Controller control={control} name={`projects.${i}.technologies`} render={({ field }) => <Field label="Technologies" className="sm:col-span-2">{(p) => <SkillInput value={field.value} onChange={field.onChange} {...p} />}</Field>} />
            <Field label="Details" hint="One point per line" className="sm:col-span-2">{(p) => <Textarea rows={2} {...p} {...register(`projects.${i}.highlights`)} />}</Field>
          </Item>
        ))}
      </Group>
      <Group title="Certifications" addLabel="Add certification" onAdd={() => certifications.append({ name: "", issuer: "", year: "" })}>
        {certifications.fields.map((row, i) => (
          <Item key={row.id} label="certification" onRemove={() => certifications.remove(i)}>
            <Field label="Name" error={errors.certifications?.[i]?.name?.message}>{(p) => <Input {...p} {...register(`certifications.${i}.name`)} />}</Field>
            <Field label="Issuer">{(p) => <Input {...p} {...register(`certifications.${i}.issuer`)} />}</Field>
            <Field label="Year">{(p) => <Input {...p} {...register(`certifications.${i}.year`)} />}</Field>
          </Item>
        ))}
      </Group>
      <div className="sticky bottom-0 -mx-5 flex justify-end gap-2 border-t bg-card px-5 py-3">
        <Button type="button" variant="outline" onClick={onCancel}>Cancel</Button>
        <SubmitButton pending={saving}>Save corrections</SubmitButton>
      </div>
    </form>
  )
}
