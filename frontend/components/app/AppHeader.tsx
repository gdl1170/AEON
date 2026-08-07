import { useRef, useState, useEffect, Suspense } from "react";
import { createPortal } from "react-dom";
import dynamic from "next/dynamic";
import { useTheme } from "../ThemeProvider";
import { useLanguage } from "../../contexts/LanguageContext";
import { useAuthStore } from "../../stores/authStore";
import type { SnapshotInfo } from "../CognitiveBirthScreen";
import type { NavDef, NavGroupDef, Tab } from "../../config/navigation";

const AeonLogo = dynamic(() => import("../AeonLogo"), { ssr: false });
const AeonCognitiveStatusBar = dynamic(() => import("../AeonCognitiveStatusBar"), { ssr: false });
const ProcessingTicker = dynamic(() => import("../ProcessingTicker"), { ssr: false });
const ExternalSourcesCounter = dynamic(() => import("../ExternalSourcesCounter"), { ssr: false });

interface AppHeaderProps {
  aeonName: string;
  snapshotInfo: SnapshotInfo | null;
  showLineageHint: boolean;
  onGoToLineage: () => void;
  backendOnline: boolean;
  restarting: boolean;
  onRestart: () => void;
  onInjectTestEvent: () => void;
  debugMode: boolean;
  onToggleDebug: () => void;
  onLogoClick: () => void;
  onLogout: () => void;
  now: Date;
  navDefs: NavDef[];
  tab: Tab;
  onTabChange: (tab: Tab) => void;
}

export default function AppHeader({
  aeonName,
  snapshotInfo,
  showLineageHint,
  onGoToLineage,
  backendOnline,
  restarting,
  onRestart,
  onInjectTestEvent,
  debugMode,
  onToggleDebug,
  onLogoClick,
  onLogout,
  now,
  navDefs,
  tab,
  onTabChange,
}: AppHeaderProps) {
  const { theme, toggle } = useTheme();
  const { t, locale, toggleLocale } = useLanguage();
  const user = useAuthStore((s) => s.user);
  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const [groupPos, setGroupPos] = useState<{ top: number; left: number } | null>(null);
  const navRef = useRef<HTMLElement>(null);

  const toggleGroup = (label: string, el: HTMLElement) => {
    if (openGroup === label) {
      setOpenGroup(null);
      setGroupPos(null);
    } else {
      const rect = el.getBoundingClientRect();
      setGroupPos({ top: rect.bottom + 4, left: rect.left });
      setOpenGroup(label);
    }
  };

  useEffect(() => {
    if (!openGroup) return;
    const handleClick = (e: MouseEvent) => {
      if (navRef.current && !navRef.current.contains(e.target as Node)) {
        setOpenGroup(null);
        setGroupPos(null);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [openGroup]);

  const openGroupDef = navDefs.find((d) => d.type === "group" && d.label === openGroup) as NavGroupDef | undefined;

  return (
    <header className="glass border-b border-white/5 px-6 py-2 shrink-0">
      <div className="w-full px-4 flex flex-col gap-2">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <button onClick={onLogoClick} className="p-0 border-0 bg-transparent cursor-pointer">
              <Suspense fallback={<div className="w-8 h-8" />}><AeonLogo /></Suspense>
            </button>
            <div>
              <h1 className="text-sm font-semibold text-white">{aeonName || t.header.title}</h1>
              <p className="text-[10px] text-gray-500">{t.header.subtitle}</p>
            </div>
          </div>
          <div className="flex flex-col items-end gap-1">
            <div className="flex items-center gap-1.5">
              <Suspense fallback={null}><AeonCognitiveStatusBar /></Suspense>
              {snapshotInfo && (
                <button className="px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap text-white" style={{ backgroundColor: snapshotInfo.color }}>
                  {snapshotInfo.category} · {(snapshotInfo.fitness * 100).toFixed(0)}%
                </button>
              )}
              {showLineageHint && (
                <button
                  onClick={onGoToLineage}
                  className="px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap bg-purple-600/80 hover:bg-purple-500 text-white border border-purple-400/30 animate-pulse transition-all"
                >
                  View Timeline →
                </button>
              )}
              <button
                onClick={() => { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); }}
                className="px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all"
              >
                {typeof document !== "undefined" && document.fullscreenElement ? "✕" : "⛶"}
              </button>
              <Suspense fallback={null}><ExternalSourcesCounter /></Suspense>
              <button
                onClick={onRestart}
                disabled={restarting}
                className="flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all disabled:opacity-40"
                title={t.header.restart}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${backendOnline ? "bg-green-500" : "bg-red-500"}`} />
                {restarting ? t.header.restarting : t.header.restartBtn}
              </button>
              <button
                onClick={onInjectTestEvent}
                className="flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-primary/30 hover:text-primary transition-all"
                title="Inject Test Event"
              >
                +evt
              </button>
              <button
                onClick={onToggleDebug}
                className={`flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono border transition-all ${
                  debugMode
                    ? "border-yellow-500/50 text-yellow-400 bg-yellow-500/10"
                    : "border-white/10 text-gray-500 hover:border-white/20 hover:text-gray-300"
                }`}
                title="Debug Mode (Alt+Shift+D)"
              >
                {debugMode ? "DEBUG" : "debug"}
              </button>
              <button
                onClick={toggleLocale}
                className="flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all"
                title={locale === "it" ? "Switch to English" : "Passa all'italiano"}
              >
                {locale === "it" ? "EN" : "IT"}
              </button>
              <button
                onClick={toggle}
                className="flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all"
                title={t.header.theme.replace("{mode}", theme === "dark" ? t.header.light : t.header.dark)}
              >
                {theme === "dark" ? "\u2600" : "\u263E"}
              </button>
              <span className="text-[10px] text-gray-500 font-mono ml-1">{user?.username}</span>
              <button
                onClick={onLogout}
                className="px-2 py-1 rounded text-[10px] font-mono text-red-400 border border-red-400/20 hover:border-red-400/40 hover:text-red-300 transition-all"
                title="Logout"
              >
                logout
              </button>
            </div>
            <span className="text-[10px] text-gray-600 font-mono" suppressHydrationWarning>{now.toLocaleDateString()} · {now.toLocaleTimeString()}</span>
          </div>
        </div>
        <Suspense fallback={null}><ProcessingTicker /></Suspense>
        <nav ref={navRef} className="flex flex-wrap gap-1.5 items-center">
          {navDefs.map((def) =>
            def.type === "standalone" ? (
              <button
                key={def.key}
                onClick={() => onTabChange(def.key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                  tab === def.key
                    ? "bg-primary/20 text-primary border border-primary/30"
                    : "text-gray-500 border border-transparent hover:border-white/10 hover:text-gray-300"
                }`}
              >
                {def.label}
              </button>
            ) : (
              <div key={def.label} className="relative">
                <button
                  onClick={(e) => toggleGroup(def.label, e.currentTarget)}
                  className={`flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                    def.items.some(i => i.key === tab)
                      ? "bg-primary/20 text-primary border border-primary/30"
                      : "text-gray-500 border border-transparent hover:border-white/10 hover:text-gray-300"
                  }`}
                >
                  {def.label}
                  <svg className={`w-3 h-3 transition-transform ${openGroup === def.label ? "rotate-180" : ""}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 9l6 6 6-6"/></svg>
                </button>
              </div>
            )
          )}
        </nav>
      </div>

      {openGroup && groupPos && openGroupDef && typeof document !== "undefined" && createPortal(
        <div
          style={{ position: "fixed", top: groupPos.top, left: groupPos.left, zIndex: 99999 }}
          className="flex flex-col gap-0.5 p-1.5 bg-gray-900 border border-white/10 rounded-lg shadow-xl min-w-[140px]"
        >
          {openGroupDef.items.map(item => (
            <button
              key={item.key}
              onMouseDown={(e) => { e.stopPropagation(); }}
              onClick={() => { onTabChange(item.key); setOpenGroup(null); setGroupPos(null); }}
              className={`px-3 py-1.5 rounded-md text-xs font-medium text-left whitespace-nowrap transition-colors ${
                tab === item.key
                  ? "bg-primary/20 text-primary"
                  : "text-gray-400 hover:text-gray-200 hover:bg-white/5"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>,
        document.body
      )}
    </header>
  );
}
