const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

const _responseCache = new Map<string, { data: unknown; expiry: number }>();
const _inflightRequests = new Map<string, Promise<Response>>();
const CACHE_TTL = 1500;

export const FORBIDDEN_EVENT = "aeon:forbidden";

// Many panels treat a failed fetch as empty data, so a refused request would
// look like nothing happened. The shell listens and tells the user why.
function reportForbidden(res: Response): Response {
  // The start screen handles its own refusal: it enters on the current state.
  if (res.status === 403 && typeof window !== "undefined" && !res.url?.endsWith("/snapshots/load")) {
    window.dispatchEvent(new Event(FORBIDDEN_EVENT));
  }
  return res;
}

function cacheKey(path: string, init?: RequestInit): string {
  if (init?.method && init.method !== "GET") return "";
  return `${path}|${JSON.stringify(init?.body || "")}`;
}

export async function api(path: string, init?: RequestInit) {
  const headers: Record<string, string> = {
    ...(init?.headers as Record<string, string>),
  };
  const key = getStoredApiKey();
  if (key) {
    headers["X-API-Key"] = key;
  }

  const ckey = cacheKey(path, init);
  if (ckey) {
    const cached = _responseCache.get(ckey);
    if (cached && cached.expiry > Date.now()) {
      return new Response(JSON.stringify(cached.data), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    const inflight = _inflightRequests.get(ckey);
    if (inflight) return inflight.then(r => r.clone()).catch(() => {
      _inflightRequests.delete(ckey);
      return fetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" }).catch((err) => {
        _inflightRequests.delete(ckey);
        throw err;
      });
    });
  }

  const promise = fetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" }).catch((err) => {
    _inflightRequests.delete(ckey || "");
    throw err;
  });

  if (ckey) {
    _inflightRequests.set(ckey, promise);
    promise.finally(() => _inflightRequests.delete(ckey));
  }

  const res = reportForbidden(await promise);

  const method = init?.method?.toUpperCase() || "GET";
  if (method !== "GET") {
    for (const k of Array.from(_responseCache.keys())) {
      const url = k.split("|")[0];
      if (url.startsWith("/api/v1/files")) {
        _responseCache.delete(k);
      }
    }
  }

  if (ckey && res.ok) {
    res.clone().json().then((data) => {
      _responseCache.set(ckey, { data, expiry: Date.now() + CACHE_TTL });
      if (_responseCache.size > 200) {
        const first = Array.from(_responseCache.keys())[0];
        if (first) _responseCache.delete(first);
      }
    }).catch(() => {});
  }
  return res;
}

// The operator key lives in memory only: any script on the page can read
// localStorage, and a NEXT_PUBLIC_ value ships in the public bundle. Browser
// sessions authenticate through the HttpOnly aeon_token cookie.
let _apiKey = "";

export function setApiKey(key: string) {
  _apiKey = key;
}

export function clearApiKey() {
  _apiKey = "";
}

export function getStoredApiKey(): string {
  return _apiKey;
}

if (typeof window !== "undefined") {
  try {
    window.localStorage.removeItem("aeon_api_key");
  } catch {
    // storage blocked: there is nothing to remove
  }
}

/** Plain fetch with credentials and the operator key; never cached. */
export function authedFetch(url: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  if (_apiKey) headers.set("X-API-Key", _apiKey);
  return fetch(url, { ...init, headers, credentials: "include" }).then(reportForbidden);
}

export function clearApiCache() {
  _responseCache.clear();
}
