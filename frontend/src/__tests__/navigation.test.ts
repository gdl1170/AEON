import { buildPoweruserNav, buildUserNav, getNavTabKeys } from "../../config/navigation";
import itTranslations from "../../locales/it";

describe("navigation config", () => {
  it("builds the poweruser nav with identity and bootstrap tabs", () => {
    const nav = buildPoweruserNav(itTranslations);
    const keys = getNavTabKeys(nav);
    expect(keys).toContain("identity");
    expect(keys).toContain("bootstrap");
    expect(keys).toContain("dcf");
    expect(keys).toContain("aeon");
  });

  it("keeps identity/bootstrap out of the regular user nav", () => {
    const nav = buildUserNav(itTranslations);
    const keys = getNavTabKeys(nav);
    expect(keys).not.toContain("identity");
    expect(keys).not.toContain("bootstrap");
    expect(keys).toContain("files");
  });

  it("uses translated labels (no hardcoded strings)", () => {
    const nav = buildPoweruserNav(itTranslations);
    const groupLabels = nav
      .filter((d) => d.type === "group")
      .map((d) => (d as { label: string }).label);
    for (const label of groupLabels) {
      expect(Object.values(itTranslations.nav)).toContain(label);
    }
    const itemLabels = nav.flatMap((d) =>
      d.type === "group" ? d.items.map((i) => i.label) : [d.label],
    );
    for (const label of itemLabels) {
      expect(Object.values(itTranslations.nav)).toContain(label);
    }
  });

  it("translates the learning and transparency tabs per locale", () => {
    const itNav = buildPoweruserNav(itTranslations);
    const itKeys = Object.fromEntries(
      itNav.flatMap((d) => (d.type === "group" ? d.items.map((i) => [i.key, i.label]) : [[d.key, d.label]])),
    );
    expect(itKeys.learning).toBe("Apprendimento");
    expect(itKeys.transparency).toBe("Trasparenza");
  });
});
