import it from "../locales/it";

export type Translations = typeof it;

export type Tab =
  | "aeon"
  | "evolution"
  | "cognitive"
  | "life"
  | "language"
  | "concepts"
  | "reality"
  | "substrate"
  | "cogstate"
  | "memory"
  | "network3d"
  | "graphics"
  | "validation"
  | "web"
  | "files"
  | "howto"
  | "observatory"
  | "cognitive-obs"
  | "neural"
  | "algebra"
  | "demo"
  | "lineage"
  | "sysmonitor"
  | "dcf"
  | "aeml"
  | "thinking"
  | "telling"
  | "learning"
  | "transparency"
  | "lab"
  | "selfmemory"
  | "identity"
  | "bootstrap"
  | "sources"
  | "quality"
  | "linguistic"
  | "integrity";

export interface NavGroupItem {
  key: Tab;
  label: string;
}

export interface NavGroupDef {
  type: "group";
  label: string;
  items: NavGroupItem[];
}

export interface NavStandaloneDef {
  type: "standalone";
  key: Tab;
  label: string;
}

export type NavDef = NavGroupDef | NavStandaloneDef;

export function buildPoweruserNav(t: Translations): NavDef[] {
  return [
    { type: "group", label: t.nav.chatGroup, items: [{ key: "aeon", label: t.nav.aeon }] },
    { type: "group", label: t.nav.cognitiveGroup, items: [
      { key: "cognitive", label: t.nav.cognitive },
      { key: "cogstate", label: t.nav.cogstate },
      { key: "reality", label: t.nav.reality },
      { key: "validation", label: t.nav.validation },
      { key: "life", label: t.nav.life },
    ] },
    { type: "group", label: t.nav.observatoryGroup, items: [
      { key: "evolution", label: t.nav.evolution },
      { key: "observatory", label: t.nav.observatory },
      { key: "cognitive-obs", label: t.nav.cognitiveObs },
      { key: "neural", label: t.nav.neural },
      { key: "lab", label: t.nav.lab },
    ] },
    { type: "group", label: t.nav.knowledgeGroup, items: [
      { key: "learning", label: t.nav.learning },
      { key: "quality", label: t.nav.quality },
      { key: "linguistic", label: t.nav.linguistic },
      { key: "integrity", label: t.nav.integrity },
      { key: "sources", label: t.nav.sourceEvolution },
      { key: "selfmemory", label: t.nav.selfmemory },
      { key: "transparency", label: t.nav.transparency },
      { key: "memory", label: t.nav.memory },
      { key: "concepts", label: t.nav.concepts },
      { key: "language", label: t.nav.language },
      { key: "algebra", label: t.nav.algebra },
      { key: "substrate", label: t.nav.substrate },
    ] },
    { type: "standalone", key: "files", label: t.nav.files },
    { type: "standalone", key: "web", label: t.nav.web },
    { type: "standalone", key: "network3d", label: t.nav.network3d },
    { type: "standalone", key: "graphics", label: t.nav.graphics },
    { type: "standalone", key: "lineage", label: t.nav.snapshots },
    { type: "standalone", key: "dcf", label: t.nav.dcf },
    { type: "standalone", key: "identity", label: t.nav.identity },
    { type: "standalone", key: "bootstrap", label: t.nav.bootstrap },
    { type: "group", label: t.nav.consciousnessGroup, items: [
      { key: "thinking", label: t.nav.thinking },
      { key: "telling", label: t.nav.telling },
    ] },
    { type: "group", label: t.nav.systemGroup, items: [
      { key: "sysmonitor", label: t.nav.sysmonitor },
      { key: "aeml", label: t.nav.aeml },
    ] },
    { type: "group", label: t.nav.helpGroup, items: [
      { key: "howto", label: t.nav.howto },
      { key: "demo", label: t.nav.demo },
    ] },
  ];
}

export function buildUserNav(t: Translations): NavDef[] {
  return [
    { type: "group", label: t.nav.chatGroup, items: [{ key: "aeon", label: t.nav.aeon }] },
    { type: "standalone", key: "files", label: t.nav.files },
    { type: "standalone", key: "web", label: t.nav.web },
    { type: "standalone", key: "network3d", label: t.nav.network3d },
    { type: "standalone", key: "lineage", label: t.nav.snapshots },
    { type: "standalone", key: "aeml", label: t.nav.aeml },
    { type: "group", label: t.nav.helpGroup, items: [{ key: "howto", label: t.nav.howto }] },
  ];
}

export function getNavTabKeys(nav: NavDef[]): Tab[] {
  return nav.flatMap((d) => (d.type === "group" ? d.items.map((i) => i.key) : [d.key]));
}
