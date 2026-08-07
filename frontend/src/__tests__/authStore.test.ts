import { useAuthStore } from "../../stores/authStore";
import { clearApiCache } from "../../lib/api";

const mockFetch = jest.fn();

function mockResponse(data: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), { status }));
}

beforeEach(() => {
  jest.clearAllMocks();
  useAuthStore.setState({ token: null, user: null, loading: false, error: null });
  localStorage.clear();
  clearApiCache();
  global.fetch = mockFetch as any;
});

describe("authStore — httpOnly cookie session", () => {
  it("never persists the token to localStorage after login", async () => {
    mockFetch.mockImplementationOnce(() =>
      mockResponse({ token: "jwt-token", username: "tester", role: "user" }),
    );

    const ok = await useAuthStore.getState().login("tester", "TestPass1!");
    expect(ok).toBe(true);
    expect(useAuthStore.getState().user).toEqual({ username: "tester", role: "user" });
    expect(useAuthStore.getState().token).toBe("jwt-token");
    expect(localStorage.getItem("aeon_token")).toBeNull();
  });

  it("registers a user without storing the token", async () => {
    mockFetch.mockImplementationOnce(() =>
      mockResponse({ token: "jwt-token", username: "newbie", role: "user" }),
    );

    const ok = await useAuthStore.getState().register("newbie", "TestPass1!");
    expect(ok).toBe(true);
    expect(useAuthStore.getState().user?.username).toBe("newbie");
    expect(localStorage.getItem("aeon_token")).toBeNull();
  });

  it("restores the session via /me relying on the cookie", async () => {
    mockFetch.mockImplementationOnce(() =>
      mockResponse({ username: "tester", role: "poweruser" }),
    );

    const ok = await useAuthStore.getState().checkAuth();
    expect(ok).toBe(true);
    expect(useAuthStore.getState().user).toEqual({ username: "tester", role: "poweruser" });
    expect(localStorage.getItem("aeon_token")).toBeNull();
  });

  it("clears the session on logout", async () => {
    mockFetch.mockImplementation(() => mockResponse({ ok: true }));
    useAuthStore.setState({ token: "jwt-token", user: { username: "tester", role: "user" } });

    await useAuthStore.getState().logout();
    expect(useAuthStore.getState().token).toBeNull();
    expect(useAuthStore.getState().user).toBeNull();
    expect(localStorage.getItem("aeon_token")).toBeNull();
  });

  it("returns false when /me is unauthorized", async () => {
    mockFetch.mockImplementationOnce(() =>
      Promise.resolve(new Response(JSON.stringify({ detail: "nope" }), { status: 401 })),
    );

    const ok = await useAuthStore.getState().checkAuth();
    expect(ok).toBe(false);
    expect(useAuthStore.getState().user).toBeNull();
  });
});
