import { useEffect, useMemo, useRef, useState } from "react";
import { useLanguage } from "../../contexts/LanguageContext";
import type { NavDef, Tab } from "../../config/navigation";
import NavIcon from "./NavIcon";

interface Entry {
  key: Tab;
  label: string;
  group: string;
}

export function flattenNav(navDefs: NavDef[]): Entry[] {
  return navDefs.flatMap((def) =>
    def.type === "standalone"
      ? [{ key: def.key, label: def.label, group: "" }]
      : def.items.length === 1
        ? [{ key: def.items[0].key, label: def.label, group: "" }]
        : def.items.map((item) => ({ key: item.key, label: item.label, group: def.label })),
  );
}

export function filterEntries(entries: Entry[], query: string): Entry[] {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return entries;
  // exact name first, then names starting with the query, then the rest
  const rank = (e: Entry) => {
    const label = e.label.toLocaleLowerCase();
    return label === needle ? 0 : label.startsWith(needle) ? 1 : 2;
  };
  return entries
    .filter((e) => `${e.group} ${e.label}`.toLocaleLowerCase().includes(needle))
    .sort((a, b) => rank(a) - rank(b));
}

export default function CommandPalette({ navDefs, onSelect, onClose }: {
  navDefs: NavDef[];
  onSelect: (tab: Tab) => void;
  onClose: () => void;
}) {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
  const [cursor, setCursor] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const results = useMemo(() => filterEntries(flattenNav(navDefs), query), [navDefs, query]);

  useEffect(() => inputRef.current?.focus(), []);
  useEffect(() => setCursor(0), [query]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") onClose();
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setCursor((c) => Math.min(c + 1, results.length - 1));
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setCursor((c) => Math.max(c - 1, 0));
    }
    if (e.key === "Enter" && results[cursor]) onSelect(results[cursor].key);
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-start justify-center pt-[14vh] px-4 bg-black/50" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={t.shell.search} className="popover w-full max-w-lg overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={t.shell.searchPlaceholder}
          aria-label={t.shell.searchPlaceholder}
          className="w-full bg-transparent px-4 py-3.5 text-sm text-white placeholder-gray-500 border-b border-white/10 focus:outline-none"
        />
        <ul className="max-h-[50vh] overflow-y-auto p-1.5">
          {results.map((entry, i) => (
            <li key={entry.key}>
              <button
                onClick={() => onSelect(entry.key)}
                onMouseEnter={() => setCursor(i)}
                className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] ${i === cursor ? "bg-primary/15 text-white" : "text-gray-300"}`}
              >
                <NavIcon tab={entry.key} />
                <span className="flex-1 truncate">{entry.label}</span>
                {entry.group && <span className="text-2xs text-gray-500">{entry.group}</span>}
              </button>
            </li>
          ))}
          {results.length === 0 && <li className="px-3 py-6 text-center text-xs text-gray-500">{t.shell.noResults}</li>}
        </ul>
      </div>
    </div>
  );
}
