export interface SseEventPayload {
  revision?: number;
  is_stale?: boolean;
  outcome_type?: string;
}

export function subscribeGatheringEvents(
  gatheringRef: string,
  onEvent: (eventType: string, payload: SseEventPayload) => void,
): () => void {
  if (typeof window === "undefined" || typeof EventSource === "undefined") {
    return () => {};
  }
  const url = `/api/v1/gatherings/${encodeURIComponent(gatheringRef)}/events`;
  let closed = false;
  let source: EventSource | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let attempt = 0;

  const connect = () => {
    if (closed) return;
    source = new EventSource(url, { withCredentials: true });
    const handle = (type: string) => (ev: MessageEvent<string>) => {
      attempt = 0;
      try {
        onEvent(type, JSON.parse(ev.data) as SseEventPayload);
      } catch {
        onEvent(type, {});
      }
    };
    source.addEventListener("connected", handle("connected"));
    source.addEventListener("snapshot_updated", handle("snapshot_updated"));
    source.addEventListener("stale", handle("stale"));
    source.addEventListener("vote_updated", handle("vote_updated"));
    source.onerror = () => {
      source?.close();
      if (closed) return;
      const delay = Math.min(15000, 1500 * 2 ** Math.min(attempt, 3));
      attempt += 1;
      retryTimer = setTimeout(connect, delay);
    };
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer) clearTimeout(retryTimer);
    source?.close();
  };
}
