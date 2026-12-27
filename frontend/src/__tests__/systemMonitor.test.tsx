import { render, screen, waitFor } from "@testing-library/react";
import SystemMonitor from "../../components/SystemMonitor";

jest.mock("../../components/NetworkGraph", () => () => <div>network</div>);
jest.mock("../../components/TransparencyPanel", () => () => <div>transparency</div>);
jest.mock("../../lib/polling", () => ({ visibleInterval: () => 0 }));

const evolution = {
  system_state: { total_questions: 3, total_answers: 3, average_doubt: 0.385, average_confidence: 0.34, neuron_count: 263, connection_count: 1632 },
};
jest.mock("../../lib/api", () => ({
  api: (path: string) => Promise.resolve({
    ok: path === "/api/v1/evolution",
    json: () => Promise.resolve(path === "/api/v1/evolution" ? evolution : {}),
  }),
}));

describe("system monitor", () => {
  it("shows measured counters and no estimated values", async () => {
    render(<SystemMonitor />);
    await waitFor(() => expect(screen.getByText("3 / 3")).toBeTruthy());
    expect(screen.getByText("39%")).toBeTruthy();          // measured average doubt
    expect(screen.getByText("263")).toBeTruthy();          // neurons from the state
    // metrics that nothing measured are not invented
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });

  it("does not lay a fixed overlay over the whole app", () => {
    const { container } = render(<SystemMonitor />);
    expect(container.querySelector(".fixed")).toBeNull();
  });
});
