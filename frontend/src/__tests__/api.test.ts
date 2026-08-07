import { api, getStoredApiKey, setApiKey, clearApiKey, clearApiCache } from "../../lib/api";

const mockFetch = jest.fn();

beforeEach(() => {
  jest.clearAllMocks();
  localStorage.clear();
  clearApiCache();
  global.fetch = mockFetch as any;
});

describe("api client — cookie auth", () => {
  it("sends credentials (httpOnly cookie) on every request", async () => {
    mockFetch.mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));

    await api("/api/v1/state");
    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/v1/state");
    expect(init.credentials).toBe("include");
    expect(init.headers.Authorization).toBeUndefined();
  });

  it("does not attach a Bearer token read from localStorage", async () => {
    localStorage.setItem("aeon_token", "should-not-be-read");
    mockFetch.mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));

    await api("/api/v1/state");
    const [, init] = mockFetch.mock.calls[0];
    expect(init.headers.Authorization).toBeUndefined();
  });

  it("sends the X-API-Key header when set", async () => {
    setApiKey("apikey123");
    mockFetch.mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));

    await api("/api/v1/state");
    const [, init] = mockFetch.mock.calls[0];
    expect(init.headers["X-API-Key"]).toBe("apikey123");
  });

  it("clears the stored API key", () => {
    setApiKey("apikey123");
    clearApiKey();
    expect(getStoredApiKey()).toBe("");
  });

  it("caches GET responses and returns cached data", async () => {
    mockFetch.mockResolvedValueOnce(new Response(JSON.stringify({ value: 1 }), { status: 200 }));

    const first = await api("/api/v1/memory");
    expect(first.ok).toBe(true);
    expect(await first.json()).toEqual({ value: 1 });

    const second = await api("/api/v1/memory");
    expect(second.ok).toBe(true);
    expect(await second.json()).toEqual({ value: 1 });
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });
});
