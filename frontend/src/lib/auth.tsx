import { useQueryClient } from "@tanstack/react-query"
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react"
import { api, ApiError, refreshSession, type SessionPayload, type SessionUser, setAccessToken, setSessionEndHandler } from "./api"

interface AuthState {
  user: SessionUser | null
  status: "loading" | "ready" | "offline" | "busy"
  start: (session: SessionPayload) => void
  update: (user: SessionUser) => void
  signOut: () => Promise<void>
  retry: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null)
  const [status, setStatus] = useState<AuthState["status"]>("loading")
  const queryClient = useQueryClient()

  const end = useCallback(() => {
    setAccessToken(null)
    setUser(null)
    queryClient.clear()
  }, [queryClient])

  const restore = useCallback(() => {
    refreshSession()
      .then((session) => {
        setUser(session?.user ?? null)
        setStatus("ready")
      })
      .catch((e) => setStatus(e instanceof ApiError && e.status === 429 ? "busy" : "offline"))
  }, [])

  useEffect(() => {
    setSessionEndHandler(end)
    restore()
  }, [end, restore])

  const value = useMemo<AuthState>(
    () => ({
      user,
      status,
      start: (session) => {
        queryClient.clear()
        setAccessToken(session.access_token)
        setUser(session.user)
        setStatus("ready") // signing in proves the server answers
      },
      update: setUser,
      signOut: async () => {
        await api.post("/auth/logout").catch(() => {})
        end()
      },
      retry: () => {
        setStatus("loading")
        restore()
      },
    }),
    [user, status, queryClient, end, restore],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error("useAuth must be used inside AuthProvider")
  return value
}

export function useUser() {
  const { user } = useAuth()
  if (!user) throw new Error("useUser needs a signed-in user")
  return user
}

export const homeFor = (role: SessionUser["role"]) => ({ admin: "/admin", recruiter: "/dashboard", candidate: "/my" })[role]
