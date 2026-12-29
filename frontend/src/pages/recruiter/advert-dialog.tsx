import { ClipboardPaste, Loader2 } from "lucide-react"
import { useState } from "react"
import { Field } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Textarea } from "@/components/ui/textarea"
import { api, errorMessage } from "@/lib/api"
import { useAction } from "@/lib/queries"
import type { EducationLevel } from "@/lib/types"

/** What was found in a pasted advert. Anything it does not mention is empty. */
export interface Advert {
  title: string | null
  location: string | null
  employment_type: string | null
  min_years: number
  max_years: number | null
  education_level: EducationLevel
  education_fields: string[]
  description: string
  responsibilities: string[]
  qualifications: string[]
  required_skills: string[]
  preferred_skills: string[]
}

export function AdvertDialog({ onRead }: { onRead: (advert: Advert) => void }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState("")
  const read = useAction(() => api.post<Advert>("/jobs/read-advert", { text }), {
    quiet: true, // shown at the field
    onDone: (advert) => {
      onRead(advert)
      setOpen(false)
    },
  })
  const short = text.trim().length < 40
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button type="button" variant="outline"><ClipboardPaste /> Paste an advert</Button></DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Paste a job advert</DialogTitle>
          <DialogDescription>The title, skills, experience, education and tasks are read from it and filled in for you to check. Nothing is saved until you create the job.</DialogDescription>
        </DialogHeader>
        <Field label="Advert" error={read.isError ? errorMessage(read.error) : undefined} hint={short ? "Paste at least a few sentences." : undefined}>
          {(p) => <Textarea rows={14} maxLength={20000} className="max-h-[50vh]" placeholder="Paste the full text of the advert here" value={text} onChange={(e) => setText(e.target.value)} {...p} />}
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
          <Button type="button" disabled={short || read.isPending} onClick={() => read.mutate()}>{read.isPending && <Loader2 className="animate-spin" />} Read the advert</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
