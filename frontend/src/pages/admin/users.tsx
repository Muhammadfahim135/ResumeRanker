import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { MoreHorizontal, UserPlus, Users } from "lucide-react"
import { type FormEvent, useState } from "react"
import { Badge, EmptyState, Loaded, PageHeader, Pagination, Panel, SubmitButton } from "@/components/common"
import { Confirm } from "@/components/confirm"
import { Choice, Field, SearchInput } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { useDebounced, useFilters } from "@/hooks/use-params"
import { api, type SessionUser } from "@/lib/api"
import { useUser } from "@/lib/auth"
import { formatDate, timeAgo } from "@/lib/format"
import { useAction } from "@/lib/queries"
import type { Page } from "@/lib/types"

const ROLES = [{ value: "recruiter", label: "Recruiter" }, { value: "candidate", label: "Candidate" }, { value: "admin", label: "Administrator" }]
const roleLabel = (role: string) => ROLES.find((r) => r.value === role)?.label ?? role

export default function UsersPage() {
  const { values, set, page, setPage } = useFilters("role")
  const [search, setSearch] = useState("")
  const q = useDebounced(search)
  const query = useQuery({ queryKey: ["users", values.role, q, page], queryFn: ({ signal }) => api.get<Page<SessionUser>>("/admin/users", { q, role: values.role, page }, signal), placeholderData: keepPreviousData })
  return (
    <>
      <PageHeader title="Users" actions={<AddUser />} />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchInput value={search} onChange={setSearch} placeholder="Search by name or email" aria-label="Search users" />
        <Choice aria-label="Role" className="w-44" value={values.role} onChange={(role) => set({ role })} options={ROLES} allLabel="Any role" />
      </div>
      <Panel flush>
        <Loaded query={query}>
          {(data) => data.items.length ? (
            <>
              <div className="relative overflow-x-auto"><table className="w-full text-sm">
                <thead><tr className="border-b text-left text-[13px] text-muted-foreground"><th className="px-5 py-2.5 font-medium">Name</th><th className="px-3 font-medium">Role</th><th className="px-3 font-medium">Status</th><th className="px-3 font-medium">Joined</th><th className="px-3 font-medium">Last signed in</th><th className="px-5"><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>{data.items.map((u) => <UserRow key={u.id} user={u} />)}</tbody>
              </table></div>
              <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          ) : <EmptyState icon={Users} title="No users match" />}
        </Loaded>
      </Panel>
    </>
  )
}

function UserRow({ user: u }: { user: SessionUser }) {
  const self = useUser().id === u.id
  const [dialog, setDialog] = useState<"off" | "delete" | null>(null)
  const change = useAction((is_active: boolean) => api.patch(`/admin/users/${u.id}`, { is_active }), { success: (_, on) => (on ? "User activated" : "User deactivated") })
  const reset = useAction(() => api.post(`/admin/users/${u.id}/send-reset`), { success: "Password reset link sent" })
  const remove = useAction(() => api.delete(`/admin/users/${u.id}`), { success: "User deleted" })
  return (
    <tr className="border-b last:border-0">
      <td className="px-5 py-3"><span className="font-medium">{u.full_name}{self && <span className="font-normal text-muted-foreground"> (you)</span>}</span><span className="block text-[13px] text-muted-foreground">{u.email}</span></td>
      <td className="px-3">{roleLabel(u.role)}{u.recruiter?.company && <span className="block text-[13px] text-muted-foreground">{u.recruiter.company}</span>}</td>
      <td className="px-3"><Badge tone={!u.is_active ? "red" : u.email_verified ? "green" : "amber"}>{!u.is_active ? "Deactivated" : u.email_verified ? "Active" : "Email not confirmed"}</Badge></td>
      <td className="px-3 whitespace-nowrap text-muted-foreground">{formatDate(u.created_at)}</td>
      <td className="px-3 whitespace-nowrap text-muted-foreground">{u.last_login_at ? timeAgo(u.last_login_at) : "Never"}</td>
      <td className="px-5 text-right">
        <DropdownMenu>
          <DropdownMenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={`Actions for ${u.full_name}`}><MoreHorizontal /></Button></DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={() => reset.mutate()}>Send a password reset link</DropdownMenuItem>
            <DropdownMenuItem disabled={self} onSelect={() => (u.is_active ? setDialog("off") : change.mutate(true))}>{u.is_active ? "Deactivate" : "Activate"}</DropdownMenuItem>
            <DropdownMenuItem disabled={self} variant="destructive" onSelect={() => setDialog("delete")}>Delete</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <Confirm open={dialog === "off"} onOpenChange={(o) => !o && setDialog(null)} title={`Deactivate ${u.full_name}?`} description="They are signed out everywhere at once and cannot sign in. Their data stays, and you can activate them again." action="Deactivate" onConfirm={() => change.mutate(false)} />
        <Confirm open={dialog === "delete"} onOpenChange={(o) => !o && setDialog(null)} title={`Delete ${u.full_name}?`} description="This permanently deletes the account with all of its jobs, candidates, resumes and reports. It cannot be undone." action="Delete user" onConfirm={() => remove.mutate()} />
      </td>
    </tr>
  )
}

function AddUser() {
  const [open, setOpen] = useState(false)
  const [role, setRole] = useState("recruiter")
  const add = useAction((body: object) => api.post("/admin/users", body), { success: "User created", onDone: () => setOpen(false) })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    add.mutate({ full_name: f.get("full_name"), email: f.get("email"), password: f.get("password"), company: f.get("company") || null, role })
  }
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button><UserPlus /> Add user</Button></DialogTrigger>
      <DialogContent>
        <form onSubmit={submit}>
          <DialogHeader><DialogTitle>Add a user</DialogTitle><DialogDescription>Give them the password yourself, then ask them to change it in Settings.</DialogDescription></DialogHeader>
          <div className="my-5 space-y-4">
            <Field label="Full name">{(p) => <Input name="full_name" required maxLength={160} {...p} />}</Field>
            <Field label="Email">{(p) => <Input name="email" type="email" required autoComplete="off" {...p} />}</Field>
            <Field label="First password" hint="At least 10 characters, with a letter and a number.">{(p) => <Input name="password" type="password" required minLength={10} autoComplete="new-password" {...p} />}</Field>
            <Field label="Role">{(p) => <Choice options={ROLES} value={role} onChange={setRole} {...p} />}</Field>
            {role === "recruiter" && <Field label="Company" optional>{(p) => <Input name="company" {...p} />}</Field>}
          </div>
          <DialogFooter><SubmitButton pending={add.isPending}>Create user</SubmitButton></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
