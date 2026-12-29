import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render } from "@testing-library/react"
import { type ReactNode } from "react"
import { MemoryRouter } from "react-router"
import { vi } from "vitest"
import { TooltipProvider } from "@/components/ui/tooltip"
import type { SessionPayload, SessionUser } from "@/lib/api"
import { AuthProvider } from "@/lib/auth"

export interface Call { method: string; path: string; query: URLSearchParams; headers: Headers; body: unknown }
type Reply = { status?: number; body?: unknown }
type Handler = Reply | ((call: Call) => Reply)

export const NO_SESSION: Reply = { status: 401, body: { detail: "Please sign in.", code: "no_session" } }

/** Uploads use XMLHttpRequest to report progress. This one passes them on to the fake fetch. */
class FakeXhr {
  upload: { onprogress?: (e: { lengthComputable: boolean; loaded: number; total: number }) => void } = {}
  onload?: () => void
  onerror?: () => void
  onabort?: () => void
  status = 0
  responseText = ""
  private method = "GET"
  private url = ""
  private headers = new Headers()
  open(method: string, url: string) { this.method = method; this.url = url }
  setRequestHeader(name: string, value: string) { this.headers.set(name, value) }
  abort() { this.onabort?.() }
  async send(body: FormData) {
    try {
      this.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 2 })
      const response = await fetch(this.url, { method: this.method, headers: this.headers, body })
      this.status = response.status
      this.responseText = await response.text()
      this.onload?.()
    } catch {
      this.onerror?.()
    }
  }
}

/** Replaces the network. Routes are "METHOD /path" without the /api/v1 prefix. */
export function fakeApi(routes: Record<string, Handler>) {
  const calls: Call[] = []
  vi.stubGlobal("XMLHttpRequest", FakeXhr)
  vi.stubGlobal("fetch", vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = new URL(input, "http://app.test")
    const call: Call = {
      method: init.method ?? "GET", path: url.pathname.replace("/api/v1", ""), query: url.searchParams,
      headers: new Headers(init.headers), body: typeof init.body === "string" ? JSON.parse(init.body) : init.body,
    }
    calls.push(call)
    const handler = routes[`${call.method} ${call.path}`]
    if (!handler) return Response.json({ detail: `No route for ${call.method} ${call.path}` }, { status: 404 })
    const reply = typeof handler === "function" ? handler(call) : handler
    return Response.json(reply.body ?? {}, { status: reply.status ?? 200 })
  }))
  return { calls, to: (route: string) => calls.filter((c) => `${c.method} ${c.path}` === route) }
}

export const session = (role: SessionUser["role"], token = "token-1"): SessionPayload => ({
  access_token: token,
  expires_in: 900,
  user: {
    id: "u1", email: `${role}@example.com`, full_name: "Sam Rivera", role, is_active: true, email_verified: true,
    created_at: "2026-01-01T00:00:00Z", last_login_at: null, recruiter: role === "recruiter" ? { company: "Acme", job_title: null, phone: null } : null,
  },
})

export function renderAt(path: string, ui: ReactNode, { auth = true } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <MemoryRouter initialEntries={[path]}>{auth ? <AuthProvider>{ui}</AuthProvider> : ui}</MemoryRouter>
      </TooltipProvider>
    </QueryClientProvider>,
  )
}
