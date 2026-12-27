import { useState, useEffect, useCallback, Suspense, useRef, useMemo } from "react";
import { useRouter } from "next/router";
import dynamic from "next/dynamic";
import { useAuthStore } from "../stores/authStore";
import { useLanguage } from "../contexts/LanguageContext";
import { useAeonCognitiveState, useInjectTestEvent } from "../hooks/useAeonCognitiveState";
import AppSidebar from "../components/app/AppSidebar";
import AppTopbar from "../components/app/AppTopbar";
import CommandPalette from "../components/app/CommandPalette";
import TabContent from "../components/app/TabContent";
import { LoadingFallback } from "../components/app/LoadingFallback";
import { buildPoweruserNav, buildUserNav, getNavTabKeys, type Tab } from "../config/navigation";

const CognitiveBirthScreen = dynamic(() => import("../components/CognitiveBirthScreen"), { ssr: false });
const AeonNamePicker = dynamic(() => import("../components/AeonNamePicker"), { ssr: false });
const DebugOverlay = dynamic(() => import("../components/DebugOverlay"), { ssr: false });

import type { SnapshotInfo } from "../components/CognitiveBirthScreen";
import { authedFetch, FORBIDDEN_EVENT } from "../lib/api";
import { visibleInterval } from "../lib/polling";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export default function Home() {
  const router = useRouter();
  const { user, checkAuth } = useAuthStore();
  const { t } = useLanguage();
  const [tab, setTab] = useState<Tab>("aeon");
  const [backendOnline, setBackendOnline] = useState(true);
  const [restarting, setRestarting] = useState(false);
  const [page, setPage] = useState<"logo" | "picker" | "naming" | "app">("logo");
  const [snapshotInfo, setSnapshotInfo] = useState<SnapshotInfo | null>(null);
  const [pendingBirthInfo, setPendingBirthInfo] = useState<{ category: string; snapshotName: string } | null>(null);
  const [aeonName, setAeonName] = useState<string>(() => {
    if (typeof window !== "undefined") return localStorage.getItem("aeon_name") || "";
    return "";
  });
  const [showLineageHint, setShowLineageHint] = useState(false);
  const [now, setNow] = useState(new Date());
  const [authChecked, setAuthChecked] = useState(false);
  const { debugMode, toggleDebug } = useAeonCognitiveState();
  const injectTestEvent = useInjectTestEvent();
  const authCheckRef = useRef(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    const show = () => setForbidden(true);
    window.addEventListener(FORBIDDEN_EVENT, show);
    return () => window.removeEventListener(FORBIDDEN_EVENT, show);
  }, []);

  useEffect(() => setForbidden(false), [tab]);

  useEffect(() => {
    try {
      setSidebarCollapsed(localStorage.getItem("aeon_sidebar") === "collapsed");
    } catch { /* the default layout applies */ }
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const toggleSidebar = () => {
    setSidebarCollapsed((collapsed) => {
      try {
        localStorage.setItem("aeon_sidebar", collapsed ? "expanded" : "collapsed");
      } catch { /* the choice lasts for this session */ }
      return !collapsed;
    });
  };

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (authCheckRef.current) return;
    authCheckRef.current = true;
    checkAuth().finally(() => setAuthChecked(true));
  }, [checkAuth]);

  const enterApp = (info?: { category: string; snapshotName: string }) => {
    if (info && info.category !== 'Continue' && !aeonName) {
      setPendingBirthInfo(info);
      setPage("naming");
      return;
    }
    if (!aeonName && info) {
      const fallback = info.snapshotName || 'AEON';
      setAeonName(fallback);
      localStorage.setItem("aeon_name", fallback);
    }
    setPendingBirthInfo(null);
    setTab("aeon");
    setPage("app");
    setShowLineageHint(true);
    setTimeout(() => setShowLineageHint(false), 8000);
  };

  const handleNameConfirm = (name: string) => {
    setAeonName(name);
    localStorage.setItem("aeon_name", name);
    setPendingBirthInfo(null);
    setTab("aeon");
    setPage("app");
    setShowLineageHint(true);
    setTimeout(() => setShowLineageHint(false), 8000);
  };

  const goToLineage = () => {
    setTab("lineage");
    setShowLineageHint(false);
  };

  const goToLogin = () => {
    const hasSession = useAuthStore.getState().user != null;
    if (hasSession) {
      setPage("picker");
    } else {
      router.push("/login");
    }
  };

  const goToPicker = () => {
    setPage("picker");
  };

  const checkHealth = useCallback(async () => {
    try {
      const ctrl = new AbortController();
      setTimeout(() => ctrl.abort(), 3000);
      const res = await authedFetch(`${API_BASE}/health`, { method: "GET", signal: ctrl.signal });
      setBackendOnline(res.ok);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    const interval = visibleInterval(checkHealth, 3000);
    return () => clearInterval(interval);
  }, [checkHealth]);

  const isPoweruser = user?.role === "poweruser";
  const navDefs = isPoweruser ? buildPoweruserNav(t) : buildUserNav(t);

  const userAllowedKeys = useMemo(() => new Set(getNavTabKeys(buildUserNav(t))), [t]);

  useEffect(() => {
    if (authChecked && !isPoweruser) {
      if (!userAllowedKeys.has(tab)) {
        setTab("aeon");
      }
    }
  }, [authChecked, isPoweruser, tab, userAllowedKeys]);

  const restartBackend = async () => {
    setRestarting(true);
    try {
      const ctrl = new AbortController();
      setTimeout(() => ctrl.abort(), 5000);
      const res = await authedFetch(`${API_BASE}/api/v1/reset?confirm=true`, { method: "POST", signal: ctrl.signal });
      if (res.ok) {
        setTimeout(checkHealth, 1000);
      }
    } catch {
      const cmd = "cd backend && nohup venv/bin/uvicorn main:app --port 8000 &";
      alert(`Backend unreachable. Run:\n\n${cmd}`);
    } finally {
      setRestarting(false);
    }
  };

  const logoutToLogo = () => {
    useAuthStore.getState().logout();
    setPage("logo");
  };

  const logoutToLogin = () => {
    useAuthStore.getState().logout();
    router.push("/login");
  };

  const renderLogoPage = () => (
    <button
      type="button"
      onClick={goToLogin}
      className="aeon-backdrop w-full h-screen flex flex-col items-center justify-center gap-4 px-6 text-center animate-[fadeIn_0.8s_ease-out]"
    >
      <svg width="360" height="360" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" className="hover:scale-110 transition-transform duration-500 animate-[pulse_3s_ease-in-out_infinite]">
          <defs>
            <linearGradient id="lg-splash" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#c084fc" />
              <stop offset="100%" stopColor="#fb7185" />
            </linearGradient>
            <filter id="gs-splash" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="0.5" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          <path d="M14 26 L20 10 L26 26" stroke="url(#lg-splash)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" fill="none" opacity="0.8" filter="url(#gs-splash)" />
        </svg>
      <span className="block text-7xl font-bold text-white tracking-wide">AEON</span>
      <span className="block text-sm sm:text-base text-gray-400 tracking-[0.18em] uppercase">{t.landing.subtitle}</span>
      <span className="block mt-6 px-5 py-2 rounded-full border border-white/10 text-xs text-gray-400 hover:text-white hover:border-white/25 transition-colors">{t.shell.enter}</span>
    </button>
  );

  const navEntry = navDefs
    .flatMap((d) => (d.type === "group" ? d.items.map((i) => ({ key: i.key, label: i.label, group: d.items.length > 1 ? d.label : "" })) : [{ key: d.key, label: d.label, group: "" }]))
    .find((e) => e.key === tab);
  const fullBleed = tab === "aeon" || tab === "network3d" || tab === "graphics";

  return (
    <>
      {page === "logo" && renderLogoPage()}
      {page === "picker" && (
        <Suspense fallback={<LoadingFallback />}>
          <CognitiveBirthScreen onEnter={enterApp} onSnapshotSelected={setSnapshotInfo} />
        </Suspense>
      )}
      {page === "naming" && pendingBirthInfo && (
        <AeonNamePicker
          category={pendingBirthInfo.category}
          snapshotName={pendingBirthInfo.snapshotName}
          onConfirm={handleNameConfirm}
        />
      )}
      {page === "app" && (
        <div className="aeon-backdrop h-screen flex overflow-hidden animate-[fadeIn_0.4s_ease-out]">
          <AppSidebar
            aeonName={aeonName}
            navDefs={navDefs}
            tab={tab}
            onTabChange={setTab}
            onLogoClick={logoutToLogo}
            onOpenSearch={() => setPaletteOpen(true)}
            collapsed={sidebarCollapsed}
            onToggleCollapsed={toggleSidebar}
            mobileOpen={mobileNavOpen}
            onCloseMobile={() => setMobileNavOpen(false)}
          />
          <div className="flex-1 min-w-0 flex flex-col">
            <AppTopbar
              title={tab === "aeon" ? t.aeon.title : navEntry?.label ?? ""}
              group={navEntry?.group ?? ""}
              snapshotInfo={snapshotInfo}
              showLineageHint={showLineageHint}
              onGoToLineage={goToLineage}
              backendOnline={backendOnline}
              restarting={restarting}
              onRestart={restartBackend}
              onInjectTestEvent={injectTestEvent}
              debugMode={debugMode}
              onToggleDebug={toggleDebug}
              onLogout={logoutToLogin}
              onOpenMenu={() => setMobileNavOpen(true)}
              now={now}
            />
            {forbidden && (
              <div role="status" className="flex items-center justify-between gap-3 px-4 py-2 border-b border-amber-300/30 bg-amber-400/10 text-xs text-amber-300">
                <span>{t.shell.forbidden}</span>
                <button onClick={() => setForbidden(false)} className="shrink-0 underline">{t.shell.dismiss}</button>
              </div>
            )}
            <main className={`flex-1 min-h-0 relative ${fullBleed ? "overflow-hidden" : "overflow-y-auto"}`}>
              <TabContent tab={tab} aeonName={aeonName || undefined} />
            </main>
          </div>
          {paletteOpen && (
            <CommandPalette
              navDefs={navDefs}
              onSelect={(key) => { setTab(key); setPaletteOpen(false); }}
              onClose={() => setPaletteOpen(false)}
            />
          )}
          <Suspense fallback={null}><DebugOverlay /></Suspense>
        </div>
      )}
    </>
  );
}
