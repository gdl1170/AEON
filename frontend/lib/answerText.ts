// Concept ids are "concept_" plus a hex or numeric suffix. Names such as
// concept_learning_engine are not ids and must stay readable.
const CONCEPT_ID = /\bconcept_[a-f0-9]{6,}\b/gi;

export function cleanAnswerContent(text: string): string {
  if (!text) return text;
  return text
    .split("\n")
    .map((line) => (line.trimStart().startsWith("New pattern from:") ? "" : line))
    .filter((line) => line.trim().length > 0 || line === "")
    .join("\n")
    .replace(CONCEPT_ID, "…")
    .trim();
}

/**
 * Prepares an answer for the Markdown renderer. Reports are line oriented, so a
 * "•" line becomes a list item and a single line break stays a line break;
 * fenced code is left exactly as written.
 */
export function answerToMarkdown(text: string): string {
  if (!text) return text;
  let fenced = false;
  return text
    .split("\n")
    .map((line) => {
      if (line.trimStart().startsWith("```")) {
        fenced = !fenced;
        return line;
      }
      if (fenced) return line;
      const bullet = line.replace(/^(\s*)•\s+/, "$1- ");
      return bullet === line && line.trim() ? `${line}  ` : bullet;
    })
    .join("\n");
}
