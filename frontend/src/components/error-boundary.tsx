import { Component, type ReactNode } from "react"
import { Button } from "@/components/ui/button"

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="py-20 text-center">
        <h1 className="text-xl">This page ran into a problem</h1>
        <p className="mt-1 text-sm text-muted-foreground">Your data is safe. Reloading usually fixes it.</p>
        <Button className="mt-4" onClick={() => window.location.reload()}>
          Reload the page
        </Button>
      </div>
    )
  }
}
