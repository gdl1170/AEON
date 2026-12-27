import fs from "fs";
import path from "path";
import { act, render, screen } from "@testing-library/react";
import { authedFetch, clearApiKey, getStoredApiKey, setApiKey } from "../../lib/api";
import { visibleInterval } from "../../lib/polling";
import { statusFromHealth } from "../../hooks/usePersistenceStatus";
import PanelErrorBoundary from "../../components/PanelErrorBoundary";

const ROOT = path.resolve(__dirname, "../..");

function sources(dir: string): string[] {
  return fs.readdirSync(path.join(ROOT, dir), { withFileTypes: true }).flatMap((e) => {
    const rel = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "__tests__" ? [] : sources(rel);
    return /\.tsx?$/.test(e.name) ? [rel] : [];
  });
}

const ALL = ["components", "pages", "hooks", "services", "stores", "lib", "contexts"].flatMap(sources);

describe("API key handling", () => {
  afterEach(() => clearApiKey());

  it("keeps the key out of localStorage", () => {
    setApiKey("secret-test-value");
    expect(getStoredApiKey()).toBe("secret-test-value");
    expect(window.localStorage.getItem("aeon_api_key")).toBeNull();
  });

  it("no source reads a public env var holding a credential", () => {
    const leaks = ALL.filter((f) =>
      /NEXT_PUBLIC_\w*(KEY|SECRET|TOKEN|PASSWORD)/.test(fs.readFileSync(path.join(ROOT, f), "utf8")));
    expect(leaks).toEqual([]);
  });

  it("authedFetch sends credentials and the key without touching other headers", async () => {
    const spy = jest.fn().mockResolvedValue(new Response("{}"));
    const original = global.fetch;
    global.fetch = spy as unknown as typeof fetch;
    try {
      setApiKey("k");
      await authedFetch("/x", { method: "POST", headers: { "Content-Type": "application/json" } });
      const init = spy.mock.calls[0][1];
      expect(init.credentials).toBe("include");
      expect(init.method).toBe("POST");
      expect(init.headers.get("X-API-Key")).toBe("k");
      expect(init.headers.get("Content-Type")).toBe("application/json");
      clearApiKey();
      await authedFetch("/x");
      expect(spy.mock.calls[1][1].headers.has("X-API-Key")).toBe(false);
    } finally {
      global.fetch = original;
    }
  });
});

describe("single client", () => {
  it("only lib/ calls the raw fetch", () => {
    const direct = ALL.filter((f) => !f.startsWith("lib" + path.sep) &&
      /(^|[^\w.])fetch\(/m.test(fs.readFileSync(path.join(ROOT, f), "utf8")));
    expect(direct).toEqual([]);
  });
});

describe("visibleInterval", () => {
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => {
    jest.useRealTimers();
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
  });

  const setVisibility = (value: string) =>
    Object.defineProperty(document, "visibilityState", { value, configurable: true });

  it("pauses while hidden and resumes", () => {
    const fn = jest.fn();
    const id = visibleInterval(fn, 1000);
    jest.advanceTimersByTime(1000);
    expect(fn).toHaveBeenCalledTimes(1);
    setVisibility("hidden");
    jest.advanceTimersByTime(3000);
    expect(fn).toHaveBeenCalledTimes(1);
    setVisibility("visible");
    jest.advanceTimersByTime(1000);
    expect(fn).toHaveBeenCalledTimes(2);
    clearInterval(id);
  });

  it("never overlaps an async tick and recovers after a rejection", async () => {
    let release: (v?: unknown) => void = () => undefined;
    const warn = jest.spyOn(console, "warn").mockImplementation(() => undefined);
    const fn = jest.fn(() => new Promise((_, reject) => { release = reject; }));
    const id = visibleInterval(fn, 1000);
    jest.advanceTimersByTime(3000);
    expect(fn).toHaveBeenCalledTimes(1);
    release(new Error("boom"));
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    jest.advanceTimersByTime(1000);
    expect(fn).toHaveBeenCalledTimes(2);
    clearInterval(id);
    warn.mockRestore();
  });

  it("clearInterval stops it", () => {
    const fn = jest.fn();
    clearInterval(visibleInterval(fn, 1000));
    jest.advanceTimersByTime(5000);
    expect(fn).not.toHaveBeenCalled();
  });
});

describe("persistence status", () => {
  it.each([
    [{ durable: true }, "durable"],
    [{ durable: false }, "temporary"],
    [{}, "unknown"],
    [{ durable: "yes" }, "unknown"],
    [null, "unknown"],
  ])("%j -> %s", (health, expected) => {
    expect(statusFromHealth(health)).toBe(expected);
  });
});

describe("PanelErrorBoundary", () => {
  function Boom(): JSX.Element {
    throw new Error("panel exploded");
  }

  it("contains a crash and offers a retry", () => {
    const error = jest.spyOn(console, "error").mockImplementation(() => undefined);
    render(
      <div>
        <p>resto interfaccia</p>
        <PanelErrorBoundary title="Pannello interrotto" retryLabel="Riprova"><Boom /></PanelErrorBoundary>
      </div>,
    );
    expect(screen.getByRole("alert").textContent).toContain("Pannello interrotto");
    expect(screen.getByRole("button", { name: "Riprova" })).toBeTruthy();
    expect(screen.getByText("resto interfaccia")).toBeTruthy();
    error.mockRestore();
  });
});
