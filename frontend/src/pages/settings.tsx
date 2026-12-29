import { zodResolver } from "@hookform/resolvers/zod"
import { useQuery } from "@tanstack/react-query"
import { type FormEvent, useState } from "react"
import { useForm } from "react-hook-form"
import { useNavigate } from "react-router"
import { toast } from "sonner"
import { z } from "zod"
import { ActivityTable } from "@/components/activity-table"
import { Badge, Loaded, PageHeader, Panel, SubmitButton } from "@/components/common"
import { Field } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { totalWeight, WeightsEditor } from "@/components/weights-editor"
import { api, errorMessage, type SessionPayload, type SessionUser, setAccessToken } from "@/lib/api"
import { useAuth, useUser } from "@/lib/auth"
import { timeAgo } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Weights } from "@/lib/types"
import { passwordRule } from "./auth/auth-pages"

export default function SettingsPage() {
  const user = useUser()
  const recruiter = user.role === "recruiter"
  return (
    <>
      <PageHeader title="Settings" />
      <Tabs defaultValue="profile">
        <div className="overflow-x-auto overflow-y-hidden [scrollbar-width:none]"><TabsList><TabsTrigger value="profile">Profile</TabsTrigger>{recruiter && <TabsTrigger value="matching">Matching</TabsTrigger>}<TabsTrigger value="security">Security</TabsTrigger>{user.role !== "admin" && <TabsTrigger value="activity">Activity</TabsTrigger>}<TabsTrigger value="data">Your data</TabsTrigger></TabsList></div>
        <TabsContent value="profile" className="mt-4 max-w-2xl"><Profile user={user} /></TabsContent>
        {recruiter && <TabsContent value="matching" className="mt-4 max-w-2xl"><Matching /></TabsContent>}
        <TabsContent value="security" className="mt-4 max-w-2xl space-y-6"><Password /><Sessions /></TabsContent>
        <TabsContent value="activity" className="mt-4 max-w-3xl"><ActivityTable path="/activity" title="Your activity" /></TabsContent>
        <TabsContent value="data" className="mt-4 max-w-2xl"><YourData user={user} /></TabsContent>
      </Tabs>
    </>
  )
}

function Profile({ user }: { user: SessionUser }) {
  const { update } = useAuth()
  const save = useAction((body: object) => api.patch<SessionUser>("/auth/me", body), { success: "Profile saved", onDone: update })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    save.mutate(Object.fromEntries([...f.entries()].map(([k, v]) => [k, (v as string).trim() || null])))
  }
  return (
    <Panel title="Profile">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Full name">{(p) => <Input name="full_name" required maxLength={160} defaultValue={user.full_name} {...p} />}</Field>
        <Field label="Email" hint={user.email_verified ? "Confirmed" : "Not confirmed yet"}>{(p) => <Input value={user.email} readOnly disabled {...p} />}</Field>
        {user.role === "recruiter" && <>
          <Field label="Company" optional>{(p) => <Input name="company" defaultValue={user.recruiter?.company ?? ""} {...p} />}</Field>
          <Field label="Job title" optional>{(p) => <Input name="job_title" defaultValue={user.recruiter?.job_title ?? ""} {...p} />}</Field>
          <Field label="Phone" optional>{(p) => <Input name="phone" maxLength={40} defaultValue={user.recruiter?.phone ?? ""} {...p} />}</Field>
        </>}
        <div className="sm:col-span-2"><SubmitButton pending={save.isPending}>Save profile</SubmitButton></div>
      </form>
    </Panel>
  )
}

interface Preferences { weights: Weights; uses_platform_weights: boolean; auto_screen: boolean; notify_on_processing: boolean }

function Matching() {
  const query = useQuery({ queryKey: ["preferences"], queryFn: ({ signal }) => api.get<Preferences>("/preferences", undefined, signal), staleTime: Infinity })
  return <Loaded query={query}>{(p) => <MatchingForm key={JSON.stringify(p)} initial={p} />}</Loaded>
}

function MatchingForm({ initial }: { initial: Preferences }) {
  const [p, setP] = useState(initial)
  const save = useAction(() => api.put("/preferences", p), { success: "Preferences saved" })
  const Toggle = ({ name, title, text }: { name: "uses_platform_weights" | "auto_screen" | "notify_on_processing"; title: string; text: string }) => (
    <label className="flex items-center justify-between gap-6 text-sm"><span><span className="font-medium">{title}</span><span className="block text-muted-foreground">{text}</span></span><Switch checked={p[name]} onCheckedChange={(v) => setP({ ...p, [name]: v })} /></label>
  )
  return (
    <div className="space-y-6">
      <Panel title="When resumes arrive"><div className="space-y-5">{Toggle({ name: "auto_screen", title: "Score automatically", text: "Compare each new resume with the job it was uploaded for." })}{Toggle({ name: "notify_on_processing", title: "Notify me", text: "Tell me when an upload has been read." })}</div></Panel>
      <Panel title="Your default weights" description="For jobs without weights of their own. Run a screening again to apply a change to existing scores.">
        {Toggle({ name: "uses_platform_weights", title: "Use the platform's weights", text: "Turn this off to set your own." })}
        <div className="mt-5 border-t pt-5"><WeightsEditor value={p.weights} disabled={p.uses_platform_weights} onChange={(weights) => setP({ ...p, weights })} /></div>
      </Panel>
      <Button disabled={save.isPending || !totalWeight(p.weights) || JSON.stringify(p) === JSON.stringify(initial)} onClick={() => save.mutate()}>Save preferences</Button>
    </div>
  )
}

function Password() {
  const form = useForm({ resolver: zodResolver(z.object({ current_password: z.string().min(1, "Enter your current password."), new_password: passwordRule })), defaultValues: { current_password: "", new_password: "" } })
  const { errors, isSubmitting } = form.formState
  const submit = form.handleSubmit(async (v) => {
    try {
      const session = await api.post<SessionPayload>("/auth/change-password", v)
      setAccessToken(session.access_token) // the old one stopped working
      form.reset()
      toast.success("Password changed. Other devices were signed out.")
    } catch (error) {
      form.setError("current_password", { message: errorMessage(error) })
    }
  })
  return (
    <Panel title="Change password">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Current password" error={errors.current_password?.message}>{(p) => <Input type="password" autoComplete="current-password" {...p} {...form.register("current_password")} />}</Field>
        <Field label="New password" error={errors.new_password?.message} hint="At least 10 characters, with a letter and a number.">{(p) => <Input type="password" autoComplete="new-password" {...p} {...form.register("new_password")} />}</Field>
        <SubmitButton pending={isSubmitting}>Change password</SubmitButton>
      </form>
    </Panel>
  )
}

const device = (agent: string | null) => {
  if (!agent) return "Unknown device"
  const browser = /Edg\//.test(agent) ? "Edge" : /Firefox\//.test(agent) ? "Firefox" : /Chrome\//.test(agent) ? "Chrome" : /Safari\//.test(agent) ? "Safari" : agent.split("/")[0]
  const system = /Windows/.test(agent) ? "Windows" : /Android/.test(agent) ? "Android" : /iPhone|iPad/.test(agent) ? "iOS" : /Mac OS/.test(agent) ? "macOS" : /Linux/.test(agent) ? "Linux" : ""
  return system ? `${browser} on ${system}` : browser
}

function Sessions() {
  const query = useQuery({ queryKey: ["sessions"], queryFn: ({ signal }) => api.get<{ id: string; user_agent: string | null; ip: string | null; last_used_at: string; is_current: boolean }[]>("/auth/sessions", undefined, signal) })
  const end = useAction((id: string) => api.delete(`/auth/sessions/${id}`), { success: "Device signed out" })
  return (
    <Panel title="Where you are signed in" flush>
      <Loaded query={query} rows={2}>
        {(list) => <ul className="divide-y">{list.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-4 px-5 py-3 text-sm"><span>{device(s.user_agent)}<span className="block text-[13px] text-muted-foreground">{[s.ip, `active ${timeAgo(s.last_used_at)}`].filter(Boolean).join(" · ")}</span></span>
            {s.is_current ? <Badge tone="green">This device</Badge> : <Button variant="outline" size="sm" disabled={end.isPending} onClick={() => end.mutate(s.id)}>Sign out</Button>}</li>
        ))}</ul>}
      </Loaded>
    </Panel>
  )
}

function YourData({ user }: { user: SessionUser }) {
  const { signOut } = useAuth()
  const navigate = useNavigate()
  const [password, setPassword] = useState("")
  const save = useAction(async () => {
    const url = URL.createObjectURL(await api.blob("/auth/me/export"))
    Object.assign(document.createElement("a"), { href: url, download: "resumeranker-data.json" }).click()
    setTimeout(() => URL.revokeObjectURL(url), 10_000)
  })
  const remove = useAction(() => api.delete("/auth/me", { password }), { success: "Your account was deleted", onDone: () => void signOut().then(() => navigate("/")) })
  return (
    <div className="space-y-6">
      <Panel title="Download your data" description="Everything stored about your account, as a JSON file."><Button variant="outline" disabled={save.isPending} onClick={() => save.mutate()}>Download</Button></Panel>
      <Panel title="Delete your account" description={user.role === "recruiter" ? "Deletes your account, jobs, candidates, resumes and scores. It cannot be undone." : "Deletes your account and everything in it. It cannot be undone."}>
        <Dialog onOpenChange={() => setPassword("")}>
          <DialogTrigger asChild><Button variant="outline" className="text-destructive">Delete account</Button></DialogTrigger>
          <DialogContent>
            <form onSubmit={(e) => { e.preventDefault(); remove.mutate() }}>
              <DialogHeader><DialogTitle>Delete your account?</DialogTitle><DialogDescription>Everything is removed at once and cannot be brought back. Enter your password to confirm.</DialogDescription></DialogHeader>
              <Field label="Password" className="my-5">{(p) => <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} {...p} />}</Field>
              <DialogFooter><SubmitButton variant="destructive" pending={remove.isPending} disabled={!password}>Delete everything</SubmitButton></DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </Panel>
    </div>
  )
}
