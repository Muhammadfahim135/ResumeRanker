import { useSyncExternalStore } from "react"

export type Theme = "system" | "light" | "dark"
const KEY = "theme" // also read by public/theme.js
const system = () => window.matchMedia?.("(prefers-color-scheme: dark)")
const listeners = new Set<() => void>()

function read(): Theme {
  try {
    const saved = localStorage.getItem(KEY)
    return saved === "light" || saved === "dark" ? saved : "system"
  } catch {
    return "system"
  }
}
const isDark = () => (read() === "system" ? !!system()?.matches : read() === "dark")

function apply() {
  document.documentElement.classList.toggle("dark", isDark())
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", isDark() ? "#0e1311" : "#ffffff")
  listeners.forEach((notify) => notify())
}

export function setTheme(theme: Theme) {
  try {
    if (theme === "system") localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, theme)
  } catch {
    // storage is blocked: the choice cannot be kept, so the system setting stays in use
  }
  apply()
}

/** Follows the system setting and other tabs while the app is open. */
export function watchTheme() {
  apply()
  system()?.addEventListener("change", apply)
  window.addEventListener("storage", apply)
}

const subscribe = (notify: () => void) => {
  listeners.add(notify)
  return () => void listeners.delete(notify)
}
export const useTheme = () => ({ theme: useSyncExternalStore(subscribe, read), dark: useSyncExternalStore(subscribe, isDark), setTheme })
