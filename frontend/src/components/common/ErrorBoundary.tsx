import { Component, type ReactNode } from "react";

/** Last line of defence: a render crash shows a message instead of a blank page. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error: Error) { console.error("UI error:", error); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="grid min-h-screen place-items-center px-4">
        <div className="max-w-sm text-center">
          <h1 className="text-lg font-semibold">Something went wrong</h1>
          <p className="mt-2 text-sm text-muted">The page hit an unexpected error. Reloading usually fixes it.</p>
          <button onClick={() => window.location.reload()} className="mt-4 rounded-md bg-accent px-3.5 py-2 text-sm font-medium text-white hover:bg-accent-hover">Reload</button>
        </div>
      </div>
    );
  }
}
