const RETRY_MS = 3000;
const SILENCE_MS = 30000;

/**
 * EventSource that always comes back. The browser retries a dropped connection
 * by itself, but not in two cases met when the backend restarts, which left the
 * panels frozen until a reload: an HTTP error closes the stream for good, and
 * the proxy can keep the old connection open with nothing behind it. The
 * runtime ticks every two seconds, so a silent stream is a dead one.
 * Returns the function that closes the stream.
 */
export function openLiveStream(
  url: string,
  onMessage: (event: MessageEvent) => void,
  onConnected?: (connected: boolean) => void,
): () => void {
  if (typeof EventSource === "undefined") return () => undefined;
  let source: EventSource | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const reopenIn = (ms: number) => {
    clearTimeout(timer);
    timer = setTimeout(open, ms);
  };
  const open = () => {
    source?.close();
    const current = new EventSource(url);
    source = current;
    current.onopen = () => onConnected?.(true);
    current.onmessage = (event) => {
      reopenIn(SILENCE_MS);
      onMessage(event);
    };
    current.onerror = () => {
      onConnected?.(false);
      if (current.readyState === 2 /* CLOSED */) reopenIn(RETRY_MS);
    };
    reopenIn(SILENCE_MS);
  };
  open();
  return () => {
    clearTimeout(timer);
    source?.close();
  };
}
