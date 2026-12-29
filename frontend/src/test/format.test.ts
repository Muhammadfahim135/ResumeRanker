import { expect, test } from "vitest"
import { formatBytes, formatMonth, formatPeriod, formatYears, initials, plural, timeAgo } from "@/lib/format"

test("dates", () => {
  expect(formatMonth("2021-03")).toBe("Mar 2021")
  expect(formatMonth("2021")).toBe("2021")
  expect(formatPeriod({ start: "2021-03", end: "2022", is_current: false })).toBe("Mar 2021 to 2022")
  expect(formatPeriod({ start: "2021-03", end: null, is_current: true })).toBe("Mar 2021 to Present")
  expect(formatPeriod({ start: null, end: null, is_current: false })).toBe("")
  const now = Date.parse("2026-01-10T12:00:00Z")
  expect(timeAgo("2026-01-10T11:59:30Z", now)).toBe("just now")
  expect(timeAgo("2026-01-10T09:00:00Z", now)).toBe("3 h ago")
  expect(timeAgo("2025-12-01T09:00:00Z", now)).toBe("1 Dec 2025")
})

test("numbers and names", () => {
  expect(formatYears(null)).toBe("Unknown")
  expect(formatYears(1)).toBe("1 year")
  expect(formatYears(6.9)).toBe("6.9 years")
  expect(plural(1, "candidate")).toBe("1 candidate")
  expect(plural(1200, "entry", "entries")).toBe("1,200 entries")
  expect(formatBytes(10)).toBe("1 KB")
  expect(formatBytes(2.5 * 1024 * 1024)).toBe("2.5 MB")
  expect(initials("mei lin zhou")).toBe("ML")
})
