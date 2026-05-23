import { useEffect, useRef, useState } from 'react';
import type { AgentMessage, JobDebugSnapshot, LoadState } from '../types/debug';

const POLL_INTERVAL_MS = 5000;

function isTerminal(status: string): boolean {
  return status === 'DONE' || status === 'FAILED';
}

function dedupeMessages(existing: AgentMessage[], incoming: AgentMessage): AgentMessage[] {
  const key = `${incoming.timestamp}-${incoming.agent}-${incoming.status}-${incoming.message}`;
  if (existing.some(m => `${m.timestamp}-${m.agent}-${m.status}-${m.message}` === key)) {
    return existing;
  }
  return [...existing, incoming];
}

/**
 * Subscribe to the live debug snapshot of a job.
 *
 * - Mount: fetch /api/v1/jobs/:id/debug once (baseline snapshot).
 * - While non-terminal:
 *   - WebSocket to /ws/v1/agents/status/:id → live message updates (D12).
 *   - Poll /api/v1/jobs/:id/debug every 5s for state-field updates that aren't
 *     broadcast over WS (system_features, retrieval_results, etc.) — also acts
 *     as the WS-disconnect fallback per design.md §5.6.
 * - Terminal: stop polling, close WS, one final fetch to capture the last state.
 */
export function useJobDebug(jobId: string | undefined): LoadState {
  const [state, setState] = useState<LoadState>({ kind: 'loading' });
  const wsRef = useRef<WebSocket | null>(null);
  const pollRef = useRef<number | null>(null);
  const cancelledRef = useRef(false);

  useEffect(() => {
    cancelledRef.current = false;
    if (!jobId) {
      setState({ kind: 'notFound' });
      return;
    }

    const cleanup = () => {
      cancelledRef.current = true;
      if (pollRef.current !== null) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
      if (wsRef.current) {
        try { wsRef.current.close(); } catch { /* ignore */ }
        wsRef.current = null;
      }
    };

    async function fetchSnapshot(): Promise<JobDebugSnapshot | 'notFound' | { error: string }> {
      try {
        const res = await fetch(`/api/v1/jobs/${jobId}/debug`);
        if (res.status === 404) return 'notFound';
        if (!res.ok) return { error: `HTTP ${res.status}` };
        return (await res.json()) as JobDebugSnapshot;
      } catch (e) {
        return { error: e instanceof Error ? e.message : String(e) };
      }
    }

    function openWebSocket(initial: JobDebugSnapshot) {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${protocol}//${window.location.host}/ws/v1/agents/status/${jobId}`;
      let ws: WebSocket;
      try {
        ws = new WebSocket(url);
      } catch {
        return; // fall back to polling only
      }
      wsRef.current = ws;

      ws.onmessage = (event) => {
        if (cancelledRef.current) return;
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
        if (cancelledRef.current) return;
        setState(prev => prev.kind === 'loaded' ? { ...prev, isLive: false } : prev);
      };

      ws.onclose = () => {
        if (cancelledRef.current) return;
        setState(prev => prev.kind === 'loaded' ? { ...prev, isLive: false } : prev);
      };

      // Note: status confirmed from `initial` — we only open WS for non-terminal jobs.
      void initial;
    }

    function startPolling() {
      if (pollRef.current !== null) return;
      pollRef.current = window.setInterval(async () => {
        if (cancelledRef.current) return;
        const result = await fetchSnapshot();
        if (cancelledRef.current) return;
        if (result === 'notFound') {
          setState({ kind: 'notFound' });
          cleanup();
          return;
        }
        if ('error' in result) {
          // transient — keep current state but mark not-live
          setState(prev => prev.kind === 'loaded' ? { ...prev, isLive: false } : prev);
          return;
        }
        setState(prev => {
          if (prev.kind !== 'loaded') {
            return { kind: 'loaded', snapshot: result, isLive: true };
          }
          // Preserve any WS-only messages newer than what the snapshot returned.
          const merged = result.messages.slice();
          for (const m of prev.snapshot.messages) {
            const key = `${m.timestamp}-${m.agent}-${m.status}-${m.message}`;
            if (!merged.some(x => `${x.timestamp}-${x.agent}-${x.status}-${x.message}` === key)) {
              merged.push(m);
            }
          }
          return {
            ...prev,
            snapshot: { ...result, messages: merged },
          };
        });
        if (isTerminal(result.status)) {
          cleanup();
        }
      }, POLL_INTERVAL_MS) as unknown as number;
    }

    (async () => {
      const baseline = await fetchSnapshot();
      if (cancelledRef.current) return;
      if (baseline === 'notFound') {
        setState({ kind: 'notFound' });
        return;
      }
      if ('error' in baseline) {
        setState({ kind: 'error', message: baseline.error });
        return;
      }
      setState({ kind: 'loaded', snapshot: baseline, isLive: !isTerminal(baseline.status) });
      if (!isTerminal(baseline.status)) {
        openWebSocket(baseline);
        startPolling();
      }
    })();

    return cleanup;
  }, [jobId]);

  return state;
}
