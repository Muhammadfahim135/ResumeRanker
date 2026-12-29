/**
 * API client. The access token lives in memory only; the refresh token is an httpOnly cookie that
 * scripts cannot read. A request that fails with 401 refreshes the session once and is repeated.
 */
export class ApiError extends Error {
  status: number
  code: string
  fields: Record<string, string>

  constructor(status: number, message: string, code = "error", fields: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.code = code
    this.fields = fields
  }
}

const BASE = "/api/v1"
let accessToken: string | null = null
let refreshing: Promise<SessionPayload | null> | null = null
let onSessionEnd: () => void = () => {}

export interface SessionUser {
  id: string
  email: string
  full_name: string
  role: "admin" | "recruiter" | "candidate"
  is_active: boolean
  email_verified: boolean
  created_at: string
  last_login_at: string | null
  recruiter: { company: string | null; job_title: string | null; phone: string | null } | null
}

export interface SessionPayload {
  access_token: string
  expires_in: number
  user: SessionUser
}

export const setAccessToken = (token: string | null) => {
  accessToken = token
}
export const setSessionEndHandler = (handler: () => void) => {
  onSessionEnd = handler
}

type Query = Record<string, string | number | boolean | null | undefined | string[]>

export function withQuery(path: string, query?: Query) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v))
    else if (value !== undefined && value !== null && value !== "") params.set(key, String(value))
  }
  const text = params.toString()
  return text ? `${path}?${text}` : path
}

async function toError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json()
    return new ApiError(response.status, body.detail ?? "Something went wrong.", body.code, body.fields ?? {})
  } catch {
    const message =
      response.status >= 500 ? "The server is not responding. Please try again in a moment." : "Something went wrong."
    return new ApiError(response.status, message)
  }
}

async function requestRefresh(): Promise<SessionPayload | null> {
  for (let attempt = 0; attempt < 2; attempt++) {
    const response = await fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "same-origin" })
    if (response.ok) return response.json()
    const error = await toError(response)
    if (error.code === "no_session") return null
    // Neither says that the session has ended.
    if (response.status >= 500 || response.status === 429) throw error
    // Another tab may have rotated the token at the same moment; its new cookie works now.
    if (attempt === 0) await new Promise((resolve) => setTimeout(resolve, 400))
  }
  return null
}

/** Start or renew the session from the refresh cookie. Simultaneous callers share one request. */
export function refreshSession() {
  refreshing ??= requestRefresh()
    .then((session) => {
      accessToken = session?.access_token ?? null
      return session
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

type Transport = (url: string, init: RequestInit) => Promise<Response>

/** Like fetch, which cannot report how much of an upload has been sent. */
const withProgress = (onProgress: (share: number) => void): Transport => (url, init) =>
  new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open(init.method ?? "POST", url)
    new Headers(init.headers).forEach((value, name) => request.setRequestHeader(name, value))
    request.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total)
    }
    request.onload = () => resolve(new Response(request.responseText, { status: request.status }))
    request.onerror = () => reject(new TypeError("Network error"))
    request.onabort = () => reject(new DOMException("Cancelled", "AbortError"))
    init.signal?.addEventListener("abort", () => request.abort())
    request.send(init.body as FormData)
  })

async function send(path: string, init: RequestInit, retry = true, transport: Transport = fetch): Promise<Response> {
  const headers = new Headers(init.headers)
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`)
  let response: Response
  try {
    response = await transport(`${BASE}${path}`, { ...init, headers, credentials: "same-origin" })
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.", "network")
  }
  if (response.status === 401 && retry && accessToken) {
    if (await refreshSession()) return send(path, init, false, transport)
    onSessionEnd()
  }
  if (!response.ok) throw await toError(response)
  return response
}

async function json<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await send(path, {
    method,
    signal,
    ...(body !== undefined && { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
  })
  return response.json()
}

export const api = {
  get: <T>(path: string, query?: Query, signal?: AbortSignal) => json<T>("GET", withQuery(path, query), undefined, signal),
  post: <T>(path: string, body?: unknown) => json<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => json<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => json<T>("PATCH", path, body),
  delete: <T>(path: string, body?: unknown) => json<T>("DELETE", path, body),
  upload: async <T>(path: string, form: FormData, onProgress: (share: number) => void = () => {}, signal?: AbortSignal): Promise<T> =>
    (await send(path, { method: "POST", body: form, signal }, true, withProgress(onProgress))).json(),
  blob: async (path: string, query?: Query) => (await send(withQuery(path, query), { method: "GET" })).blob(),
}

/** Save a file the API generates, using the name the server suggests. */
export async function download(path: string, query?: Query) {
  const response = await send(withQuery(path, query), { method: "GET" })
  const header = response.headers.get("Content-Disposition") ?? ""
  const encoded = /filename\*=UTF-8''([^;]+)/.exec(header)?.[1]
  const name = encoded ? decodeURIComponent(encoded) : (/filename="([^"]+)"/.exec(header)?.[1] ?? "download")
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong. Please try again."
