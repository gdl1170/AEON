import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  title: string;
  retryLabel: string;
}

interface State {
  failed: boolean;
}

/** Keeps a crashing panel from taking the whole interface down. */
export default class PanelErrorBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("panel crashed", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="m-4 rounded border border-red-400/40 p-4 text-sm text-red-300">
        <p className="mb-2">{this.props.title}</p>
        <button
          type="button"
          onClick={() => this.setState({ failed: false })}
          className="rounded border border-red-400/40 px-3 py-1 text-xs hover:bg-red-400/10"
        >
          {this.props.retryLabel}
        </button>
      </div>
    );
  }
}
