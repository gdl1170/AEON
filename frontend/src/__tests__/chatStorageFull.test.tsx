// The conversation is kept in the browser, where a site has about 5 million characters.
// When that space is full the answer must still appear, and the last messages must still be kept.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { LanguageProvider } from "../../contexts/LanguageContext";
import AeonInterface from "../../components/AeonInterface";

jest.mock("react-markdown", () => ({
  __esModule: true,
  default: ({ children }: { children: string }) => <div>{children}</div>,
}));

const KEY = "aeon_chat_state";
let limit = 0;
const realSetItem = Storage.prototype.setItem;

beforeAll(() => {
  (global as any).EventSource = class { close() {} };
  Element.prototype.scrollIntoView = jest.fn();
  global.fetch = jest.fn((url: string) => Promise.resolve(new Response(
    String(url).includes("/ask") ? JSON.stringify({ answer: "Una risposta nuova.", confidence: 0.5, response_mode: "domain_knowledge" }) : "{}",
  ))) as unknown as typeof fetch;
});

beforeEach(() => {
  window.localStorage.clear();
  realSetItem.call(window.localStorage, "aeon_locale", "it");
  Storage.prototype.setItem = function (key: string, value: string) {
    if (key === KEY && value.length > limit) throw new DOMException("exceeded the quota", "QuotaExceededError");
    realSetItem.call(this, key, value);
  };
});

afterEach(() => { Storage.prototype.setItem = realSetItem; });

// A saved conversation that leaves room for 50 more characters.
function fillTheBrowser(answers: number) {
  const messages = [];
  for (let i = 0; i < answers; i++) {
    messages.push({ role: "user", content: `domanda ${i}`, timestamp: 1000 + i, questionHash: `h${i}` });
    messages.push({ role: "assistant", content: `risposta ${i} ${"x".repeat(5_600)}`, timestamp: 2000 + i, questionHash: `h${i}` });
  }
  const saved = JSON.stringify({ messages, mode: "conversation" });
  limit = saved.length + 50;
  realSetItem.call(window.localStorage, KEY, saved);
}

async function askSomething() {
  await act(async () => { render(<LanguageProvider><AeonInterface /></LanguageProvider>); });
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "una domanda nuova" } });
  await act(async () => {
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter" });
    await new Promise((resolve) => setTimeout(resolve, 400));
  });
}

it("shows the answer when the browser has no room left", async () => {
  fillTheBrowser(10);
  await askSomething();
  expect(screen.getByText("Una risposta nuova.")).toBeInTheDocument();
});

it("keeps the last messages and lets the oldest go", async () => {
  fillTheBrowser(10);
  await askSomething();
  const kept = JSON.parse(window.localStorage.getItem(KEY) || "{}").messages.map((m: { content: string }) => m.content.slice(0, 20));
  expect(kept.at(-1)).toBe("Una risposta nuova.");
  expect(kept).toContain("una domanda nuova");
  expect(kept).not.toContain("domanda 0");
  expect(screen.getByText("domanda 0")).toBeInTheDocument();
});
