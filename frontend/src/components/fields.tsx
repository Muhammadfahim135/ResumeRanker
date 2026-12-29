import { X } from "lucide-react"
import { type ComponentProps, type KeyboardEvent, type ReactNode, useDeferredValue, useId, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

export function Field({ label, hint, error, children, className, optional }: {
  label: string
  hint?: ReactNode
  error?: string
  optional?: boolean
  className?: string
  children: (props: { id: string; "aria-invalid": boolean; "aria-describedby": string | undefined }) => ReactNode
}) {
  const id = useId()
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id} className="gap-1.5">
        {label}
        {optional && <span className="font-normal text-muted-foreground">(optional)</span>}
      </Label>
      {children({ id, "aria-invalid": !!error, "aria-describedby": error || hint ? `${id}-note` : undefined })}
      {(error || hint) && (
        <p id={`${id}-note`} className={cn("text-[13px]", error ? "text-destructive" : "text-muted-foreground")}>
          {error || hint}
        </p>
      )}
    </div>
  )
}

const EMPTY = "__none"

export function Choice({ value, onChange, options, placeholder, allLabel, className, ...props }: {
  value: string | null | undefined
  onChange: (value: string) => void
  options: { value: string; label: string }[]
  placeholder?: string
  /** Adds a first option that clears the choice. */
  allLabel?: string
  className?: string
  id?: string
  disabled?: boolean
  size?: ComponentProps<typeof SelectTrigger>["size"]
  "aria-label"?: string
  "aria-invalid"?: boolean
  "aria-describedby"?: string
}) {
  const { disabled, ...trigger } = props
  return (
    <Select value={value || (allLabel ? EMPTY : "")} onValueChange={(v) => onChange(v === EMPTY ? "" : v)} disabled={disabled}>
      <SelectTrigger className={cn("w-full bg-card", className)} {...trigger}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {allLabel && <SelectItem value={EMPTY}>{allLabel}</SelectItem>}
        {options.map((o) => (
          <SelectItem key={o.value} value={o.value}>
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

/** Tags with suggestions from the skill catalogue. Enter or a comma adds what was typed. */
export function SkillInput({ value, onChange, id, placeholder = "Type a skill and press Enter", suggest = true, ...props }: {
  value: string[]
  onChange: (value: string[]) => void
  id?: string
  placeholder?: string
  suggest?: boolean
  "aria-invalid"?: boolean
  "aria-describedby"?: string
}) {
  const [text, setText] = useState("")
  const [active, setActive] = useState(-1)
  const [open, setOpen] = useState(false)
  const listId = useId()
  const search = useDeferredValue(text.trim())
  const { data: found = [] } = useQuery({
    queryKey: ["skills", search],
    queryFn: ({ signal }) => api.get<{ name: string; category: string }[]>("/nlp/skills", { q: search }, signal),
    enabled: suggest && search.length > 0,
    staleTime: Infinity,
  })
  const has = (name: string) => value.some((v) => v.toLowerCase() === name.toLowerCase())
  const options = search ? found.filter((s) => !has(s.name)).slice(0, 7) : []
  const visible = open && options.length > 0

  const add = (raw: string) => {
    const names = raw.split(",").map((s) => s.trim()).filter((s) => s && !has(s))
    if (names.length) onChange([...value, ...new Set(names)])
    setText("")
    setActive(-1)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" && options.length) {
      event.preventDefault()
      setActive((i) => (i + 1) % options.length)
    } else if (event.key === "ArrowUp" && options.length) {
      event.preventDefault()
      setActive((i) => (i <= 0 ? options.length : i) - 1)
    } else if (event.key === "Enter" || event.key === ",") {
      if (!text.trim() && event.key === "Enter") return
      event.preventDefault()
      add(options[active]?.name ?? text)
    } else if (event.key === "Backspace" && !text && value.length) {
      onChange(value.slice(0, -1))
    } else if (event.key === "Escape") setOpen(false)
  }
  return (
    <div className="relative">
      <div className="flex min-h-9 flex-wrap items-center gap-1.5 rounded-md border border-input bg-card px-2 py-1.5 shadow-xs focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50 has-[input[aria-invalid=true]]:border-destructive">
        {value.map((skill) => (
          <span key={skill} className="inline-flex items-center gap-1 rounded-md bg-accent py-0.5 pr-1 pl-2 text-[13px] text-accent-foreground">
            {skill}
            <button type="button" aria-label={`Remove ${skill}`} onClick={() => onChange(value.filter((v) => v !== skill))} className="rounded p-0.5 hover:bg-primary/15">
              <X className="size-3" />
            </button>
          </span>
        ))}
        <input
          id={id}
          value={text}
          role="combobox"
          aria-expanded={visible}
          aria-controls={listId}
          aria-activedescendant={visible && active >= 0 ? `${listId}-${active}` : undefined}
          autoComplete="off"
          className="min-w-40 flex-1 bg-transparent px-1 text-sm outline-none placeholder:text-muted-foreground"
          placeholder={value.length ? "" : placeholder}
          onChange={(e) => {
            setText(e.target.value)
            setOpen(true)
            setActive(-1)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => {
            setOpen(false)
            if (text.trim()) add(text)
          }}
          onKeyDown={onKeyDown}
          {...props}
        />
      </div>
      {visible && (
        <ul id={listId} role="listbox" className="absolute z-30 mt-1 w-full overflow-hidden rounded-lg border bg-popover p-1 shadow-lg">
          {options.map((s, i) => (
            <li
              key={s.name}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault()
                add(s.name)
              }}
              onMouseEnter={() => setActive(i)}
              className={cn("flex cursor-pointer justify-between rounded-md px-2.5 py-1.5 text-sm", i === active && "bg-accent")}
            >
              {s.name}
              <span className="text-xs text-muted-foreground">{s.category}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function SearchInput({ value, onChange, className, ...props }: { value: string; onChange: (value: string) => void } & Omit<ComponentProps<typeof Input>, "onChange" | "value">) {
  return <Input type="search" value={value} onChange={(e) => onChange(e.target.value)} className={cn("w-full bg-card sm:w-64", className)} {...props} />
}
