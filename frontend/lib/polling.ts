import { useEffect, useRef } from "react";

/**
 * Drop-in setInterval for polling: skips ticks while the tab is hidden and
 * while the previous async tick is still running. Returns a normal interval id,
 * so the existing clearInterval calls keep working.
 */
export function visibleInterval(
  fn: () => unknown,
  ms: number,
): ReturnType<typeof setInterval> {
  let running = false;
  return setInterval(() => {
    if (running) return;
    if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
    let result: unknown;
    try {
      result = fn();
    } catch (err) {
      console.warn("poll tick failed", err);
      return;
    }
    if (result && typeof (result as Promise<unknown>).then === "function") {
      running = true;
      (result as Promise<unknown>).then(
        () => { running = false; },
        (err) => { running = false; console.warn("poll tick failed", err); },
      );
    }
  }, ms);
}

/**
 * Load now, then keep the data current while the panel is mounted.
 *
 * Panels that show AEON's evolving state (knowledge, beliefs, identity,
 * capabilities, validation) must not freeze on the value read at mount:
 * the system keeps learning while the panel is open. ``fn`` always sees the
 * latest props/state (held in a ref), so callers need not memoise it.
 * Ticks are skipped while the tab is hidden or a previous load is running.
 */
export function useLiveRefresh(
  fn: () => unknown,
  ms: number,
  deps: ReadonlyArray<unknown> = [],
): void {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    void ref.current();
    const id = visibleInterval(() => ref.current(), ms);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ms, ...deps]);
}
