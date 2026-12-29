import { QueryClientProvider } from "@tanstack/react-query"
import { MotionConfig } from "framer-motion"
import { type ComponentType, lazy, type ReactNode, Suspense, useState } from "react"
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router"
import { Toaster } from "sonner"
import { useTitle } from "@/components/common"
import { Button } from "@/components/ui/button"
import { TooltipProvider } from "@/components/ui/tooltip"
import AppShell from "@/layout/app-shell"
import type { SessionUser } from "@/lib/api"
import { AuthProvider, homeFor, useAuth } from "@/lib/auth"
import { createQueryClient } from "@/lib/queries"
import { useTheme } from "@/lib/theme"
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage, VerifyEmailPage } from "@/pages/auth/auth-pages"

const page = (load: () => Promise<{ default: ComponentType }>) => lazy(load)
const Landing = page(() => import("@/pages/landing"))
const Settings = page(() => import("@/pages/settings"))
const Dashboard = page(() => import("@/pages/recruiter/dashboard"))
const Jobs = page(() => import("@/pages/recruiter/jobs"))
const JobForm = page(() => import("@/pages/recruiter/job-form"))
const JobDetail = page(() => import("@/pages/recruiter/job-detail"))
const Ranking = page(() => import("@/pages/recruiter/ranking"))
const RankingHome = page(() => import("@/pages/recruiter/ranking-home"))
const Screenings = page(() => import("@/pages/recruiter/screenings"))
const Candidates = page(() => import("@/pages/recruiter/candidates"))
const CandidateProfile = page(() => import("@/pages/recruiter/candidate-profile"))
const Resumes = page(() => import("@/pages/recruiter/resumes"))
const ResumeReview = page(() => import("@/pages/recruiter/resume-review"))
const Compare = page(() => import("@/pages/recruiter/compare"))
const SkillGap = page(() => import("@/pages/recruiter/skill-gap"))
const Matching = page(() => import("@/pages/recruiter/matching"))
const Analysis = page(() => import("@/pages/recruiter/analysis"))
const Interview = page(() => import("@/pages/recruiter/interview"))
const Improve = page(() => import("@/pages/recruiter/improve"))
const Assistant = page(() => import("@/pages/recruiter/assistant"))
const Analytics = page(() => import("@/pages/recruiter/analytics"))
const Reports = page(() => import("@/pages/recruiter/reports"))
const MyOverview = page(() => import("@/pages/candidate/overview"))
const MyResumes = page(() => import("@/pages/candidate/resumes"))
const MyAnalysis = page(() => import("@/pages/candidate/analysis"))
const MyImprove = page(() => import("@/pages/candidate/improve"))
const AdminOverview = page(() => import("@/pages/admin/overview"))
const AdminUsers = page(() => import("@/pages/admin/users"))
const AdminActivity = page(() => import("@/pages/admin/activity"))
const AdminSettings = page(() => import("@/pages/admin/settings"))

function Splash() {
  return (
    <div className="grid min-h-dvh place-items-center" role="status" aria-label="Loading">
      <span className="size-6 animate-spin rounded-full border-2 border-primary/20 border-t-primary" />
    </div>
  )
}

function Offline() {
  const { retry, status } = useAuth()
  return (
    <div role="alert" className="grid min-h-dvh place-items-center px-6 text-center">
      <div>
        <h1 className="text-xl">{status === "busy" ? "Too many requests" : "The server is not responding"}</h1>
        <p className="mt-1 text-sm text-muted-foreground">It may still be starting. Please try again in a moment.</p>
        <Button className="mt-4" onClick={retry}>
          Try again
        </Button>
      </div>
    </div>
  )
}

/** Only for signed-in users with one of these roles. The API checks the same rules itself. */
export function Protected({ roles, children }: { roles?: SessionUser["role"][]; children: ReactNode }) {
  const { user, status } = useAuth()
  const location = useLocation()
  if (status === "loading") return <Splash />
  if (status === "offline" || status === "busy") return <Offline />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (roles && !roles.includes(user.role)) return <Navigate to={homeFor(user.role)} replace />
  return children
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, status } = useAuth()
  const from = (useLocation().state as { from?: string } | null)?.from
  if (status === "loading") return <Splash />
  if (user) return <Navigate to={from ?? homeFor(user.role)} replace />
  return children
}

function NotFound() {
  useTitle("Page not found")
  return (
    <div className="grid min-h-[60dvh] place-items-center px-6 text-center">
      <div>
        <h1 className="text-xl">This page does not exist</h1>
        <p className="mt-1 text-sm text-muted-foreground">The link may be old, or the address may have a typo.</p>
        <Button asChild className="mt-4">
          <Link to="/">Go to the start page</Link>
        </Button>
      </div>
    </div>
  )
}

export function AppRoutes() {
  return (
    <Suspense fallback={<Splash />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
        <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route element={<Protected roles={["recruiter"]}><AppShell /></Protected>}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/jobs" element={<Jobs />} />
          <Route path="/jobs/new" element={<JobForm />} />
          <Route path="/jobs/:jobId" element={<JobDetail />} />
          <Route path="/jobs/:jobId/edit" element={<JobForm />} />
          <Route path="/jobs/:jobId/ranking" element={<Ranking />} />
          <Route path="/ranking" element={<RankingHome />} />
          <Route path="/screenings" element={<Screenings />} />
          <Route path="/candidates" element={<Candidates />} />
          <Route path="/candidates/:candidateId" element={<CandidateProfile />} />
          <Route path="/resumes" element={<Resumes />} />
          <Route path="/resumes/:resumeId" element={<ResumeReview />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/skill-gap" element={<SkillGap />} />
          <Route path="/matching" element={<Matching />} />
          <Route path="/analysis" element={<Analysis />} />
          <Route path="/interview" element={<Interview />} />
          <Route path="/improve" element={<Improve />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/reports" element={<Reports />} />
        </Route>
        <Route element={<Protected roles={["candidate"]}><AppShell /></Protected>}>
          <Route path="/my" element={<MyOverview />} />
          <Route path="/my/resumes" element={<MyResumes />} />
          <Route path="/my/resumes/:resumeId" element={<ResumeReview />} />
          <Route path="/my/analysis" element={<MyAnalysis />} />
          <Route path="/my/improve" element={<MyImprove />} />
        </Route>
        <Route element={<Protected roles={["admin"]}><AppShell /></Protected>}>
          <Route path="/admin" element={<AdminOverview />} />
          <Route path="/admin/users" element={<AdminUsers />} />
          <Route path="/admin/activity" element={<AdminActivity />} />
          <Route path="/admin/settings" element={<AdminSettings />} />
        </Route>
        <Route element={<Protected><AppShell /></Protected>}>
          <Route path="/settings" element={<Settings />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}

export function App() {
  const [client] = useState(createQueryClient)
  const { dark } = useTheme()
  return (
    <QueryClientProvider client={client}>
      <MotionConfig reducedMotion="user">
        <TooltipProvider delayDuration={200}>
          <BrowserRouter>
            <AuthProvider>
              <AppRoutes />
            </AuthProvider>
          </BrowserRouter>
          <Toaster theme={dark ? "dark" : "light"} position="bottom-right" toastOptions={{ classNames: { toast: "font-sans!" } }} />
        </TooltipProvider>
      </MotionConfig>
    </QueryClientProvider>
  )
}
