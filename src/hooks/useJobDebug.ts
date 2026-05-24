import { useEffect, useState } from 'react';
import type { AgentMessage, JobDebugSnapshot, LoadState } from '../types/debug';

const POLL_INTERVAL_MS = 5000;

function isTerminal(status: string): boolean {
  return status === 'DONE' || status === 'FAILED';
}

function messageKey(m: AgentMessage): string {
  return `${m.timestamp}-${m.agent}-${m.status}-${m.message}`;
}

function dedupeMessages(existing: AgentMessage[], incoming: AgentMessage): AgentMessage[] {
  const key = messageKey(incoming);
  if (existing.some(m => messageKey(m) === key)) {
    return existing;
  }
  return [...existing, incoming];
}

type FetchResult =
  | { kind: 'ok'; snapshot: JobDebugSnapshot }
  | { kind: 'notFound' }
  | { kind: 'error'; message: string };

/**
 * Subscribe to the live debug snapshot of a job.
 *
 * - Mount: fetch /api/v1/jobs/:id/debug once (baseline snapshot).
 * - While non-terminal:
 *   - WebSocket to /ws/v1/agents/status/:id → live message updates (D12).
 *   - Polling is the WS-disconnect fallback (design.md §5.6): only starts
 *     after ws.onerror/onclose fires. While WS is healthy, no /debug polls
 *     are issued.
 * - Terminal: stop polling, close WS.
 *
 * StrictMode-safe: every effect run gets its own `cancelled` flag closure so
 * the first mount's in-flight fetch can't setState after cleanup.
 */
export function useJobDebug(jobId: string | undefined): LoadState {
  const [state, setState] = useState<LoadState>({ kind: 'loading' });

  useEffect(() => {
    if (!jobId) {
      setState({ kind: 'notFound' });
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let pollHandle: ReturnType<typeof setInterval> | null = null;

    const cleanup = () => {
      cancelled = true;
      if (pollHandle !== null) {
        clearInterval(pollHandle);
        pollHandle = null;
      }
      if (ws) {
        try { ws.close(); } catch { /* ignore */ }
        ws = null;
      }
    };

    async function fetchSnapshot(): Promise<FetchResult> {
      try {
        const res = await fetch(`/api/v1/jobs/${jobId}/debug`);
        if (res.status === 404) return { kind: 'notFound' };
        if (!res.ok) return { kind: 'error', message: `HTTP ${res.status}` };
        return { kind: 'ok', snapshot: (await res.json()) as JobDebugSnapshot };
      } catch (e) {
        return { kind: 'error', message: e instanceof Error ? e.message : String(e) };
      }
    }

    function openWebSocket() {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${protocol}//${window.location.host}/ws/v1/agents/status/${jobId}`;
      try {
        ws = new WebSocket(url);
      } catch {
        ws = null;
        return;
      }

      ws.onmessage = (event) => {
        if (cancelled) return;
        try {
          const data = JSON.parse(event.data) as AgentMessage;
          if (data.type === 'ping') return;
          setState(prev => {
            if (prev.kind !== 'loaded') return prev;
            return {
              ...prev,
              snapshot: {
                ...prev.snapshot,
                messages: dedupeMessages(prev.snapshot.messages, data),
              },
              isLive: true,
            };
          });
        } catch {
          // ignore malformed messages
        }
      };

      ws.onerror = () => {
        if (cancelled) return;
        setState(prev => prev.kind === 'loaded' ? { ...prev, isLive: false } : prev);
        startPolling();
      };

      ws.onclose = () => {
        if (cancelled) return;
        setState(prev => prev.kind === 'loaded' ? { ...prev, isLive: false } : prev);
        startPolling();
      };
    }

    function startPolling() {
      if (pollHandle !== null || cancelled) return;
      pollHandle = setInterval(async () => {
        if (cancelled) return;
        const result = await fetchSnapshot();
        if (cancelled) return;
        if (result.kind === 'notFound') {
          setState({ kind: 'notFound' });
          cleanup();
          return;
        }
        if (result.kind === 'error') {
          setState(prev => prev.kind === 'loaded' ? { ...prev, isLive: false } : prev);
          return;
        }
        const fresh = result.snapshot;
        setState(prev => {
          if (prev.kind !== 'loaded') {
            return { kind: 'loaded', snapshot: fresh, isLive: false };
          }
          // Preserve any WS-only messages newer than what the snapshot returned.
          const merged = fresh.messages.slice();
          for (const m of prev.snapshot.messages) {
            if (!merged.some(x => messageKey(x) === messageKey(m))) {
              merged.push(m);
            }
          }
          return {
            ...prev,
            snapshot: { ...fresh, messages: merged },
          };
        });
        if (isTerminal(fresh.status)) {
          cleanup();
        }
      }, POLL_INTERVAL_MS);
    }

    (async () => {
      const baseline = await fetchSnapshot();
      if (cancelled) return;
      if (baseline.kind === 'notFound') {
        setState({ kind: 'notFound' });
        return;
      }
      if (baseline.kind === 'error') {
        setState({ kind: 'error', message: baseline.message });
        return;
      }
      const fresh = baseline.snapshot;
      setState({ kind: 'loaded', snapshot: fresh, isLive: !isTerminal(fresh.status) });
      if (!isTerminal(fresh.status)) {
        // WS is primary; polling starts only when ws.onerror/onclose fires.
        openWebSocket();
      }
    })();

    return cleanup;
  }, [jobId]);

  return state;
}
