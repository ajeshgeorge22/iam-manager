"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, title: string, public detail = "", public reasons: string[] = []) {
    super(title);
  }
}

async function read<T>(reply: Response): Promise<T> {
  if (reply.ok) return (await reply.json()) as T;
  const body = (await reply.json().catch(() => ({}))) as { title?: string; detail?: string; reasons?: string[] };
  if (reply.status === 401) window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
  throw new ApiError(reply.status, body.title ?? "Something went wrong", body.detail, body.reasons);
}

export const get = async <T,>(path: string) => read<T>(await fetch(`/api/v1${path}`));
export const post = async <T,>(path: string, body: unknown = {}) =>
  read<T>(await fetch(`/api/v1${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }));

/** Loads data and optionally refreshes it while the page is visible. A null path loads nothing. */
export function useApi<T>(path: string | null, every = 0) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: ApiError }>({ path: null });
  const latest = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const ticket = ++latest.current;
    try {
      const data = await get<T>(path);
      if (ticket === latest.current) setState({ path, data });
    } catch (error) {
      if (ticket === latest.current) setState((s) => ({ path, data: s.path === path ? s.data : undefined, error: error instanceof ApiError ? error : new ApiError(0, "The application cannot be reached") }));
    }
  }, [path]);
  useEffect(() => {
    // Loading starts outside the effect body, so the first paint is not delayed.
    const first = setTimeout(load, 0);
    const timer = every ? setInterval(() => { if (!document.hidden) void load(); }, every) : undefined;
    return () => { clearTimeout(first); clearInterval(timer); };
  }, [load, every]);
  const current = state.path === path;
  return { data: current ? state.data : undefined, error: current ? state.error : undefined, reload: load };
}

/** Calls onChange when the workflow reports progress. */
export function useEvents(requestId: string | null, onChange: () => void) {
  const handler = useRef(onChange);
  useEffect(() => { handler.current = onChange; }, [onChange]);
  useEffect(() => {
    if (!requestId) return;
    const source = new EventSource(`/api/v1/architecture/requests/${requestId}/events`);
    source.addEventListener("change", () => handler.current());
    return () => source.close();
  }, [requestId]);
}
