import { openLiveStream } from "../lib/liveStream";
import { useCognitiveGraphStore, GraphEvent } from "../stores/cognitiveGraphStore";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";
const SSE_URL = `${API_BASE}/api/v1/source-evolution/stream`;

interface StreamFrame {
  id?: string;
  timestamp?: number;
  event_type?: string;
  source?: string;
  concept?: string;
  confidence?: number;
  after_state?: Record<string, unknown>;
  before_state?: Record<string, unknown>;
  [key: string]: unknown;
}

export function projectFrame(frame: StreamFrame): GraphEvent {
  const data = (frame.after_state || {}) as Record<string, unknown>;
  const confidence =
    typeof data.confidence === "number"
      ? data.confidence
      : typeof frame.confidence === "number"
        ? frame.confidence
        : null;
  return {
    id: (data.event_id as string) || frame.id || "",
    event_type: (data.event_type as string) || frame.event_type || "unknown",
    timestamp: typeof data.timestamp === "number" ? data.timestamp : frame.timestamp || Date.now() / 1000,
    source_id: (data.source_id as string) || "",
    entity_id: (data.entity_id as string) || "",
    entity_type: (data.entity_type as string) || "",
    previous_state: (data.previous_state as string) || "",
    new_state: (data.new_state as string) || "",
    confidence,
    provenance: data.provenance || null,
    extra: data,
  };
}

class CognitiveGraphStreamService {
  private closeStream: (() => void) | null = null;
  private refs = 0;
  private destroyed = false;

  acquire(): void {
    this.refs += 1;
    if (this.refs === 1 && !this.destroyed) {
      this.connect();
    }
  }

  release(): void {
    this.refs = Math.max(0, this.refs - 1);
    if (this.refs === 0) {
      this.teardown();
    }
  }

  private connect(): void {
    this.closeStream = openLiveStream(SSE_URL, (event) => {
      try {
        const frame = JSON.parse(event.data) as StreamFrame;
        if (frame.event_type === "connected") return;
        const ev = projectFrame(frame);
        if (!ev.event_type || ev.event_type === "unknown") return;
        useCognitiveGraphStore.getState().applyEvent(ev);
      } catch {
        /* malformed frame */
      }
    }, (ok) => useCognitiveGraphStore.getState().setConnected(ok));
  }

  private teardown(): void {
    this.closeStream?.();
    this.closeStream = null;
    useCognitiveGraphStore.getState().setConnected(false);
  }

  destroy(): void {
    this.destroyed = true;
    this.teardown();
  }
}

let instance: CognitiveGraphStreamService | null = null;

export function getCognitiveGraphStream(): CognitiveGraphStreamService {
  if (!instance) {
    instance = new CognitiveGraphStreamService();
  }
  return instance;
}