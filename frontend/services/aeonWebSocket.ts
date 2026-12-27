import { authedFetch } from "../lib/api";
import { visibleInterval } from "../lib/polling";
const WS_URL = process.env.NEXT_PUBLIC_AEON_WS_URL || "";
const HTTP_FALLBACK_URL = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1/aeon/cognitive_state`;
const POLL_INTERVAL = 5000;

export interface AeonActivity {
  name: string;
  progress: number;
}

export interface AeonProcessState {
  active: boolean;
  progress: number;
}

export interface AeonProcesses {
  learning: AeonProcessState;
  memory: AeonProcessState;
  evolution: AeonProcessState;
}

export interface AeonMetrics {
  events: number;
  concepts: number;
  memories: number;
  fitness: number;
}

export interface AeonCognitiveState {
  status: "learning" | "consolidating" | "evolving" | "reflection" | "idle";
  activity: AeonActivity;
  processes: AeonProcesses;
  metrics: AeonMetrics;
}

export type StateListener = (state: AeonCognitiveState) => void;
export type ConnectionListener = (connected: boolean) => void;

export class AeonWebSocketService {
  private ws: WebSocket | null = null;
  private listeners: Set<StateListener> = new Set();
  private connectionListeners: Set<ConnectionListener> = new Set();
  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private connected = false;
  private destroyed = false;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 10;

  connect(): void {
    if (this.destroyed) return;
    if (!WS_URL) {
      this.startPolling();
      return;
    }
    this.startWebSocket();
  }

  private startWebSocket(): void {
    if (this.destroyed) return;

    try {
      this.ws = new WebSocket(WS_URL);
    } catch {
      this.startPolling();
      return;
    }

    this.ws.onopen = () => {
      this.connected = true;
      this.reconnectAttempts = 0;
      this.notifyConnectionListeners(true);
      this.stopPolling();
    };

    this.ws.onmessage = (event: MessageEvent) => {
      try {
        const state = JSON.parse(event.data) as AeonCognitiveState;
        this.notifyListeners(state);
      } catch {
        /* skip malformed messages */
      }
    };

    this.ws.onerror = () => {
      this.startPolling();
    };

    this.ws.onclose = () => {
      this.connected = false;
      this.notifyConnectionListeners(false);
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    if (this.destroyed || this.reconnectAttempts >= this.maxReconnectAttempts) return;
    this.reconnectAttempts++;
    const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000);
    this.reconnectTimer = setTimeout(() => {
      if (!this.destroyed) {
        this.startPolling();
      }
    }, delay);
  }

  private startPolling(): void {
    if (this.destroyed || this.pollTimer) return;
    this.connected = false;
    this.notifyConnectionListeners(false);

    const poll = async () => {
      if (this.destroyed) return;
      try {
        const res = await authedFetch(HTTP_FALLBACK_URL);
        if (!res.ok) return;
        const data = await res.json();
        const state = this.mapHttpToState(data);
        this.notifyListeners(state);
      } catch {
        /* backend unreachable */
      }
    };

    poll();
    this.pollTimer = visibleInterval(poll, POLL_INTERVAL);
  }

  private stopPolling(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  private mapHttpToState(data: Record<string, unknown>): AeonCognitiveState {
    return {
      status: "learning",
      activity: { name: "cognitive processing", progress: 0.5 },
      processes: {
        learning: { active: true, progress: 0.5 },
        memory: { active: true, progress: 0.5 },
        evolution: { active: true, progress: 0.3 },
      },
      metrics: {
        events: (data as { total_events?: number }).total_events ?? 0,
        concepts: (data as { object_count?: number }).object_count ?? 0,
        memories: (data as { memory_size?: number }).memory_size ?? 0,
        fitness: (data as { average_confidence?: number }).average_confidence ?? 0.5,
      },
    };
  }

  subscribe(listener: StateListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  onConnection(listener: ConnectionListener): () => void {
    this.connectionListeners.add(listener);
    return () => {
      this.connectionListeners.delete(listener);
    };
  }

  private notifyListeners(state: AeonCognitiveState): void {
    this.listeners.forEach(function (listener: StateListener) {
      try { listener(state); } catch { /* skip */ }
    });
  }

  private notifyConnectionListeners(connected: boolean): void {
    this.connectionListeners.forEach(function (listener: ConnectionListener) {
      try { listener(connected); } catch { /* skip */ }
    });
  }

  isConnected(): boolean {
    return this.connected;
  }

  destroy(): void {
    this.destroyed = true;
    this.stopPolling();
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.onclose = null;
      this.ws.onerror = null;
      this.ws.onmessage = null;
      this.ws.close();
      this.ws = null;
    }
    this.listeners.clear();
    this.connectionListeners.clear();
  }
}

let globalInstance: AeonWebSocketService | null = null;

export function getAeonWebSocket(): AeonWebSocketService {
  if (!globalInstance) {
    globalInstance = new AeonWebSocketService();
  }
  return globalInstance;
}
