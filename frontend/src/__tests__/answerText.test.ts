import { answerToMarkdown, cleanAnswerContent } from "../../lib/answerText";

describe("cleanAnswerContent", () => {
  it("keeps producer and module names readable", () => {
    const text = "[produttori: concept_learning_engine] concept_formation concept_history";
    expect(cleanAnswerContent(text)).toBe(text);
  });

  it("hides concept ids", () => {
    expect(cleanAnswerContent("nodo concept_a1b2c3 e concept_000123")).toBe("nodo … e …");
  });

  it("drops internal pattern lines", () => {
    expect(cleanAnswerContent("New pattern from: x\nrisposta")).toBe("risposta");
  });
});

describe("answerToMarkdown", () => {
  it("turns report bullets into list items", () => {
    expect(answerToMarkdown("• uno\n• due")).toBe("- uno\n- due");
  });

  it("keeps single line breaks", () => {
    expect(answerToMarkdown("Evidenze:\nCandidati: 0")).toBe("Evidenze:  \nCandidati: 0  ");
  });

  it("leaves fenced code untouched", () => {
    const code = "```\n• non è una lista\nx = 1\n```";
    expect(answerToMarkdown(code)).toBe(code);
  });
});
