import { expect, test, vi } from "vitest"
import { api, ApiError, refreshSession, setAccessToken, setSessionEndHandler, withQuery } from "@/lib/api"
import { fakeApi, NO_SESSION, session } from "./helpers"

const expired = { status: 401, body: { detail: "Your session has expired.", code: "expired" } }

test("an expired access token is renewed once and the request repeated", async () => {
  setAccessToken("old")
  const server = fakeApi({
    "GET /jobs": (c) => (c.headers.get("Authorization") === "Bearer new" ? { body: { items: [] } } : expired),
    "POST /auth/refresh": { body: session("recruiter", "new") },
  })
  await expect(api.get("/jobs")).resolves.toEqual({ items: [] })
  expect(server.to("GET /jobs")).toHaveLength(2)
  expect(server.to("POST /auth/refresh")).toHaveLength(1)
})

test("requests that expire together share one renewal", async () => {
  setAccessToken("old")
  const server = fakeApi({
    "GET /jobs": (c) => (c.headers.get("Authorization") === "Bearer new" ? { body: 1 } : expired),
    "GET /candidates": (c) => (c.headers.get("Authorization") === "Bearer new" ? { body: 2 } : expired),
    "POST /auth/refresh": { body: session("recruiter", "new") },
  })
  await expect(Promise.all([api.get("/jobs"), api.get("/candidates")])).resolves.toEqual([1, 2])
  expect(server.to("POST /auth/refresh")).toHaveLength(1)
})

test("a session that cannot be renewed ends, and the error is reported", async () => {
  setAccessToken("old")
  const ended = vi.fn()
  setSessionEndHandler(ended)
  fakeApi({ "GET /jobs": expired, "POST /auth/refresh": NO_SESSION })
  await expect(api.get("/jobs")).rejects.toMatchObject({ status: 401 })
  expect(ended).toHaveBeenCalledOnce()
})

test("a renewal that lost a race with another tab is tried again", async () => {
  let attempt = 0
  fakeApi({ "POST /auth/refresh": () => (attempt++ ? { body: session("recruiter") } : { status: 401, body: { detail: "Used", code: "session_expired" } }) })
  await expect(refreshSession()).resolves.toMatchObject({ access_token: "token-1" })
})

test("errors carry the server's message and field details", async () => {
  fakeApi({ "POST /jobs": { status: 422, body: { detail: "Please check the form.", code: "invalid", fields: { title: "Required" } } } })
  const error = await api.post("/jobs", {}).catch((e) => e)
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ message: "Please check the form.", fields: { title: "Required" } })
})

test("no connection gives a readable message", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")))
  await expect(api.get("/jobs")).rejects.toMatchObject({ code: "network", message: expect.stringContaining("Check your connection") })
})

test("empty filters are left out of the address and lists are repeated", () => {
  expect(withQuery("/x", { q: "", page: 2, job_id: null, needs_review: false, skills: ["Go", "C#"] })).toBe("/x?page=2&needs_review=false&skills=Go&skills=C%23")
})
