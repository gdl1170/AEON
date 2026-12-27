import { api, authedFetch, clearApiCache, FORBIDDEN_EVENT } from '../../lib/api';

describe('refused requests', () => {
  let seen = 0;
  const listener = () => { seen += 1; };
  const respond = (status: number) => {
    (global as any).fetch = jest.fn(async () => ({
      status, ok: status < 400, clone() { return this; }, json: async () => ({}),
    }));
  };

  beforeEach(() => {
    seen = 0;
    clearApiCache();
    window.addEventListener(FORBIDDEN_EVENT, listener);
  });
  afterEach(() => window.removeEventListener(FORBIDDEN_EVENT, listener));

  it('signals a 403 from both helpers', async () => {
    respond(403);
    await api('/api/v1/web/status');
    await authedFetch('/api/v1/lineage/tree');
    expect(seen).toBe(2);
  });

  it('leaves the start screen refusal to the start screen', async () => {
    (global as any).fetch = jest.fn(async () => ({
      status: 403, ok: false, url: 'http://x/api/v1/snapshots/load', clone() { return this; }, json: async () => ({}),
    }));
    await api('/api/v1/snapshots/load', { method: 'POST' });
    expect(seen).toBe(0);
  });

  it('stays quiet on other statuses', async () => {
    for (const status of [200, 401, 404, 500]) {
      respond(status);
      await authedFetch('/x');
    }
    expect(seen).toBe(0);
  });
});
