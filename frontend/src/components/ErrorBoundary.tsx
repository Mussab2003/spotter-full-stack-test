import { Component, type ReactNode } from 'react'

interface Props {
  message: string
  children: ReactNode
}

/** Keeps a crash in one part of the page from blanking the rest of it. */
export class ErrorBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    // Reloading also fetches code that failed to download, which rendering again would not.
    return (
      <div className="banner banner--error" role="alert">
        <p>{this.props.message}</p>
        <button type="button" className="secondary" onClick={() => window.location.reload()}>
          Reload page
        </button>
      </div>
    )
  }
}
