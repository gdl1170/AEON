import { useCognitiveStore, CognitiveEvent } from "../stores/cognitiveStore";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

const SSE_URL = `${API_BASE}/api/v1/stream/cognitive`;
const STATE_URL = `${API_BASE}/api/v1/stream/state`;
const STATS_URL = `${API_BASE}/api/v1/stream/statistics`;
const INJECT_URL = `${API_BASE}/api/v1/stream/inject`;
const POLL_INTERVAL = 5000;

export class AeonSSEService {
  private eventSource: EventSource | null = null;
  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private statsTimer: ReturnType<typeof setInterval> | null = null;
  private destroyed = false;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 20;

  connect(): void {
    if (this.destroyed) return;
    this.startSSE();
    this.startPolling();
    this.startStatsPolling();
  }

  private startSSE(): void {
    if (this.destroyed) return;
    try {
      this.eventSource = new EventSource(SSE_URL);
    } catch {
      return;
    }

    this.eventSource.onopen = () => {
      useCognitiveStore.getState().setConnected(true);
      this.reconnectAttempts = 0;
    };

    this.eventSource.onmessage = (event: MessageEvent) => {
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
    };

    this.eventSource.onerror = () => {
      useCognitiveStore.getState().setConnected(false);
      this.eventSource?.close();
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    if (this.destroyed || this.reconnectAttempts >= this.maxReconnectAttempts) return;
    this.reconnectAttempts++;
    const delay = Math.min(1000 * Math.pow(1.5, this.reconnectAttempts), 15000);
    setTimeout(() => {
      if (!this.destroyed) this.startSSE();
    }, delay);
  }

  private startPolling(): void {
    const poll = async () => {
      if (this.destroyed) return;
      try {
        const res = await fetch(STATE_URL);
        if (!res.ok) return;
        const data = await res.json();
        useCognitiveStore.getState().setMetrics(data);
        useCognitiveStore.getState().setConnected(true);
      } catch {
        /* offline */
      }
    };
    poll();
    this.pollTimer = setInterval(poll, POLL_INTERVAL);
  }

  private startStatsPolling(): void {
    if (this.destroyed) return;
    const poll = async () => {
      if (this.destroyed) return;
      try {
        const res = await fetch(STATS_URL);
        if (!res.ok) return;
        const data = await res.json();
        useCognitiveStore.getState().setEventBus(data);
      } catch {
        /* offline */
      }
    };
    this.statsTimer = setInterval(poll, 3000);
  }

  async injectTestEvent(): Promise<boolean> {
    try {
      const res = await fetch(INJECT_URL, { method: "POST" });
      return res.ok;
    } catch {
      return false;
    }
  }

  destroy(): void {
    this.destroyed = true;
    if (this.eventSource) {
      this.eventSource.close();
      this.eventSource = null;
    }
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
