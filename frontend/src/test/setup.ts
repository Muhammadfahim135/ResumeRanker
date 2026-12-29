import "@testing-library/jest-dom/vitest"
import { cleanup, configure } from "@testing-library/react"
import { afterEach, vi } from "vitest"
import { setAccessToken } from "@/lib/api"

configure({ asyncUtilTimeout: 6000 }) // pages load on demand, which takes longer under test

// jsdom has no layout engine; these are what the components ask of one.
class Observer {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", Observer)
window.scrollTo = () => {}
Element.prototype.scrollIntoView = () => {}
Element.prototype.hasPointerCapture = () => false

afterEach(() => {
  cleanup()
  setAccessToken(null)
  sessionStorage.clear()
  localStorage.clear()
})
