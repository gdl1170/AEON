import { compute3DLayout } from "../../components/NeuralNetwork3D";

jest.mock("@react-three/fiber", () => ({ Canvas: () => null, useFrame: () => undefined, useThree: () => ({}) }));
jest.mock("@react-three/drei", () => ({ OrbitControls: () => null, Html: () => null }));

const node = (i: number) => ({
  id: `n${i}`, weight: 0.5, confidence: 0.5, activation_count: 0, age: 1, connections: 0,
  utility: 0.5, specialization: i < 36 ? "memory" : "concept",
});
const graph = (n: number) => ({ nodes: Array.from({ length: n }, (_, i) => node(i)), edges: [] });

// With 3,163 neurons the pairwise layout ran for seconds on every refresh.
it("lays out the full graph at once and inside the camera view", () => {
  const started = performance.now();
  const [positions] = compute3DLayout(graph(3163) as never);
  expect(performance.now() - started).toBeLessThan(500);
  for (const [x, y, z] of Array.from(positions.values())) {
    expect(Math.hypot(x, y, z)).toBeLessThan(13);
  }
  expect(new Set(Array.from(positions.values()).map(String)).size).toBe(3163);
});

it("a refresh keeps every known neuron where it was and places the newborn", () => {
  for (const size of [40, 900]) {
    const [first] = compute3DLayout(graph(size) as never);
    const [second] = compute3DLayout(graph(size + 1) as never, first);
    first.forEach((pos, id) => expect(second.get(id)).toEqual(pos));
    expect(second.get(`n${size}`)).toBeDefined();
  }
});
