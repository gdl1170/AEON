import '@testing-library/jest-dom';
import { render, screen, fireEvent } from '@testing-library/react';
import AppSidebar from '../../components/app/AppSidebar';
import CommandPalette, { filterEntries, flattenNav } from '../../components/app/CommandPalette';
import { LanguageProvider } from '../../contexts/LanguageContext';
import { buildPoweruserNav, buildUserNav, getNavTabKeys, type Tab } from '../../config/navigation';
import itLocale from '../../locales/it';
import en from '../../locales/en';

const nav = buildPoweruserNav(itLocale);

function sidebar(tab: Tab, onTabChange = jest.fn(), collapsed = false) {
  render(
    <LanguageProvider>
      <AppSidebar aeonName="" navDefs={nav} tab={tab} onTabChange={onTabChange} onLogoClick={jest.fn()} onOpenSearch={jest.fn()}
        collapsed={collapsed} onToggleCollapsed={jest.fn()} mobileOpen={false} onCloseMobile={jest.fn()} />
    </LanguageProvider>,
  );
  return onTabChange;
}

describe('navigation shell', () => {
  it('keeps the original AEON logo in the sidebar', () => {
    const { container } = render(
      <LanguageProvider>
        <AppSidebar aeonName="" navDefs={nav} tab="aeon" onTabChange={jest.fn()} onLogoClick={jest.fn()} onOpenSearch={jest.fn()}
          collapsed={false} onToggleCollapsed={jest.fn()} mobileOpen={false} onCloseMobile={jest.fn()} />
      </LanguageProvider>,
    );
    expect(container.querySelector('path[d="M14 26 L20 10 L26 26"]')).not.toBeNull();
  });

  it('reaches every section from the sidebar', () => {
    const onTabChange = sidebar('aeon');
    const reached = new Set<string>();
    for (const def of nav) {
      if (def.type === 'standalone' || def.items.length === 1) {
        fireEvent.click(screen.getByRole('button', { name: def.label }));
        reached.add(def.type === 'standalone' ? def.key : def.items[0].key);
        continue;
      }
      fireEvent.click(screen.getByRole('button', { name: def.label }));
      for (const item of def.items) {
        const matches = screen.getAllByRole('button', { name: item.label });
        fireEvent.click(matches[matches.length - 1]);
        reached.add(item.key);
      }
    }
    expect(onTabChange).toHaveBeenCalled();
    expect([...reached].sort()).toEqual([...getNavTabKeys(nav)].sort());
  });

  it('opens the group that holds the active section', () => {
    sidebar('memory');
    expect(screen.getByRole('button', { name: 'Memoria' })).toHaveAttribute('aria-current', 'page');
  });

  it('keeps every section in the search index', () => {
    const keys = flattenNav(nav).map((e) => e.key);
    expect(keys.sort()).toEqual([...getNavTabKeys(nav)].sort());
    expect(flattenNav(buildUserNav(itLocale)).map((e) => e.key)).not.toContain('bootstrap');
  });

  it('filters by section and by group', () => {
    const entries = flattenNav(nav);
    expect(filterEntries(entries, 'memor').map((e) => e.key)).toContain('memory');
    expect(filterEntries(entries, 'conoscenza').map((e) => e.key)).toContain('algebra');
    expect(filterEntries(entries, 'Memoria')[0].key).toBe('memory');
    expect(filterEntries(entries, '')).toHaveLength(entries.length);
    expect(filterEntries(entries, 'zzzz')).toHaveLength(0);
  });

  it('selects with the keyboard and closes on Escape', () => {
    const onSelect = jest.fn();
    const onClose = jest.fn();
    render(<LanguageProvider><CommandPalette navDefs={nav} onSelect={onSelect} onClose={onClose} /></LanguageProvider>);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: 'memoria' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSelect).toHaveBeenCalledWith('memory');
    fireEvent.keyDown(input, { key: 'Escape' });
    expect(onClose).toHaveBeenCalled();
  });

  it('never names a section like the group that holds it', () => {
    for (const locale of [itLocale, en]) {
      for (const def of buildPoweruserNav(locale)) {
        if (def.type !== 'group' || def.items.length < 2) continue;
        expect(def.items.map((i) => i.label)).not.toContain(def.label);
      }
    }
  });

  it('has the same shell strings in both languages', () => {
    expect(Object.keys(en.shell).sort()).toEqual(Object.keys(itLocale.shell).sort());
    expect(Object.keys(en.aeon).sort()).toEqual(Object.keys(itLocale.aeon).sort());
  });
});
