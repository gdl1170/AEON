import { useCognitiveStore, CognitiveEvent } from "../stores/cognitiveStore";
import { authedFetch } from "../lib/api";
import { openLiveStream } from "../lib/liveStream";
import { visibleInterval } from "../lib/polling";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

const SSE_URL = `${API_BASE}/api/v1/stream/cognitive`;
const STATE_URL = `${API_BASE}/api/v1/stream/state`;
const STATS_URL = `${API_BASE}/api/v1/stream/statistics`;
const INJECT_URL = `${API_BASE}/api/v1/stream/inject`;
const POLL_INTERVAL = 5000;

export class AeonSSEService {
  private closeStream: (() => void) | null = null;
  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private statsTimer: ReturnType<typeof setInterval> | null = null;
  private destroyed = false;

  connect(): void {
    // Idempotent: the hook's effect runs again on remount, and every extra
    // stream takes one of the browser's six connections to this host.
    if (this.destroyed || this.closeStream) return;
    this.startSSE();
    this.startPolling();
    this.startStatsPolling();
  }

  private startSSE(): void {
    this.closeStream = openLiveStream(SSE_URL, (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "connected") return;
        const ce: CognitiveEvent = {
          id: data.event_id || data.id || "",
          type: data.type || "unknown",
          source: data.source || "system",
          priority: data.priority || "normal",
          timestamp: data.timestamp || Date.now() / 1000,
          target: data.target || null,
          correlation_id: data.correlation_id || null,
          data: data.data || {},
        };
        useCognitiveStore.getState().addEvent(ce);
      } catch {
        /* skip malformed */
      }
    }, (ok) => useCognitiveStore.getState().setConnected(ok));
  }

  private startPolling(): void {
    const poll = async () => {
      if (this.destroyed) return;
      try {
        const res = await authedFetch(STATE_URL);
        if (!res.ok) return;
        const data = await res.json();
        useCognitiveStore.getState().setMetrics(data);
        useCognitiveStore.getState().setConnected(true);
      } catch {
        /* offline */
      }
    };
    poll();
    this.pollTimer = visibleInterval(poll, POLL_INTERVAL);
  }

  private startStatsPolling(): void {
    if (this.destroyed) return;
    const poll = async () => {
      if (this.destroyed) return;
      try {
        const res = await authedFetch(STATS_URL);
        if (!res.ok) return;
        const data = await res.json();
        useCognitiveStore.getState().setEventBus(data);
        // Corrispondenza valori: metrics.events non ha producer su /stream/state;
        // la fonte live del contatore eventi è statistics.total_events.
        if (typeof data?.total_events === "number") {
          useCognitiveStore.getState().setMetrics({ events: data.total_events });
        }
      } catch {
        /* offline */
      }
    };
    this.statsTimer = visibleInterval(poll, 3000);
  }

  async injectTestEvent(): Promise<boolean> {
    try {
      const res = await authedFetch(INJECT_URL, { method: "POST" });
      return res.ok;
    } catch {
      return false;
    }
  }

  destroy(): void {
    this.destroyed = true;
    this.closeStream?.();
    this.closeStream = null;
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
    if (this.statsTimer) {
      clearInterval(this.statsTimer);
      this.statsTimer = null;
    }
  }
}

let globalInstance: AeonSSEService | null = null;

export function getAeonStream(): AeonSSEService {
  if (!globalInstance) {
    globalInstance = new AeonSSEService();
  }
  return globalInstance;
}
