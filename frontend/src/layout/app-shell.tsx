import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Activity, BarChart3, Bell, Briefcase, ChevronsUpDown, ClipboardCheck, FileSearch, FileText, FileUp, GitCompareArrows, LayoutDashboard,
  ListOrdered, LogOut, type LucideIcon, Menu, MessageSquareText, MessagesSquare, PenLine, Settings, SlidersHorizontal, Sparkles, Target, Users,
} from "lucide-react"
import { Suspense, useEffect, useState } from "react"
import { Link, Outlet, useLocation, useNavigate } from "react-router"
import { ErrorBoundary } from "@/components/error-boundary"
import { LoadingRows } from "@/components/common"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuRadioGroup, DropdownMenuRadioItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { api, type SessionUser } from "@/lib/api"
import { homeFor, useAuth, useUser } from "@/lib/auth"
import { initials, timeAgo } from "@/lib/format"
import { type Theme, useTheme } from "@/lib/theme"
import { cn } from "@/lib/utils"
import { Logo } from "./logo"

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}
const NAV: Record<SessionUser["role"], { label?: string; items: NavItem[] }[]> = {
  recruiter: [
    {
      items: [
        { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
        { to: "/jobs", label: "Jobs", icon: Briefcase },
        { to: "/candidates", label: "Candidates", icon: Users },
        { to: "/resumes", label: "Resumes", icon: FileUp },
        { to: "/assistant", label: "Assistant", icon: MessageSquareText },
      ],
    },
    {
      label: "Evaluate",
      items: [
        { to: "/ranking", label: "Ranking", icon: ListOrdered },
        { to: "/screenings", label: "Screening results", icon: ClipboardCheck },
        { to: "/compare", label: "Compare", icon: GitCompareArrows },
        { to: "/skill-gap", label: "Skill gap", icon: Target },
        { to: "/matching", label: "Job matching", icon: Sparkles },
        { to: "/analysis", label: "Resume analysis", icon: FileSearch },
        { to: "/interview", label: "Interview questions", icon: MessagesSquare },
        { to: "/improve", label: "Resume improvement", icon: PenLine },
      ],
    },
    {
      label: "Insights",
      items: [
        { to: "/analytics", label: "Analytics", icon: BarChart3 },
        { to: "/reports", label: "Reports", icon: FileText },
      ],
    },
  ],
  candidate: [
    {
      items: [
        { to: "/my", label: "Overview", icon: LayoutDashboard, end: true },
        { to: "/my/resumes", label: "My resumes", icon: FileUp },
        { to: "/my/analysis", label: "Resume analysis", icon: FileSearch },
        { to: "/my/improve", label: "Resume improvement", icon: PenLine },
      ],
    },
  ],
  admin: [
    {
      items: [
        { to: "/admin", label: "Overview", icon: LayoutDashboard, end: true },
        { to: "/admin/users", label: "Users", icon: Users },
        { to: "/admin/activity", label: "Activity log", icon: Activity },
        { to: "/admin/settings", label: "Platform settings", icon: SlidersHorizontal },
      ],
    },
  ],
}

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const user = useUser()
  const { pathname } = useLocation()
  const here = /^\/jobs\/[^/]+\/ranking/.test(pathname) ? "/ranking" : pathname // lives under a job, listed on its own
  return (
    <nav aria-label="Main" className="flex-1 space-y-5 overflow-y-auto px-3 py-2">
      {NAV[user.role].map((group, i) => (
        <div key={group.label ?? i}>
          {group.label && <p className="mb-1 px-2.5 text-xs text-muted-foreground">{group.label}</p>}
          <ul className="space-y-0.5">
            {group.items.map(({ to, label, icon: Icon, end }) => {
              const active = here === to || (!end && here.startsWith(`${to}/`))
              return (
                <li key={to}>
                  <Link
                    to={to}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
                      active ? "bg-accent font-medium text-accent-foreground" : "text-foreground/75 hover:bg-secondary hover:text-foreground",
                    )}
                  >
                    <Icon className="size-4 shrink-0" strokeWidth={1.75} aria-hidden />
                    {label}
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </nav>
  )
}

function UserMenu() {
  const user = useUser()
  const { signOut } = useAuth()
  const { theme, setTheme } = useTheme()
  const navigate = useNavigate()
  return (
    <div className="border-t p-3">
      <DropdownMenu>
        <DropdownMenuTrigger className="flex w-full items-center gap-2.5 rounded-md p-1.5 text-left outline-none hover:bg-secondary focus-visible:ring-[3px] focus-visible:ring-ring/50">
          <Avatar className="size-8">
            <AvatarFallback className="bg-accent text-xs font-medium text-accent-foreground">{initials(user.full_name)}</AvatarFallback>
          </Avatar>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium">{user.full_name}</span>
            <span className="block truncate text-xs text-muted-foreground">{user.recruiter?.company ?? user.role[0].toUpperCase() + user.role.slice(1)}</span>
          </span>
          <ChevronsUpDown className="size-3.5 text-muted-foreground" aria-hidden />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" side="top" className="w-56">
          <DropdownMenuLabel className="truncate font-normal text-muted-foreground">{user.email}</DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">Theme</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
            <DropdownMenuRadioItem value="system">Same as system</DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="light">Light</DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="dark">Dark</DropdownMenuRadioItem>
          </DropdownMenuRadioGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => navigate("/settings")}>
            <Settings /> Settings
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => void signOut().then(() => navigate("/login"))}>
            <LogOut /> Sign out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}

interface Notifications {
  unread: number
  items: { id: string; title: string; body: string | null; link: string | null; read: boolean; created_at: string }[]
}

function NotificationBell() {
  const client = useQueryClient()
  const [open, setOpen] = useState(false)
  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: ({ signal }) => api.get<Notifications>("/notifications", undefined, signal),
    refetchInterval: 60_000,
  })
  const read = async (id?: string) => {
    await api.post(`/notifications/read${id ? `?notification_id=${id}` : ""}`).catch(() => {})
    void client.invalidateQueries({ queryKey: ["notifications"] })
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" aria-label={data?.unread ? `Notifications, ${data.unread} unread` : "Notifications"}>
          <Bell />
          {!!data?.unread && <span className="absolute top-2 right-2 size-2 rounded-full bg-primary ring-2 ring-background" />}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0">
        <div className="flex items-center justify-between border-b px-4 py-2.5">
          <p className="text-sm font-medium">Notifications</p>
          {!!data?.unread && (
            <Button variant="link" size="xs" className="px-0" onClick={() => read()}>
              Mark all as read
            </Button>
          )}
        </div>
        <ul className="max-h-96 overflow-y-auto">
          {!data?.items.length && <li className="px-4 py-8 text-center text-sm text-muted-foreground">Nothing new.</li>}
          {data?.items.map((n) => (
            <li key={n.id} className="border-b last:border-0">
              <Link
                to={n.link ?? "#"}
                onClick={() => {
                  setOpen(false)
                  if (!n.read) void read(n.id)
                }}
                className="block px-4 py-3 text-sm hover:bg-surface"
              >
                <span className="flex items-start gap-2">
                  <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-primary")} aria-label={n.read ? undefined : "Unread"} />
                  <span className="min-w-0">
                    <span className="block font-medium">{n.title}</span>
                    {n.body && <span className="block text-muted-foreground">{n.body}</span>}
                    <span className="text-xs text-muted-foreground">{timeAgo(n.created_at)}</span>
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  )
}

export default function AppShell() {
  const user = useUser()
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0) // returns a promise in recent browsers, so it must not be the effect's result
  }, [pathname])
  return (
    <div className="min-h-dvh lg:pl-60">
      <a href="#content" className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-3 focus:left-3">
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col border-r bg-surface lg:flex">
        <div className="flex h-14 items-center px-5">
          <Link to={homeFor(user.role)} aria-label="ResumeRanker home">
            <Logo />
          </Link>
        </div>
        <Navigation />
        <UserMenu />
      </aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="flex w-72 flex-col gap-0 bg-surface p-0">
          <SheetHeader className="h-14 justify-center px-5 py-0">
            <SheetTitle>
              <Logo />
            </SheetTitle>
            <SheetDescription className="sr-only">Main menu</SheetDescription>
          </SheetHeader>
          <Navigation onNavigate={() => setOpen(false)} />
          <UserMenu />
        </SheetContent>
      </Sheet>
      <div className="sticky top-0 z-20 flex h-14 items-center justify-between border-b bg-background/90 px-4 backdrop-blur lg:hidden">
        <Button variant="ghost" size="icon" aria-label="Open menu" onClick={() => setOpen(true)}>
          <Menu />
        </Button>
        <Logo />
        {user.role === "admin" ? <span className="size-9" /> : <NotificationBell />}
      </div>
      {!user.email_verified && <VerifyBanner />}
      {user.role !== "admin" && (
        <div className="relative z-20 hidden lg:block">
          <div className="absolute top-3 right-4">
            <NotificationBell />
          </div>
        </div>
      )}
      <main id="content" tabIndex={-1} className="mx-auto w-full max-w-7xl px-4 py-6 outline-none sm:px-6 lg:px-8 lg:pt-14">
        <ErrorBoundary key={pathname}>
          <Suspense fallback={<LoadingRows rows={6} className="px-0" />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  )
}

function VerifyBanner() {
  const [state, setState] = useState<"idle" | "sent" | "failed">("idle")
  return (
    <div className="flex flex-wrap items-center gap-x-3 bg-warning-surface px-4 py-2 text-sm text-warning sm:px-6 lg:px-8">
      Please confirm your email address with the link we sent you.
      {state === "sent" ? (
        <span>A new link is on its way.</span>
      ) : (
        <button
          type="button"
          className="font-medium underline underline-offset-2"
          onClick={() => api.post("/auth/resend-verification").then(() => setState("sent"), () => setState("failed"))}
        >
          {state === "failed" ? "That did not work. Try again" : "Send a new link"}
        </button>
      )}
    </div>
  )
}
