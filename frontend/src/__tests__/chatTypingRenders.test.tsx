// Typing in the chat composer must not re-render the message history.
//
// Measured 2026-11-07 in the browser with 80 stored messages: every key cost
// about 24 ms of synchronous React work, because the textarea state lived in the
// component that rendered every answer through ReactMarkdown. Messages are now a
// memoised component, so a key press re-renders the composer only.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { LanguageProvider } from "../../contexts/LanguageContext";
import AeonInterface from "../../components/AeonInterface";

const markdownRenders = { count: 0 };

jest.mock("react-markdown", () => ({
  __esModule: true,
  default: ({ children }: { children: string }) => {
    markdownRenders.count += 1;
    return <div>{children}</div>;
  },
}));

function storedChat(answers: number) {
  const messages = [];
  for (let i = 0; i < answers; i++) {
    messages.push({ role: "user", content: `domanda ${i}`, timestamp: 1000 + i, questionHash: `h${i}` });
    messages.push({ role: "assistant", content: `**risposta** ${i}`, timestamp: 2000 + i, questionHash: `h${i}`,
      responseMode: "domain_knowledge", confidence: 0.5 });
  }
  return JSON.stringify({ messages, mode: "conversation" });
}

beforeAll(() => {
  (global as any).EventSource = class { close() {} };
  Element.prototype.scrollIntoView = jest.fn();
  global.fetch = jest.fn(() => Promise.resolve(new Response("{}"))) as unknown as typeof fetch;
});

beforeEach(() => {
  window.localStorage.clear();
  window.localStorage.setItem("aeon_locale", "it");
  window.localStorage.setItem("aeon_chat_state", storedChat(20));
  markdownRenders.count = 0;
});

it("renders every stored answer", async () => {
  await act(async () => { render(<LanguageProvider><AeonInterface /></LanguageProvider>); });
  expect(screen.getByText("domanda 19")).toBeInTheDocument();
  expect(markdownRenders.count).toBeGreaterThanOrEqual(20);
});

it("typing does not re-render any stored answer", async () => {
  await act(async () => { render(<LanguageProvider><AeonInterface /></LanguageProvider>); });
  const before = markdownRenders.count;
  const box = screen.getByRole("textbox");
  for (const value of ["c", "ci", "cia", "ciao", "ciao a", "ciao a tutti"]) {
    fireEvent.change(box, { target: { value } });
  }
  expect((box as HTMLTextAreaElement).value).toBe("ciao a tutti");
  expect(markdownRenders.count).toBe(before);
});
