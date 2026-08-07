import { Component, type ReactNode } from "react";

function detectWebGL(): boolean {
  if (typeof document === "undefined") return false;
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl") || c.getContext("experimental-webgl"));
  } catch {
    return false;
  }
}

const SUPPORTS_WEBGL = detectWebGL();

export function WebGLStatus() {
  return SUPPORTS_WEBGL ? null : <NoWebGL />;
}

function NoWebGL() {
  return (
    <div className="absolute inset-0 flex items-center justify-center p-6">
      <div className="text-center max-w-sm">
        <div className="text-2xl mb-2">🕸</div>
        <div className="text-sm text-gray-300 font-medium mb-1">WebGL non disponibile</div>
        <div className="text-[11px] text-gray-500 leading-relaxed">
          La visualizzazione 3D richiede WebGL. Abilitalo nel browser o usa una GPU
          supportata per vedere il grafico cognitivo.
        </div>
      </div>
    </div>
  );
}

/**
 * Guards a three.js Canvas against missing/disabled WebGL. Without this, an
 * unsupported environment would throw during renderer creation and unmount the
 * entire app.
 */
export function WebGLGuard({ children }: { children: ReactNode }) {
  return SUPPORTS_WEBGL ? (
    <ErrorBoundary>{children}</ErrorBoundary>
  ) : (
    <NoWebGL />
  );
}

class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (this.state.failed) return <NoWebGL />;
    return this.props.children;
  }
}
