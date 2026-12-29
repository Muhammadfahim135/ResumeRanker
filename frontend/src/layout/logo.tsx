import { cn } from "@/lib/utils"

export const Logo = ({ className }: { className?: string }) => (
  <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", className)}>
    <svg viewBox="0 0 32 32" className="size-6" aria-hidden>
      <rect width="32" height="32" rx="8" className="fill-primary" />
      <path d="M9 10h14M9 16h10M9 22h6" className="stroke-primary-foreground" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
    ResumeRanker
  </span>
)
