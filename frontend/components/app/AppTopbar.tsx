import { Suspense, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { useTheme } from "../ThemeProvider";
import { useLanguage } from "../../contexts/LanguageContext";
import { useAuthStore } from "../../stores/authStore";
import type { SnapshotInfo } from "../CognitiveBirthScreen";
import PersistenceBadge from "../PersistenceBadge";
import { Glyph } from "./NavIcon";

const AeonCognitiveStatusBar = dynamic(() => import("../AeonCognitiveStatusBar"), { ssr: false });
const ProcessingTicker = dynamic(() => import("../ProcessingTicker"), { ssr: false });
const ExternalSourcesCounter = dynamic(() => import("../ExternalSourcesCounter"), { ssr: false });

interface AppTopbarProps {
  title: string;
  group: string;
  snapshotInfo: SnapshotInfo | null;
  showLineageHint: boolean;
  onGoToLineage: () => void;
  backendOnline: boolean;
  restarting: boolean;
  onRestart: () => void;
  onInjectTestEvent: () => void;
  debugMode: boolean;
  onToggleDebug: () => void;
  onLogout: () => void;
  onOpenMenu: () => void;
  now: Date;
}

export default function AppTopbar({
  title, group, snapshotInfo, showLineageHint, onGoToLineage, backendOnline, restarting, onRestart,
  onInjectTestEvent, debugMode, onToggleDebug, onLogout, onOpenMenu, now,
}: AppTopbarProps) {
  const { theme, toggle } = useTheme();
  const { t, locale, toggleLocale } = useLanguage();
  const user = useAuthStore((s) => s.user);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const isPoweruser = user?.role === "poweruser";

  useEffect(() => {
    if (!menuOpen) return;
    const close = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    };
    const onEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", onEscape);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", onEscape);
    };
  }, [menuOpen]);

  const menuItem = "w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] text-gray-300 hover:bg-white/5 hover:text-white transition-colors disabled:opacity-40";

  return (
    <header className="relative z-30 shrink-0 border-b border-white/5 bg-gray-950/40 backdrop-blur-md">
      <div className="flex items-center gap-3 h-14 px-4">
        <button onClick={onOpenMenu} className="tool-button md:hidden" aria-label={t.shell.menu}>
          <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
        </button>
        <div className="min-w-0 flex-1">
          {group && <div className="text-2xs text-gray-500 leading-tight truncate">{group}</div>}
          <h1 className="text-[15px] font-semibold tracking-tight text-white leading-tight truncate">{title}</h1>
        </div>

        <div className="flex items-center gap-2">
          {snapshotInfo && (
            <span className="hidden sm:inline-flex px-2.5 py-1 rounded-lg text-2xs font-medium whitespace-nowrap" style={{ backgroundColor: snapshotInfo.color, color: "#fff" }}>
              {snapshotInfo.category}{snapshotInfo.category === 'continuation' ? '' : ` · ${(snapshotInfo.fitness * 100).toFixed(0)}%`}
            </span>
          )}
          {showLineageHint && (
            <button onClick={onGoToLineage} className="hidden sm:inline-flex px-2.5 py-1 rounded-lg text-2xs font-medium whitespace-nowrap bg-primary/15 text-primary border border-primary/30 hover:bg-primary/25 transition-colors">
              {t.shell.timeline}
            </button>
          )}
          <PersistenceBadge />
          <span className="hidden lg:inline-flex"><Suspense fallback={null}><ExternalSourcesCounter /></Suspense></span>
          <span
            role="status"
            title={backendOnline ? t.shell.online : t.shell.offline}
            className={`inline-flex items-center gap-1.5 text-xs shrink-0 ${backendOnline ? "text-emerald-400" : "text-red-400"}`}
          >
            <span aria-hidden="true" className={`w-2 h-2 rounded-full ${backendOnline ? "bg-emerald-400" : "bg-red-500"}`} />
            <span className="sr-only sm:not-sr-only">{backendOnline ? t.shell.statusOnline : t.shell.statusOffline}</span>
          </span>

          <div className="relative" ref={menuRef}>
            <button onClick={() => setMenuOpen((v) => !v)} className="tool-button" aria-haspopup="menu" aria-expanded={menuOpen} aria-label={t.shell.tools} title={t.shell.tools}>
              <Glyph name="gear" />
              {debugMode && <span className="w-1.5 h-1.5 rounded-full bg-yellow-400" />}
            </button>
            {menuOpen && (
              <div role="menu" className="popover absolute right-0 top-full mt-2 w-64 p-1.5 z-[60]">
                <div className="px-2.5 py-2 border-b border-white/5 mb-1">
                  <div className="text-[13px] font-medium text-white truncate">{user?.username}</div>
                  <div className="text-2xs text-gray-500 font-mono" suppressHydrationWarning>{now.toLocaleDateString()} · {now.toLocaleTimeString()}</div>
                </div>
                <button role="menuitem" className={menuItem} onClick={toggle}>
                  <Glyph name="spark" />{t.shell.theme}: {theme === "dark" ? t.header.dark : t.header.light}
                </button>
                <button role="menuitem" className={menuItem} onClick={toggleLocale} title={t.shell.language}>
                  <Glyph name="globe" />{locale === "it" ? "Italiano → English" : "English → Italiano"}
                </button>
                <button
                  role="menuitem"
                  className={menuItem}
                  onClick={() => { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); }}
                >
                  <Glyph name="cube" />{t.shell.fullscreen}
                </button>
                <button role="menuitem" className={menuItem} onClick={onToggleDebug} title="Alt+Shift+D">
                  <Glyph name="chip" />{t.shell.debug}{debugMode ? " ✓" : ""}
                </button>
                <button role="menuitem" className={menuItem} onClick={onInjectTestEvent}>
                  <Glyph name="pulse" />{t.shell.injectEvent}
                </button>
                {isPoweruser && (
                  <button
                    role="menuitem"
                    className={menuItem}
                    disabled={restarting}
                    onClick={() => { if (window.confirm(t.shell.resetConfirm)) onRestart(); }}
                  >
                    <Glyph name="branch" />{restarting ? t.header.restarting : t.shell.resetState}
                  </button>
                )}
                <div className="border-t border-white/5 mt-1 pt-1">
                  <button role="menuitem" className={`${menuItem} !text-red-400 hover:!text-red-300`} onClick={onLogout}>
                    <Glyph name="person" />{t.shell.logout}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 pb-2">
        <Suspense fallback={null}><AeonCognitiveStatusBar /></Suspense>
        <div className="flex-1 min-w-[120px]"><Suspense fallback={null}><ProcessingTicker /></Suspense></div>
      </div>
    </header>
  );
}
