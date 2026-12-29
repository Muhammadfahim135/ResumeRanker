import "./lib/zod-config"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { App } from "./app"
import { ErrorBoundary } from "./components/error-boundary"
import { watchTheme } from "./lib/theme"
import "./index.css"

watchTheme()

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
)
