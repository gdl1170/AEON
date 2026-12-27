import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

export type PersistenceStatus = "durable" | "temporary" | "unknown";

const POLL_MS = 10000;

export function statusFromHealth(health: unknown): PersistenceStatus {
  const durable = (health as { durable?: unknown } | null)?.durable;
  if (durable === true) return "durable";
  if (durable === false) return "temporary";
  return "unknown";
}

/** Whether what AEON learns now survives a restart, read from /health. */
export function usePersistenceStatus(): PersistenceStatus {
  const [status, setStatus] = useState<PersistenceStatus>("unknown");
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await api("/health");
        const next = res.ok ? statusFromHealth(await res.json()) : "unknown";
        if (alive) setStatus(next);
      } catch {
        if (alive) setStatus("unknown");
      }
    };
    load();
    const id = visibleInterval(load, POLL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);
  return status;
}
