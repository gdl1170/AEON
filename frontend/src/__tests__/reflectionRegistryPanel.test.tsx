import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import ReflectionRegistryPanel from "../../components/graphics/ReflectionRegistryPanel";
import { LanguageProvider } from "../../contexts/LanguageContext";
import { useAuthStore } from "../../stores/authStore";

const REGISTRY = {
  enabled: false,
  entry_count: 3,
  entries: [
    { id: "r1", gate: "declare_conflict", remedy_status: "declared", provenance: "x" },
    { id: "r2", gate: "subject_not_in_graph", remedy_status: "declared", provenance: "y" },
    { id: "r3", gate: "reflective_cycle_open", remedy_status: "declared", provenance: "z" },
  ],
  counters: { declared_remedies: { declare_conflict: 0, subject_not_in_graph: 17, reflective_cycle_open: 1 }, executed_remedies: 0 },
  digest: "d",
  persisted: false,
  matches_live: false,
  persisted_at: null,
  durable: false,
  persistence_policy: "read_only",
};

describe("ReflectionRegistryPanel", () => {
  const mockFetch = jest.fn();
  const json = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status }));

  beforeEach(() => {
    mockFetch.mockReset();
    global.fetch = mockFetch as unknown as typeof fetch;
    useAuthStore.setState({ user: { username: "p", role: "poweruser" } });
  });
  afterEach(cleanup);

  const show = () => render(<LanguageProvider><ReflectionRegistryPanel /></LanguageProvider>);

  // First: the client caches a successful GET briefly, a failure is not cached.
  it("states the registry is unavailable rather than showing zeros", async () => {
    mockFetch.mockImplementation(() => json({}, 500));
    show();
    await screen.findByText("Registro non disponibile.");
  });

  it("shows real counts, says nothing executed and that nothing is on disk", async () => {
    mockFetch.mockImplementation(() => json(REGISTRY));
    show();
    await screen.findByText("Ciclo riflessivo");
    expect(screen.getByText("17")).toBeTruthy();
    expect(screen.getByText("non salvato")).toBeTruthy();
    expect(screen.getByText("disattivo")).toBeTruthy();
    expect(screen.getByText("read_only")).toBeTruthy();
  });

  it("tells the truth when the write is refused", async () => {
    mockFetch.mockImplementation((_: string, init?: RequestInit) =>
      init?.method === "POST"
        ? json({ ...REGISTRY, written: false, reason: "launch_read_only", refusals_for_reason: 2 })
        : json(REGISTRY));
    show();
    const button = await screen.findByText("Salva registro");
    await act(async () => { fireEvent.click(button); });
    await waitFor(() => expect(screen.getByText(/launch_read_only.*2/)).toBeTruthy());
    expect(screen.getByText("non salvato")).toBeTruthy();
  });

  it("does not offer the write to a plain user", async () => {
    useAuthStore.setState({ user: { username: "u", role: "user" } });
    mockFetch.mockImplementation(() => json(REGISTRY));
    show();
    await screen.findByText("Ciclo riflessivo");
    expect(screen.queryByText("Salva registro")).toBeNull();
  });
});
