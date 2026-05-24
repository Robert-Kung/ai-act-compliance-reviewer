import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import JobDebugRoute from '../../src/routes/JobDebugRoute';
import type { JobDebugSnapshot } from '../../src/types/debug';

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/jobs/:job_id" element={<JobDebugRoute />} />
      </Routes>
    </MemoryRouter>,
  );
}

const DONE_SNAPSHOT: JobDebugSnapshot = {
  job_id: 'job_done',
  filename: 'spec.md',
  status: 'DONE',
  created_at: '2026-05-23T11:00:00Z',
  completed_at: '2026-05-23T11:05:00Z',
  error: null,
  system_features: [{ name: 'LLM' }],
  intended_purpose: 'customer support',
  retrieval_results: null,
  compliance_gaps: null,
  final_report: null,
  current_step: 'done',
  iteration_count: 1,
  context_retry_count: 0,
  messages: [],
};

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
  globalThis.fetch = fetchMock as unknown as typeof fetch;
});

afterEach(() => {
  vi.useRealTimers();
});

describe('JobDebugRoute', () => {
  it('shows loading then loaded snapshot on a 200 response', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(DONE_SNAPSHOT, 200),
    );
    renderAt('/jobs/job_done');
    expect(screen.getByTestId('debug-loading')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId('debug-status-badge')).toHaveTextContent('DONE');
    });
    expect(screen.getByText('spec.md')).toBeInTheDocument();
    expect(screen.getByText('customer support')).toBeInTheDocument();
  });

  it('shows not-found state on a 404 response', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse({}, 404));
    renderAt('/jobs/nonexistent');
    await waitFor(() => {
      expect(screen.getByTestId('debug-not-found')).toBeInTheDocument();
    });
  });

  it('shows error state on a 5xx response', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse({}, 500));
    renderAt('/jobs/broken');
    await waitFor(() => {
      expect(screen.getByTestId('debug-error')).toBeInTheDocument();
    });
    expect(screen.getByTestId('debug-error').textContent).toContain('HTTP 500');
  });

  it('shows error state on a network failure', async () => {
    fetchMock.mockRejectedValueOnce(new Error('boom'));
    renderAt('/jobs/offline');
    await waitFor(() => {
      expect(screen.getByTestId('debug-error')).toBeInTheDocument();
    });
    expect(screen.getByTestId('debug-error').textContent).toContain('boom');
  });

  it('renders the empty-state retrieval view when retrieval_results is null', async () => {
    fetchMock.mockResolvedValueOnce(
      mockResponse(DONE_SNAPSHOT, 200),
    );
    renderAt('/jobs/job_done');
    await waitFor(() => {
      expect(screen.getByTestId('retrieval-empty')).toBeInTheDocument();
    });
  });
});
