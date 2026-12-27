// Panels that show AEON's evolving state must keep refreshing while mounted.
//
// Measured 2026-11-13: eleven panels (observatory, identity, validation,
// bootstrap, memory, capabilities, evolution lens) loaded once at mount, so
// their values froze while AEON kept learning.
import * as fs from "fs";
import * as path from "path";
import { act, render } from "@testing-library/react";
import { useLiveRefresh } from "../../lib/polling";

function Probe({ fn, ms, dep }: { fn: () => unknown; ms: number; dep?: unknown }) {
  useLiveRefresh(fn, ms, [dep]);
  return null;
}

describe("useLiveRefresh", () => {
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => jest.useRealTimers());

  it("loads at mount and then on every interval", () => {
    const fn = jest.fn();
    render(<Probe fn={fn} ms={1000} />);
    expect(fn).toHaveBeenCalledTimes(1);
    act(() => { jest.advanceTimersByTime(3000); });
    expect(fn).toHaveBeenCalledTimes(4);
  });

  it("stops when the panel unmounts", () => {
    const fn = jest.fn();
    const { unmount } = render(<Probe fn={fn} ms={1000} />);
    unmount();
    act(() => { jest.advanceTimersByTime(5000); });
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it("uses the latest callback, not the one from the first render", () => {
    const first = jest.fn();
    const second = jest.fn();
    const { rerender } = render(<Probe fn={first} ms={1000} />);
    rerender(<Probe fn={second} ms={1000} />);
    act(() => { jest.advanceTimersByTime(1000); });
    expect(second).toHaveBeenCalledTimes(1);
    expect(first).toHaveBeenCalledTimes(1);
  });

  it("reloads immediately when a dependency changes", () => {
    const fn = jest.fn();
    const { rerender } = render(<Probe fn={fn} ms={10000} dep="a" />);
    rerender(<Probe fn={fn} ms={10000} dep="b" />);
    expect(fn).toHaveBeenCalledTimes(2);
  });
});

// Every panel that renders an evolving entity must refresh, not load once.
const LIVE_PANELS = [
  "components/observatory/BeliefMonitor.tsx",
  "components/observatory/CognitiveTimeline.tsx",
  "components/observatory/KnowledgeExplorer.tsx",
  "components/observatory/SimulationViewer.tsx",
  "components/observatory/CognitiveObservatory.tsx",
  "components/observatory/CognitiveCapabilities.tsx",
  "components/observatory/SelfMemoryExplorer.tsx",
  "components/EvolutionLensDashboard.tsx",
  "components/ValidationDashboard.tsx",
  "components/identity/IdentityDashboard.tsx",
  "components/bootstrap/BootstrapDashboard.tsx",
];

describe("evolving panels refresh while mounted", () => {
  it.each(LIVE_PANELS)("%s refreshes periodically", (rel) => {
    const src = fs.readFileSync(path.join(__dirname, "../..", rel), "utf8");
    expect(/useLiveRefresh\(|visibleInterval\(/.test(src)).toBe(true);
  });

  it("the observatory never replaces measured state with invented zeros", () => {
    const src = fs.readFileSync(
      path.join(__dirname, "../..", "components/observatory/CognitiveObservatory.tsx"), "utf8");
    expect(src).not.toMatch(/knowledge: \{ objects: 0, validated: 0/);
  });
});
