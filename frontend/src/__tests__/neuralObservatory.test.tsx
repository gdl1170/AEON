import { cleanup, render, screen, waitFor } from "@testing-library/react";
import NeuralNetwork3D from "../../components/NeuralNetwork3D";
import { LanguageProvider } from "../../contexts/LanguageContext";
import { useAuthStore } from "../../stores/authStore";

jest.mock("@react-three/fiber", () => ({
  Canvas: () => <div data-testid="canvas" />,
  useFrame: () => undefined,
  useThree: () => ({}),
}));
jest.mock("@react-three/drei", () => ({ OrbitControls: () => null, Html: () => null }));

const NODE = { weight: 1, confidence: 0.5, activation_count: 0, age: 1, connections: 0, utility: 0.5 };
const NODES = ["a", "b", "c", "d", "e", "f"].map((id, index) => ({
  ...NODE, id, specialization: index < 4 ? "memory" : "self",
}));

describe("NeuralNetwork3D", () => {
  const mockFetch = jest.fn();
  const answers = (activation: string[]) => (url: string) => {
    const body = url.includes("/network/activation")
      ? { activation_path: activation.map((id) => ({ id })), answer_data: {} }
      : url.includes("/network/dynamics") ? null
      : url.endsWith("/api/v1/network") ? { nodes: NODES, edges: [] }
      : url.includes("/evolution")
        ? { system_state: { change_rate: 0.309 }, meta_network: { current_threshold: 0.15, recent_history: [] } }
        : url.includes("/concept/graph") ? { nodes: [], links: [] }
        : { neurons: [] };
    return Promise.resolve(new Response(JSON.stringify(body), { status: body === null ? 500 : 200 }));
  };
  const called = () => mockFetch.mock.calls.map((call) => String(call[0]));
  const show = () => render(<LanguageProvider><NeuralNetwork3D /></LanguageProvider>);

  beforeEach(async () => {
    mockFetch.mockReset();
    global.fetch = mockFetch as unknown as typeof fetch;
    // Outlive the client's short GET cache so each test sees its own answers.
    await new Promise((resolve) => setTimeout(resolve, 1600));
  });
  afterEach(cleanup);

  it("lists all nine types with real counts, zero included", async () => {
    useAuthStore.setState({ user: { username: "u", role: "user" } });
    mockFetch.mockImplementation(answers(["c", "a"]));
    show();
    const legend = await screen.findByTestId("observatory-legend");
    const rows = Array.from(legend.children).map((row) => row.textContent);
    expect(rows).toEqual([
      "Generale0", "Sé2", "Memoria4", "Concetto0", "Linguaggio0",
      "Attenzione0", "Motoria0", "Ragionamento0", "Simulazione0",
    ]);
  });

  it("shows the live C_h and threshold with the formula", async () => {
    useAuthStore.setState({ user: { username: "u", role: "user" } });
    mockFetch.mockImplementation(answers(["c", "a"]));
    show();
    await waitFor(() => expect(screen.getByText("0.309")).toBeTruthy());
    expect(screen.getByText("0.150")).toBeTruthy();
    expect(screen.getByText(/E·0.3 \+ D·0.2 \+ Stress·0.2/)).toBeTruthy();
    expect(screen.getByText(/Nessun cambiamento registrato/)).toBeTruthy();
  });

  it("a plain user never asks the refused concept route", async () => {
    useAuthStore.setState({ user: { username: "u", role: "user" } });
    mockFetch.mockImplementation(answers(["c", "a"]));
    show();
    await screen.findByTestId("observatory-legend");
    expect(called().some((url) => url.includes("/concept/graph"))).toBe(false);
  });

  it("a poweruser does ask it", async () => {
    useAuthStore.setState({ user: { username: "p", role: "poweruser" } });
    mockFetch.mockImplementation(answers(["c", "a"]));
    show();
    await screen.findByTestId("observatory-legend");
    expect(called().some((url) => url.includes("/concept/graph"))).toBe(true);
  });

  it("the engine's first-five fallback is declared as no activation", async () => {
    useAuthStore.setState({ user: { username: "u", role: "user" } });
    mockFetch.mockImplementation(answers(["a", "b", "c", "d", "e"]));
    show();
    await screen.findByText(/Nessuna attivazione reale/);
  });

  it("a real activation is not", async () => {
    useAuthStore.setState({ user: { username: "u", role: "user" } });
    mockFetch.mockImplementation(answers(["c", "a"]));
    show();
    await screen.findByTestId("observatory-legend");
    await waitFor(() => expect(screen.queryByText(/Nessuna attivazione reale/)).toBeNull());
  });
});
