import { useState, useEffect, useCallback, Suspense, useRef, useMemo } from "react";
import { useRouter } from "next/router";
import dynamic from "next/dynamic";
import { useAuthStore } from "../stores/authStore";
import { useLanguage } from "../contexts/LanguageContext";
import { useAeonCognitiveState, useInjectTestEvent } from "../hooks/useAeonCognitiveState";
import AppHeader from "../components/app/AppHeader";
import TabContent from "../components/app/TabContent";
import { LoadingFallback } from "../components/app/LoadingFallback";
import { buildPoweruserNav, buildUserNav, getNavTabKeys, type Tab } from "../config/navigation";

const CognitiveBirthScreen = dynamic(() => import("../components/CognitiveBirthScreen"), { ssr: false });
const AeonNamePicker = dynamic(() => import("../components/AeonNamePicker"), { ssr: false });
const DebugOverlay = dynamic(() => import("../components/DebugOverlay"), { ssr: false });

import type { SnapshotInfo } from "../components/CognitiveBirthScreen";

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
      const res = await fetch(`${API_BASE}/health`, { method: "GET", signal: ctrl.signal });
      setBackendOnline(res.ok);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 3000);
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
      const res = await fetch(`${API_BASE}/api/v1/reset?confirm=true`, { method: "POST", signal: ctrl.signal });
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
    <div className="h-screen flex flex-col items-center justify-center bg-gradient-to-b from-gray-950 via-gray-900 to-gray-950 cursor-pointer animate-[fadeIn_1s_ease-in]" onClick={goToLogin}>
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
      <h1 className="text-7xl font-bold text-white mt-6 tracking-wide">AEON</h1>
      <p className="text-lg text-gray-500 mt-4 tracking-widest">Adaptive Evolutionary Ontological Network</p>
      <p className="text-xs text-gray-600 mt-8 tracking-widest animate-pulse">click to continue</p>
    </div>
  );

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
        <div className="h-screen flex flex-col overflow-hidden animate-[fadeIn_0.5s_ease-in]">
          <AppHeader
            aeonName={aeonName}
            snapshotInfo={snapshotInfo}
            showLineageHint={showLineageHint}
            onGoToLineage={goToLineage}
            backendOnline={backendOnline}
            restarting={restarting}
            onRestart={restartBackend}
            onInjectTestEvent={injectTestEvent}
            debugMode={debugMode}
            onToggleDebug={toggleDebug}
            onLogoClick={logoutToLogo}
            onLogout={logoutToLogin}
            now={now}
            navDefs={navDefs}
            tab={tab}
            onTabChange={setTab}
          />

          <main className={`flex-1 overflow-hidden ${tab === "network3d" || tab === "graphics" ? "" : "overflow-y-auto w-full relative"}`}>
            <TabContent tab={tab} aeonName={aeonName || undefined} />
          </main>
          <Suspense fallback={null}><DebugOverlay /></Suspense>

          <footer className="glass border-t border-white/5 px-6 py-2 shrink-0">
            <div className="w-full px-4 flex items-center justify-between text-[10px] text-gray-600">
              <span>{t.footer.version}</span>
              <span>{t.footer.tagline}</span>
            </div>
          </footer>
        </div>
      )}
    </>
  );
}
