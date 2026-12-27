// The Observatory must show what was measured, and say "non misurato" for
// what was not.
//
// Measured 2026-11-14 on the live runtime: "Prediction Accuracy -489614%"
// (1 - a running SUM of errors), seven fitness bars at 0 (keys the backend
// never sent, rendered through `|| 0`), "NaN%" in the simulation panel, and
// six "understanding levels" that were one number minus 0.1 ... 0.5.
import React from "react";
import { render, screen } from "@testing-library/react";
import "@testing-library/jest-dom";

import CognitiveDashboard, { percent, NOT_MEASURED } from "../../components/observatory/CognitiveDashboard";
import UnderstandingMap from "../../components/observatory/UnderstandingMap";

const state = {
  knowledge: { objects: 743, validated: 510, relations: 479, domains: ["concept"] },
  belief: { total: 2000, supported: 347, uncertain: 1, rejected: 1652 },
  understanding: { average_level: 0.5066, gaps: 4 },
  answers: { total: 60, questions: 62, accuracy: 0.23 },
  simulation: { total: 7, accuracy: null },
  metacognition: { known_unknowns: 4, confidence_calibration: 0.497 },
  evolution: { learning_events: 50, growth_index: 0 },
};

const fitness = {
  knowledge_quality: 0.6864,
  belief_accuracy: 0.1736,
  understanding_depth: 0.5066,
  prediction_accuracy: 0.23,
  adaptation_rate: null,
  identity_stability: 0.99,
  learning_efficiency: 0.1143,
  overall: 0.4552,
  definitions: { overall: "mean of the measured components above" },
};

describe("percent", () => {
  it("formats a measured rate", () => {
    expect(percent(0.6864)).toBe("69%");
    expect(percent(0.4552, 1)).toBe("45.5%");
    expect(percent(0)).toBe("0%");
  });
  it("never turns an unmeasured value into a number", () => {
    expect(percent(null)).toBe(NOT_MEASURED);
    expect(percent(undefined)).toBe(NOT_MEASURED);
    expect(percent(Number.NaN)).toBe(NOT_MEASURED);
  });
});

describe("CognitiveDashboard", () => {
  it("shows the measured values of each population", () => {
    render(<CognitiveDashboard state={state} fitness={fitness} onRefresh={() => {}} />);
    expect(screen.getByText("743")).toBeInTheDocument();
    expect(screen.getByText("510 verified")).toBeInTheDocument();
    expect(screen.getByText("347 supported")).toBeInTheDocument();
    expect(screen.getAllByText("Heuristic Answer Score")).toHaveLength(2);
    expect(screen.queryByText(/Answer Accuracy|Prediction Accuracy/)).toBeNull();
    // the answer accuracy card and the same quantity in the fitness block
    expect(screen.getAllByText("23%")).toHaveLength(2);
    expect(screen.getByText("60 answers · 7 simulations")).toBeInTheDocument();
    expect(screen.getByTestId("overall-fitness")).toHaveTextContent("45.5%");
  });

  it("marks an unmeasured fitness component instead of drawing a zero", () => {
    render(<CognitiveDashboard state={state} fitness={fitness} onRefresh={() => {}} />);
    const row = screen.getByText("Adaptation Rate").parentElement as HTMLElement;
    expect(row).toHaveTextContent("non misurato");
    expect(row).not.toHaveTextContent("0%");
  });

  it("renders no NaN and no negative percentage", () => {
    const empty = {
      ...state,
      understanding: { average_level: null, gaps: 0 },
      answers: { total: 0, questions: 0, accuracy: null },
      metacognition: { known_unknowns: 0, confidence_calibration: null },
    };
    const none = Object.fromEntries(
      Object.keys(fitness).filter((k) => k !== "definitions").map((k) => [k, null]));
    const { container } = render(
      <CognitiveDashboard state={empty} fitness={none} onRefresh={() => {}} />);
    expect(container.textContent).not.toMatch(/NaN/);
    expect(container.textContent).not.toMatch(/-\d/);
    expect(screen.getByTestId("overall-fitness")).toHaveTextContent(NOT_MEASURED);
  });
});

describe("UnderstandingMap", () => {
  it("draws the one measured level and declares the six levels unmeasured", () => {
    const { container } = render(<UnderstandingMap average={0.5066} gaps={4} baseUrl="" />);
    expect(container.textContent).toContain("51%");
    expect(screen.getByTestId("understanding-gaps")).toHaveTextContent("4");
    const levels = screen.getAllByTestId("understanding-level");
    expect(levels).toHaveLength(6);
    for (const level of levels) expect(level).toHaveTextContent("non misurato");
    // the invented ladder (51% - 10, - 20, ...) is gone
    for (const fake of ["41%", "31%", "21%", "11%"]) {
      expect(container.textContent).not.toContain(fake);
    }
    expect(container.textContent?.match(/\d+%/g)).toEqual(["51%"]);
  });

  it("says so when nothing was measured", () => {
    render(<UnderstandingMap average={null} gaps={null} baseUrl="" />);
    expect(screen.getByTestId("understanding-not-measured")).toBeInTheDocument();
  });
});
