import { render, screen } from "@testing-library/react";
import { LanguageProvider } from "../../contexts/LanguageContext";
import AppTopbar from "../../components/app/AppTopbar";

jest.mock("next/dynamic", () => () => () => null);
jest.mock("../../components/PersistenceBadge", () => () => null);

function topbar(backendOnline: boolean) {
  return render(
    <LanguageProvider>
      <AppTopbar title="Chat" group="" snapshotInfo={null} showLineageHint={false} onGoToLineage={() => {}}
        backendOnline={backendOnline} restarting={false} onRestart={() => {}} onInjectTestEvent={() => {}}
        debugMode={false} onToggleDebug={() => {}} onLogout={() => {}} onOpenMenu={() => {}} now={new Date(0)} />
    </LanguageProvider>,
  );
}

describe("topbar status", () => {
  it("shows the word online only when the backend answers", () => {
    topbar(true);
    expect(screen.getByRole("status").textContent).toBe("online");
  });
  it("does not claim online when it does not", () => {
    topbar(false);
    expect(screen.getByRole("status").textContent).toBe("offline");
  });
});
