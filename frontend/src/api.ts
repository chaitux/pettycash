export type Role = "viewer" | "operator" | "approver" | "admin";

export interface Session {
  token: string;
  sub: string;
  roles: Role[];
}

const KEY = "agentorch.session";

export function loadSession(): Session | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function saveSession(s: Session | null): void {
  try {
    if (s) sessionStorage.setItem(KEY, JSON.stringify(s));
    else sessionStorage.removeItem(KEY);
  } catch {
    // storage unavailable: session lives in memory only
  }
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(
  session: Session | null,
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(session ? { Authorization: `Bearer ${session.token}` } : {}),
      ...init.headers,
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ title: res.statusText }));
    throw new ApiError(res.status, body.detail ?? body.title ?? res.statusText);
  }
  return (await res.json()) as T;
}

export interface RunEvent {
  id: number;
  type: string;
  payload: Record<string, unknown>;
  at: string;
}

/** SSE over fetch, because EventSource cannot send an Authorization header. */
export function streamEvents(
  session: Session,
  runId: string,
  onEvent: (e: RunEvent) => void,
): () => void {
  const ctrl = new AbortController();
  (async () => {
    const res = await fetch(`/v1/runs/${runId}/events`, {
      headers: { Authorization: `Bearer ${session.token}` },
      signal: ctrl.signal,
    });
    const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += value;
      const frames = buf.split(/\r?\n\r?\n/);
      buf = frames.pop() ?? "";
      for (const frame of frames) {
        const id = frame.match(/^id: ?(.*)$/m)?.[1];
        const data = frame.match(/^data: ?(.*)$/m)?.[1];
        if (data) onEvent({ id: Number(id), ...JSON.parse(data) });
      }
    }
  })().catch(() => undefined);
  return () => ctrl.abort();
}

export const money = (cents: unknown) =>
  typeof cents === "number" ? `$${(cents / 100).toFixed(2)}` : "-";
