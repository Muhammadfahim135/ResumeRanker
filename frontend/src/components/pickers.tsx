import { Check, ChevronsUpDown } from "lucide-react"
import { type ComponentProps, type ReactNode, useState } from "react"
import { Link } from "react-router"
import { Button } from "@/components/ui/button"
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { STAGES } from "@/lib/format"
import { useCandidateOptions, useJobOptions, useStageChange } from "@/lib/queries"
import type { Stage } from "@/lib/types"
import { cn } from "@/lib/utils"
import { Choice } from "./fields"

export function StageSelect({ candidateId, jobId, stage, size = "sm", className }: {
  candidateId: string
  jobId: string
  stage: Stage
  size?: ComponentProps<typeof Choice>["size"]
  className?: string
}) {
  const change = useStageChange()
  return (
    <Choice
      aria-label="Pipeline stage"
      size={size}
      className={cn("w-48", className)}
      value={change.isPending ? change.variables.status : stage}
      disabled={change.isPending}
      options={STAGES}
      onChange={(status) => status !== stage && change.mutate({ candidateId, jobId, status: status as Stage })}
    />
  )
}

export function JobPicker({ value, onChange, allLabel, className, ...props }: { value: string; onChange: (id: string) => void; allLabel?: string; className?: string; id?: string }) {
  const { options, isPending } = useJobOptions()
  return (
    <Choice aria-label="Job" value={value} onChange={onChange} options={options} allLabel={allLabel} disabled={isPending || !options.length}
      placeholder={isPending ? "Loading jobs" : options.length ? "Choose a job" : "No jobs yet"} className={cn("sm:w-64", className)} {...props} />
  )
}

/** Searchable, for one candidate or several. */
export function CandidatePicker({ value, onChange, multiple = false, max = 5, className, placeholder = "Choose a candidate" }: {
  value: string[]
  onChange: (ids: string[]) => void
  multiple?: boolean
  max?: number
  className?: string
  placeholder?: string
}) {
  const [open, setOpen] = useState(false)
  const { options, isPending } = useCandidateOptions()
  const names = value.map((id) => options.find((o) => o.value === id)?.label).filter(Boolean)
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" role="combobox" aria-expanded={open} aria-label="Candidate" className={cn("w-full justify-between bg-card font-normal sm:w-64", className)}>
          <span className={cn("truncate", !names.length && "text-muted-foreground")}>
            {names.length ? names.join(", ") : isPending ? "Loading candidates" : options.length ? placeholder : "No candidates yet"}
          </span>
          <ChevronsUpDown className="text-muted-foreground" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-72 p-0" align="start">
        <Command>
          <CommandInput placeholder="Search by name" />
          <CommandList>
            <CommandEmpty>No one by that name.</CommandEmpty>
            {options.map((o) => {
              const chosen = value.includes(o.value)
              return (
                <CommandItem
                  key={o.value}
                  value={`${o.label} ${o.value}`}
                  disabled={multiple && !chosen && value.length >= max}
                  onSelect={() => {
                    if (multiple) onChange(chosen ? value.filter((v) => v !== o.value) : [...value, o.value])
                    else {
                      onChange([o.value])
                      setOpen(false)
                    }
                  }}
                >
                  <Check className={chosen ? "opacity-100" : "opacity-0"} />
                  {o.label}
                </CommandItem>
              )
            })}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  )
}

/** Candidate and job, the pair most evaluation tools start from. */
export function PairPicker({ candidate, job, onChange, children }: {
  candidate: string
  job: string
  onChange: (value: { candidate?: string; job?: string }) => void
  children?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-center gap-2">
      <CandidatePicker value={candidate ? [candidate] : []} onChange={([id]) => onChange({ candidate: id })} />
      <JobPicker value={job} onChange={(id) => onChange({ job: id })} />
      {children}
    </div>
  )
}

export const CandidateLink = ({ id, job, children, className }: { id: string; job?: string; children: ReactNode; className?: string }) => (
  <Link to={`/candidates/${id}${job ? `?job=${job}` : ""}`} className={cn("font-medium underline-offset-4 hover:text-primary hover:underline", className)}>
    {children}
  </Link>
)
