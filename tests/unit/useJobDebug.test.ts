import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import { useJobDebug } from '../../src/hooks/useJobDebug';
import type { JobDebugSnapshot } from '../../src/types/debug';

// Mirror of POLL_INTERVAL_MS in src/hooks/useJobDebug.ts. Update both if the
// hook's interval changes.
const POLL_INTERVAL_MS_FOR_TEST = 5000;

function snapshot(overrides: Partial<JobDebugSnapshot> = {}): JobDebugSnapshot {
  return {
    job_id: 'j1',
    filename: 'spec.md',
    status: 'PROCESSING',
    created_at: '2026-05-23T11:00:00Z',
    completed_at: null,
    error: null,
    system_features: null,
    intended_purpose: null,
    retrieval_results: null,
    compliance_gaps: null,
    final_report: null,
    current_step: null,
    iteration_count: 0,
    context_retry_count: 0,
    messages: [],
    ...overrides,
  };
}

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  readyState = 1;
  url: string;
  closeCalled = false;
  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }
  emit(msg: object) {
    this.onmessage?.({ data: JSON.stringify(msg) } as MessageEvent);
  }
  close() {
    this.closeCalled = true;
    this.onclose?.({} as CloseEvent);
  }
}

const fetchMock = vi.fn();

function mockResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

beforeEach(() => {
  fetchMock.mockReset();
  FakeWebSocket.instances.length = 0;
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  (globalThis as unknown as { WebSocket: typeof FakeWebSocket }).WebSocket = FakeWebSocket;
});

afterEach(() => {
  vi.useRealTimers();
});

describe('useJobDebug', () => {
  it('returns loading then loaded snapshot for a terminal (DONE) job and does NOT open WebSocket', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'DONE' }), 200),
    );
    const { result } = renderHook(() => useJobDebug('j1'));
    expect(result.current.kind).toBe('loading');
    await waitFor(() => expect(result.current.kind).toBe('loaded'));
    if (result.current.kind === 'loaded') {
      expect(result.current.snapshot.status).toBe('DONE');
      expect(result.current.isLive).toBe(false);
    }
    expect(FakeWebSocket.instances.length).toBe(0);
  });

  it('opens a WebSocket for non-terminal jobs and merges incoming messages', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING' }), 200),
    );
    const { result } = renderHook(() => useJobDebug('j1'));
    await waitFor(() => expect(result.current.kind).toBe('loaded'));
    await waitFor(() => expect(FakeWebSocket.instances.length).toBe(1));

    act(() => {
      FakeWebSocket.instances[0].emit({
        agent: 'System_Analyzer',
        status: 'DONE',
        message: 'extracted 3 features',
        timestamp: '2026-05-23T11:01:00Z',
      });
    });
    await waitFor(() => {
      if (result.current.kind !== 'loaded') throw new Error('not loaded');
      expect(result.current.snapshot.messages).toHaveLength(1);
    });
    if (result.current.kind === 'loaded') {
      expect(result.current.snapshot.messages[0].message).toBe('extracted 3 features');
      expect(result.current.isLive).toBe(true);
    }
  });

  it('marks isLive=false when the WebSocket closes', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING' }), 200),
    );
    const { result } = renderHook(() => useJobDebug('j1'));
    await waitFor(() => expect(FakeWebSocket.instances.length).toBe(1));
    act(() => {
      FakeWebSocket.instances[0].close();
    });
    await waitFor(() => {
      if (result.current.kind !== 'loaded') throw new Error('not loaded');
      expect(result.current.isLive).toBe(false);
    });
  });

  it('returns notFound on a 404 baseline fetch', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse({}, 404));
    const { result } = renderHook(() => useJobDebug('missing'));
    await waitFor(() => expect(result.current.kind).toBe('notFound'));
  });

  it('returns error on a 5xx baseline fetch', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse({}, 500));
    const { result } = renderHook(() => useJobDebug('boom'));
    await waitFor(() => expect(result.current.kind).toBe('error'));
  });

  it('ignores ping messages from the WebSocket', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING' }), 200),
    );
    const { result } = renderHook(() => useJobDebug('j1'));
    await waitFor(() => expect(FakeWebSocket.instances.length).toBe(1));
    act(() => {
      FakeWebSocket.instances[0].emit({ type: 'ping' });
    });
    if (result.current.kind === 'loaded') {
      expect(result.current.snapshot.messages).toHaveLength(0);
    }
  });

  it('does NOT poll while the WebSocket is healthy', async () => {
    // Baseline fetch + WS open. Polling must not fire even after waiting.
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING' }), 200),
    );
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderHook(() => useJobDebug('j1'));
    await vi.waitFor(() => expect(FakeWebSocket.instances.length).toBe(1));
    // Advance well past the 5s polling interval — no second fetch should happen
    // while ws is up.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(15_000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('falls back to polling after the WebSocket closes', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING' }), 200),
    );
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { result } = renderHook(() => useJobDebug('j1'));
    await vi.waitFor(() => expect(FakeWebSocket.instances.length).toBe(1));

    // Queue the snapshot the poll will fetch after WS dies.
    fetchMock.mockResolvedValueOnce(
      mockResponse(
        snapshot({
          status: 'PROCESSING',
          intended_purpose: 'updated via polling',
        }),
        200,
      ),
    );

    act(() => {
      FakeWebSocket.instances[0].close(); // triggers startPolling
    });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS_FOR_TEST + 50);
    });

    await vi.waitFor(() => {
      if (result.current.kind !== 'loaded') throw new Error('not loaded');
      expect(result.current.snapshot.intended_purpose).toBe('updated via polling');
    });
    // Baseline + one poll tick.
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('dedupes a message that arrives via WS and is later included in the polled snapshot', async () => {
    const wsMsg = {
      agent: 'System_Analyzer',
      status: 'DONE',
      message: 'extracted 1 feature',
      timestamp: '2026-05-23T11:01:00Z',
      duration_ms: 4200,
    };
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING' }), 200),
    );
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { result } = renderHook(() => useJobDebug('j1'));
    await vi.waitFor(() => expect(FakeWebSocket.instances.length).toBe(1));

    // WS delivers the message first.
    act(() => {
      FakeWebSocket.instances[0].emit(wsMsg);
    });
    await vi.waitFor(() => {
      if (result.current.kind !== 'loaded') throw new Error('not loaded');
      expect(result.current.snapshot.messages).toHaveLength(1);
    });

    // Then WS dies; polled snapshot already contains the same message.
    fetchMock.mockResolvedValueOnce(
      mockResponse(snapshot({ status: 'PROCESSING', messages: [wsMsg] }), 200),
    );
    act(() => {
      FakeWebSocket.instances[0].close();
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS_FOR_TEST + 50);
    });

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    if (result.current.kind === 'loaded') {
      expect(result.current.snapshot.messages).toHaveLength(1);
    }
  });
});
