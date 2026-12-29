import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { expect, test } from "vitest"
import { AppRoutes } from "@/app"
import { fakeApi, NO_SESSION, renderAt, session } from "./helpers"

const EMPTY_DASHBOARD = { "GET /notifications": { body: { unread: 0, items: [] } } }

test("a signed-out visitor is sent to sign in, then back to the page they wanted", async () => {
  const server = fakeApi({
    ...EMPTY_DASHBOARD,
    "POST /auth/refresh": NO_SESSION,
    "POST /auth/login": { body: session("recruiter") },
    "GET /jobs": { body: { items: [], total: 0, page: 1, page_size: 20 } },
    "GET /jobs/departments": { body: [] },
  })
  renderAt("/jobs", <AppRoutes />)
  await userEvent.type(await screen.findByLabelText("Email"), "recruiter@example.com")
  await userEvent.type(screen.getByLabelText("Password"), "a-password-1")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByRole("heading", { name: "Jobs" })).toBeInTheDocument()
  expect(server.to("POST /auth/login")[0].body).toEqual({ email: "recruiter@example.com", password: "a-password-1" })
  expect(server.to("GET /jobs")[0].headers.get("Authorization")).toBe("Bearer token-1")
})

test("signing in works even when the first check found the server down", async () => {
  fakeApi({
    ...EMPTY_DASHBOARD,
    "POST /auth/refresh": { status: 502 },
    "POST /auth/login": { body: session("recruiter") },
    "GET /jobs": { body: { items: [], total: 0, page: 1, page_size: 20 } },
    "GET /jobs/departments": { body: [] },
  })
  renderAt("/login", <AppRoutes />)
  await userEvent.type(await screen.findByLabelText("Email"), "recruiter@example.com")
  await userEvent.type(screen.getByLabelText("Password"), "a-password-1")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument()
  expect(screen.queryByText("The server is not responding")).not.toBeInTheDocument()
})

test("a wrong password shows the server's message and keeps the form", async () => {
  fakeApi({ "POST /auth/refresh": NO_SESSION, "POST /auth/login": { status: 401, body: { detail: "The email or password is not correct.", code: "invalid_credentials" } } })
  renderAt("/login", <AppRoutes />)
  await userEvent.type(await screen.findByLabelText("Email"), "someone@example.com")
  await userEvent.type(screen.getByLabelText("Password"), "wrong-password-1")
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }))
  expect(await screen.findByText("The email or password is not correct.")).toBeInTheDocument()
  expect(screen.getByLabelText("Email")).toHaveValue("someone@example.com")
})

test("candidates cannot open recruiter or admin pages", async () => {
  for (const path of ["/jobs", "/admin/users"]) {
    fakeApi({ ...EMPTY_DASHBOARD, "POST /auth/refresh": { body: session("candidate") } })
    const view = renderAt(path, <AppRoutes />)
    expect(await screen.findByRole("heading", { name: "Hello, Sam" })).toBeInTheDocument()
    view.unmount()
  }
})

test("an unreachable server offers another try", async () => {
  let up = false
  fakeApi({ ...EMPTY_DASHBOARD, "POST /auth/refresh": () => (up ? { body: session("candidate") } : { status: 502 }) })
  renderAt("/my", <AppRoutes />)
  const again = await screen.findByRole("button", { name: "Try again" })
  up = true
  await userEvent.click(again)
  expect(await screen.findByRole("heading", { name: "Hello, Sam" })).toBeInTheDocument()
})

test("being rate limited does not sign anyone out", async () => {
  let limited = true
  fakeApi({ ...EMPTY_DASHBOARD, "POST /auth/refresh": () => (limited ? { status: 429, body: { detail: "Too many requests.", code: "rate_limited" } } : { body: session("candidate") }) })
  renderAt("/my", <AppRoutes />)
  expect(await screen.findByRole("heading", { name: "Too many requests" })).toBeInTheDocument()
  limited = false
  await userEvent.click(screen.getByRole("button", { name: "Try again" }))
  expect(await screen.findByRole("heading", { name: "Hello, Sam" })).toBeInTheDocument()
})

test("registration checks the form before sending it", async () => {
  const server = fakeApi({ "POST /auth/refresh": NO_SESSION, "POST /auth/register": { status: 409, body: { detail: "An account with this email already exists.", code: "conflict" } } })
  renderAt("/register", <AppRoutes />)
  const submit = await screen.findByRole("button", { name: "Create account" })
  await userEvent.click(submit)
  expect(await screen.findByText("Enter your name.")).toBeInTheDocument()
  expect(server.to("POST /auth/register")).toHaveLength(0)

  await userEvent.type(screen.getByLabelText("Full name"), "Ada Byron")
  await userEvent.type(screen.getByLabelText("Email"), "ada@example.com")
  await userEvent.type(screen.getByLabelText("Password"), "onlyletters")
  await userEvent.click(submit)
  expect(await screen.findByText("Include at least one number.")).toBeInTheDocument()

  await userEvent.type(screen.getByLabelText("Password"), "42")
  await userEvent.click(submit)
  expect(await screen.findByText("An account with this email already exists.")).toBeInTheDocument()
  expect(server.to("POST /auth/register")[0].body).toMatchObject({ role: "recruiter", company: null })
})

test("an unknown address says so", async () => {
  fakeApi({ "POST /auth/refresh": NO_SESSION })
  renderAt("/nothing-here", <AppRoutes />)
  expect(await screen.findByText("This page does not exist")).toBeInTheDocument()
})
