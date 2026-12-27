import { useEffect, useMemo, useState } from "react";
import { useLanguage } from "../../contexts/LanguageContext";
import type { NavDef, NavGroupDef, Tab } from "../../config/navigation";
import AeonLogo from "../AeonLogo";
import NavIcon, { Glyph } from "./NavIcon";

interface AppSidebarProps {
  aeonName: string;
  navDefs: NavDef[];
  tab: Tab;
  onTabChange: (tab: Tab) => void;
  onLogoClick: () => void;
  onOpenSearch: () => void;
  collapsed: boolean;
  onToggleCollapsed: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function groupGlyph(def: NavGroupDef): string {
  const first = def.items[0]?.key;
  const byTab: Partial<Record<Tab, string>> = {
    cognitive: "brain", evolution: "scope", learning: "book", thinking: "spark", sysmonitor: "gear", howto: "help",
  };
  return (first && byTab[first]) || "layers";
}

export default function AppSidebar({
  aeonName, navDefs, tab, onTabChange, onLogoClick, onOpenSearch,
  collapsed, onToggleCollapsed, mobileOpen, onCloseMobile,
}: AppSidebarProps) {
  const { t } = useLanguage();
  const activeGroup = useMemo(
    () => (navDefs.find((d) => d.type === "group" && d.items.length > 1 && d.items.some((i) => i.key === tab)) as NavGroupDef | undefined)?.label ?? null,
    [navDefs, tab],
  );
  const [openGroup, setOpenGroup] = useState<string | null>(activeGroup);

  useEffect(() => {
    if (activeGroup) setOpenGroup(activeGroup);
  }, [activeGroup]);

  const select = (key: Tab) => {
    onTabChange(key);
    onCloseMobile();
  };

  const toggleGroup = (label: string) => {
    if (collapsed) onToggleCollapsed();
    setOpenGroup((current) => (current === label && !collapsed ? null : label));
  };

  const narrow = collapsed && !mobileOpen;

  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-40 bg-black/50 md:hidden" onClick={onCloseMobile} aria-hidden="true" />}
      <aside
        className={`shell-rail fixed md:static inset-y-0 left-0 z-50 flex flex-col shrink-0 transition-[width,transform] duration-200 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        } ${narrow ? "md:w-[68px] w-64" : "w-64"}`}
      >
        <div className="flex items-center gap-2.5 px-4 h-14 shrink-0">
          <button onClick={onLogoClick} className="flex items-center gap-2.5 min-w-0" aria-label={t.landing.title}>
            <AeonLogo />
            {!narrow && <span className="text-[15px] font-semibold tracking-tight text-white truncate">{aeonName || t.header.title}</span>}
          </button>
        </div>

        <div className="px-3 pb-2 shrink-0">
          <button onClick={onOpenSearch} className="tool-button w-full !justify-start" title={t.shell.search}>
            <Glyph name="scope" size={14} />
            {!narrow && (
              <>
                <span className="flex-1 text-left">{t.shell.search}</span>
                <kbd className="text-2xs font-mono text-gray-500">⌘K</kbd>
              </>
            )}
          </button>
        </div>

        <nav aria-label={t.shell.search} className="flex-1 min-h-0 overflow-y-auto px-3 py-1 space-y-0.5">
          {navDefs.map((def) => {
            if (def.type === "standalone" || def.items.length === 1) {
              const key = def.type === "standalone" ? def.key : def.items[0].key;
              return (
                <button key={def.label} onClick={() => select(key)} className="shell-item" aria-current={tab === key ? "page" : undefined} title={def.label}>
                  <NavIcon tab={key} />
                  {!narrow && <span className="truncate">{def.label}</span>}
                </button>
              );
            }
            const open = openGroup === def.label && !narrow;
            const holdsActive = def.items.some((i) => i.key === tab);
            return (
              <div key={def.label}>
                <button
                  onClick={() => toggleGroup(def.label)}
                  className={`shell-item ${holdsActive ? "!text-white" : ""}`}
                  aria-expanded={open}
                  title={def.label}
                >
                  <Glyph name={groupGlyph(def)} />
                  {!narrow && <span className="flex-1 text-left truncate">{def.label}</span>}
                  {!narrow && (
                    <svg className={`w-3 h-3 transition-transform ${open ? "rotate-90" : ""}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
                      <path d="M9 6l6 6-6 6" />
                    </svg>
                  )}
                </button>
                {open && (
                  <div className="ml-[17px] pl-2.5 border-l border-white/10 my-0.5 space-y-0.5">
                    {def.items.map((item) => (
                      <button key={item.key} onClick={() => select(item.key)} className="shell-item !py-1.5 !text-[12.5px]" aria-current={tab === item.key ? "page" : undefined}>
                        <span className="truncate">{item.label}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        <div className="flex items-center justify-between gap-2 px-4 py-3 border-t border-white/5 shrink-0">
          {!narrow && (
            <div className="min-w-0">
              <div className="text-2xs text-gray-400 truncate">{t.footer.version}</div>
              <div className="text-2xs text-gray-600 truncate">{t.footer.tagline}</div>
            </div>
          )}
          <button
            onClick={onToggleCollapsed}
            className="tool-button !border-transparent hidden md:inline-flex"
            aria-label={collapsed ? t.shell.expand : t.shell.collapse}
            title={collapsed ? t.shell.expand : t.shell.collapse}
          >
            <svg className={`w-4 h-4 transition-transform ${collapsed ? "rotate-180" : ""}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M15 6l-6 6 6 6" />
            </svg>
          </button>
        </div>
      </aside>
    </>
  );
}
