import { useCallback, useEffect, useState } from "react"
import { useSearchParams } from "react-router"

/** Filters kept in the address bar, so a view can be reloaded, shared and stepped back through. */
export function useFilters<K extends string>(...keys: K[]) {
  const [params, setParams] = useSearchParams()
  const values = Object.fromEntries(keys.map((k) => [k, params.get(k) ?? ""])) as Record<K, string>
  const set = useCallback(
    (changes: Partial<Record<K | "page", string>>) =>
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous)
          if (!("page" in changes)) next.delete("page")
          for (const [key, value] of Object.entries(changes) as [string, string | undefined][]) {
            if (value) next.set(key, value)
            else next.delete(key)
          }
          return next
        },
        { replace: true },
      ),
    [setParams],
  )
  return { values, set, page: Math.max(1, Number(params.get("page")) || 1), setPage: (p: number) => set({ page: p > 1 ? String(p) : "" } as Partial<Record<K | "page", string>>) }
}

export function useDebounced<T>(value: T, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}
