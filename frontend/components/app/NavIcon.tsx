import type { Tab } from "../../config/navigation";

// Single-stroke glyphs drawn on a 24 grid, so the rail needs no icon dependency.
const GLYPHS: Record<string, string> = {
  chat: "M4 5h16v11H9l-5 4V5z",
  brain: "M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V6a2 2 0 0 0-3-2zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1",
  pulse: "M3 12h4l2-6 4 12 2-6h6",
  check: "M5 12l4 4 10-10",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  spark: "M12 3l2 6 6 2-6 2-2 8-2-8-6-2 6-2 2-6z",
  scope: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 1v4M12 19v4M1 12h4M19 12h4",
  graph: "M6 6a2 2 0 1 0 0 .01M18 6a2 2 0 1 0 0 .01M12 18a2 2 0 1 0 0 .01M7.5 7.5l3.5 8.5M16.5 7.5L13 16M8 6h8",
  book: "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4zM5 17a3 3 0 0 1 3-3h11",
  layers: "M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  text: "M5 6h14M12 6v13M9 19h6",
  sigma: "M18 5H6l6 7-6 7h12",
  chip: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
  file: "M6 3h8l5 5v13H6V3zM14 3v5h5",
  cube: "M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM4 7.5l8 4.5 8-4.5M12 12v9",
  chart: "M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3",
  branch: "M6 4v16M6 8c0 4 12 2 12 8M18 4a2 2 0 1 0 0 .01",
  network: "M12 3v6M5 21v-5h14v5M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  person: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21c1-5 5-7 8-7s7 2 8 7",
  rocket: "M12 3c4 2 6 6 6 10l-3 3H9l-3-3c0-4 2-8 6-10zM9 16l-3 5M15 16l3 5",
  gear: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2",
  help: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 17v.01",
  play: "M7 4l13 8-13 8V4z",
  pen: "M4 20l1-4L16 5l3 3L8 19l-4 1z",
};

const TAB_GLYPH: Record<Tab, string> = {
  aeon: "chat", cognitive: "brain", cogstate: "pulse", reality: "globe", validation: "check", life: "spark",
  evolution: "branch", observatory: "scope", "cognitive-obs": "eye", neural: "network", lab: "scope",
  learning: "book", sources: "layers", quality: "check", linguistic: "text", integrity: "check", selfmemory: "person", transparency: "eye", memory: "layers",
  concepts: "graph", language: "text", algebra: "sigma", substrate: "chip", files: "file", web: "globe",
  network3d: "cube", graphics: "chart", lineage: "branch", dcf: "network", identity: "person", bootstrap: "rocket",
  thinking: "brain", telling: "pen", sysmonitor: "gear", aeml: "spark", howto: "help", demo: "play",
};

export function glyphPath(name: string): string {
  return GLYPHS[name] ?? GLYPHS.spark;
}

export function Glyph({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
      <path d={glyphPath(name)} />
    </svg>
  );
}

export default function NavIcon({ tab, size = 16 }: { tab: Tab; size?: number }) {
  return <Glyph name={TAB_GLYPH[tab] ?? "spark"} size={size} />;
}

