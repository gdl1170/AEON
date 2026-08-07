const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

const _responseCache = new Map<string, { data: unknown; expiry: number }>();
const _inflightRequests = new Map<string, Promise<Response>>();
const CACHE_TTL = 1500;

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

  const res = await promise;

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

export function setApiKey(key: string) {
  localStorage.setItem("aeon_api_key", key);
}

export function clearApiKey() {
  localStorage.removeItem("aeon_api_key");
}

export function getStoredApiKey(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem("aeon_api_key") || process.env.NEXT_PUBLIC_AEON_API_KEY || "";
}

export function clearApiCache() {
  _responseCache.clear();
}
