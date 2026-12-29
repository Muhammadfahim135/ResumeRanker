import { zodResolver } from "@hookform/resolvers/zod"
import { type ReactNode, useEffect, useRef, useState } from "react"
import { useForm } from "react-hook-form"
import { Link, useLocation, useNavigate, useSearchParams } from "react-router"
import { z } from "zod"
import { SubmitButton, useTitle } from "@/components/common"
import { Field } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Logo } from "@/layout/logo"
import { api, ApiError, errorMessage, type SessionPayload } from "@/lib/api"
import { homeFor, useAuth } from "@/lib/auth"
import { cn } from "@/lib/utils"

export const passwordRule = z
  .string()
  .min(10, "Use at least 10 characters.")
  .max(128, "Use at most 128 characters.")
  .regex(/[A-Za-z]/, "Include at least one letter.")
  .regex(/\d/, "Include at least one number.")
const email = z.email("Enter a valid email address.")

function AuthLayout({ title, description, children, footer }: { title: string; description?: ReactNode; children?: ReactNode; footer?: ReactNode }) {
  useTitle(title)
  return (
    <div className="flex min-h-dvh flex-col bg-surface px-4 py-6">
      <Link to="/" className="self-start" aria-label="ResumeRanker home">
        <Logo />
      </Link>
      <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
        <h1 className="text-2xl">{title}</h1>
        {description && <div className="mt-1.5 text-sm text-muted-foreground">{description}</div>}
        <div className="mt-6">{children}</div>
        {footer && <p className="mt-6 text-sm text-muted-foreground">{footer}</p>}
      </main>
    </div>
  )
}
const FormError = ({ children }: { children: ReactNode }) =>
  children ? (
    <p role="alert" className="rounded-lg bg-destructive/8 px-3 py-2 text-sm text-destructive">
      {children}
    </p>
  ) : null
const TextLink = ({ to, children }: { to: string; children: ReactNode }) => (
  <Link to={to} className="font-medium text-primary underline-offset-4 hover:underline">
    {children}
  </Link>
)

export function LoginPage() {
  const { start } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const form = useForm({
    resolver: zodResolver(z.object({ email, password: z.string().min(1, "Enter your password.") })),
    defaultValues: { email: "", password: "" },
  })
  const { errors, isSubmitting } = form.formState
  const submit = form.handleSubmit(async (values) => {
    try {
      const session = await api.post<SessionPayload>("/auth/login", values)
      start(session)
      navigate(from ?? homeFor(session.user.role), { replace: true })
    } catch (error) {
      form.setError("root", { message: errorMessage(error) })
    }
  })
  return (
    <AuthLayout title="Sign in" footer={<>New here? <TextLink to="/register">Create an account</TextLink></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <FormError>{errors.root?.message}</FormError>
        <Field label="Email" error={errors.email?.message}>
          {(p) => <Input type="email" autoComplete="email" autoFocus className="bg-card" {...p} {...form.register("email")} />}
        </Field>
        <Field label="Password" error={errors.password?.message}>
          {(p) => <Input type="password" autoComplete="current-password" className="bg-card" {...p} {...form.register("password")} />}
        </Field>
        <SubmitButton pending={isSubmitting} className="w-full">
          Sign in
        </SubmitButton>
        <p className="text-sm">
          <TextLink to="/forgot-password">Forgot your password?</TextLink>
        </p>
      </form>
    </AuthLayout>
  )
}

export function RegisterPage() {
  const { start } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const form = useForm({
    resolver: zodResolver(
      z.object({
        role: z.enum(["recruiter", "candidate"]),
        full_name: z.string().trim().min(1, "Enter your name.").max(160),
        company: z.string().trim().max(160),
        email,
        password: passwordRule,
      }),
    ),
    defaultValues: { role: (params.get("role") === "candidate" ? "candidate" : "recruiter") as "candidate" | "recruiter", full_name: "", company: "", email: "", password: "" },
  })
  const { errors, isSubmitting } = form.formState
  const role = form.watch("role")
  const submit = form.handleSubmit(async ({ company, ...values }) => {
    try {
      const session = await api.post<SessionPayload>("/auth/register", { ...values, company: values.role === "recruiter" && company ? company : null })
      start(session)
      navigate(homeFor(session.user.role), { replace: true })
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) form.setError("email", { message: error.message })
      else form.setError("root", { message: errorMessage(error) })
    }
  })
  return (
    <AuthLayout title="Create your account" footer={<>Already have one? <TextLink to="/login">Sign in</TextLink></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <FormError>{errors.root?.message}</FormError>
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium">I want to</legend>
          <div className="grid grid-cols-2 gap-2">
            {([["recruiter", "Hire people"], ["candidate", "Improve my resume"]] as const).map(([value, label]) => (
              <label
                key={value}
                className={cn(
                  "cursor-pointer rounded-lg border bg-card px-3 py-2.5 text-center text-sm has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50",
                  role === value ? "border-primary bg-accent font-medium text-accent-foreground" : "hover:bg-secondary",
                )}
              >
                <input type="radio" value={value} className="sr-only" {...form.register("role")} />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <Field label="Full name" error={errors.full_name?.message}>
          {(p) => <Input autoComplete="name" className="bg-card" {...p} {...form.register("full_name")} />}
        </Field>
        {role === "recruiter" && (
          <Field label="Company" optional error={errors.company?.message}>
            {(p) => <Input autoComplete="organization" className="bg-card" {...p} {...form.register("company")} />}
          </Field>
        )}
        <Field label="Email" error={errors.email?.message}>
          {(p) => <Input type="email" autoComplete="email" className="bg-card" {...p} {...form.register("email")} />}
        </Field>
        <Field label="Password" error={errors.password?.message} hint="At least 10 characters, with a letter and a number.">
          {(p) => <Input type="password" autoComplete="new-password" className="bg-card" {...p} {...form.register("password")} />}
        </Field>
        <SubmitButton pending={isSubmitting} className="w-full">
          Create account
        </SubmitButton>
      </form>
    </AuthLayout>
  )
}

export function ForgotPasswordPage() {
  const [sent, setSent] = useState("")
  const form = useForm({ resolver: zodResolver(z.object({ email })), defaultValues: { email: "" } })
  const { errors, isSubmitting } = form.formState
  const submit = form.handleSubmit(async (values) => {
    try {
      setSent((await api.post<{ message: string }>("/auth/forgot-password", values)).message)
    } catch (error) {
      form.setError("root", { message: errorMessage(error) })
    }
  })
  if (sent) return <AuthLayout title="Check your email" description={sent} footer={<TextLink to="/login">Back to sign in</TextLink>} />
  return (
    <AuthLayout title="Reset your password" description="Enter your email and we will send you a link to choose a new password." footer={<TextLink to="/login">Back to sign in</TextLink>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <FormError>{errors.root?.message}</FormError>
        <Field label="Email" error={errors.email?.message}>
          {(p) => <Input type="email" autoComplete="email" autoFocus className="bg-card" {...p} {...form.register("email")} />}
        </Field>
        <SubmitButton pending={isSubmitting} className="w-full">
          Send the link
        </SubmitButton>
      </form>
    </AuthLayout>
  )
}

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const [done, setDone] = useState(false)
  const form = useForm({
    resolver: zodResolver(
      z.object({ password: passwordRule, repeat: z.string() }).refine((v) => v.password === v.repeat, { path: ["repeat"], message: "The passwords do not match." }),
    ),
    defaultValues: { password: "", repeat: "" },
  })
  const { errors, isSubmitting } = form.formState
  const submit = form.handleSubmit(async ({ password }) => {
    try {
      await api.post("/auth/reset-password", { token: params.get("token"), password })
      setDone(true)
    } catch (error) {
      form.setError("root", { message: errorMessage(error) })
    }
  })
  if (!params.get("token"))
    return <AuthLayout title="This link is incomplete" description="Open the full link from your email, or ask for a new one." footer={<TextLink to="/forgot-password">Send a new link</TextLink>} />
  if (done) return <AuthLayout title="Password changed" description="You can now sign in with your new password." footer={<TextLink to="/login">Go to sign in</TextLink>} />
  return (
    <AuthLayout title="Choose a new password" footer={<TextLink to="/forgot-password">Send a new link</TextLink>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <FormError>{errors.root?.message}</FormError>
        <Field label="New password" error={errors.password?.message} hint="At least 10 characters, with a letter and a number.">
          {(p) => <Input type="password" autoComplete="new-password" autoFocus className="bg-card" {...p} {...form.register("password")} />}
        </Field>
        <Field label="Repeat the password" error={errors.repeat?.message}>
          {(p) => <Input type="password" autoComplete="new-password" className="bg-card" {...p} {...form.register("repeat")} />}
        </Field>
        <SubmitButton pending={isSubmitting} className="w-full">
          Save password
        </SubmitButton>
      </form>
    </AuthLayout>
  )
}

export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get("token")
  const { user, update } = useAuth()
  const [state, setState] = useState<{ status: "working" | "done" | "failed"; message?: string }>(
    token ? { status: "working" } : { status: "failed", message: "Open the full link from your email." },
  )
  const sent = useRef(false)
  useEffect(() => {
    if (!token || sent.current) return
    sent.current = true // a link works once, so never send it twice
    api.post("/auth/verify-email", { token }).then(
      () => setState({ status: "done" }),
      (error) => setState({ status: "failed", message: errorMessage(error) }),
    )
  }, [token])
  useEffect(() => {
    if (state.status === "done" && user && !user.email_verified) update({ ...user, email_verified: true })
  }, [state.status, user, update])
  const title = { working: "Confirming your email", done: "Email confirmed", failed: "This link did not work" }[state.status]
  return (
    <AuthLayout title={title} description={state.message ?? (state.status === "done" ? "Thank you. Your account is ready." : "One moment.")}>
      {state.status !== "working" && (
        <Button asChild>
          <Link to={user ? homeFor(user.role) : "/login"}>{user ? "Continue" : "Go to sign in"}</Link>
        </Button>
      )}
    </AuthLayout>
  )
}
