import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import JobListRoute from '../../src/routes/JobListRoute';
import type { JobSummary } from '../../src/types/jobs';

function renderAt(path: string = '/jobs') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/jobs" element={<JobListRoute />} />
        <Route path="/" element={<div data-testid="home">home</div>} />
        <Route path="/jobs/:id" element={<div data-testid="debug">debug</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

function mockResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  globalThis.fetch = fetchMock as unknown as typeof fetch;
});

const JOBS: JobSummary[] = [
  {
    job_id: 'job_old',
    filename: 'old_contract.pdf',
    status: 'DONE',
    created_at: '2026-05-20T10:00:00Z',
    completed_at: '2026-05-20T10:05:00Z',
    gap_count: 5,
    error: null,
    language: 'en',
  },
  {
    job_id: 'job_new',
    filename: 'new_policy.docx',
    status: 'DONE',
    created_at: '2026-05-26T15:00:00Z',
    completed_at: '2026-05-26T15:05:00Z',
    gap_count: 12,
    error: null,
    language: 'en',
  },
  {
    job_id: 'job_fail',
    filename: 'broken.pdf',
    status: 'FAILED',
    created_at: '2026-05-22T09:00:00Z',
    completed_at: '2026-05-22T09:00:30Z',
    gap_count: null,
    error: 'rate limit exceeded',
    language: null,
  },
];

describe('JobListRoute', () => {
  it('renders rows in default desc order', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(JOBS, 200));
    renderAt();
    await waitFor(() => {
      expect(screen.getByTestId('job-row-job_new')).toBeInTheDocument();
    });
    const rows = screen.getAllByTestId(/^job-row-/);
    expect(rows.map(r => r.getAttribute('data-testid'))).toEqual([
      'job-row-job_new', 'job-row-job_fail', 'job-row-job_old',
    ]);
  });

  it('toggle sort reverses order', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(JOBS, 200));
    renderAt();
    await waitFor(() => screen.getByTestId('job-row-job_new'));
    await userEvent.click(screen.getByTestId('jobs-th-created'));
    const rows = screen.getAllByTestId(/^job-row-/);
    expect(rows.map(r => r.getAttribute('data-testid'))).toEqual([
      'job-row-job_old', 'job-row-job_fail', 'job-row-job_new',
    ]);
  });

  it('filename search filters rows case-insensitively', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(JOBS, 200));
    renderAt();
    await waitFor(() => screen.getByTestId('job-row-job_new'));
    await userEvent.type(screen.getByTestId('jobs-search'), 'CONTRACT');
    await waitFor(() => {
      expect(screen.queryByTestId('job-row-job_new')).not.toBeInTheDocument();
    });
    expect(screen.getByTestId('job-row-job_old')).toBeInTheDocument();
    expect(screen.queryByTestId('job-row-job_fail')).not.toBeInTheDocument();
  });

  it('refresh button re-fetches', async () => {
    fetchMock
      .mockResolvedValueOnce(mockResponse(JOBS, 200))
      .mockResolvedValueOnce(mockResponse([], 200));
    renderAt();
    await waitFor(() => screen.getByTestId('job-row-job_new'));
    await userEvent.click(screen.getByTestId('jobs-refresh'));
    await waitFor(() => {
      expect(screen.getByTestId('jobs-empty')).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('empty state renders when list is empty', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse([], 200));
    renderAt();
    await waitFor(() => {
      expect(screen.getByTestId('jobs-empty')).toBeInTheDocument();
    });
  });

  it('error state renders on fetch failure', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse({}, 500));
    renderAt();
    await waitFor(() => {
      expect(screen.getByTestId('jobs-error')).toBeInTheDocument();
    });
  });

  it('FAILED row reveals error inline when View Error clicked', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(JOBS, 200));
    renderAt();
    await waitFor(() => screen.getByTestId('job-row-job_fail'));
    expect(screen.queryByTestId('job-error-job_fail')).not.toBeInTheDocument();
    await userEvent.click(screen.getByTestId('view-error-job_fail'));
    expect(screen.getByTestId('job-error-job_fail')).toHaveTextContent('rate limit exceeded');
  });

  it('DONE row exposes both View Report and Debug links', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(JOBS, 200));
    renderAt();
    await waitFor(() => screen.getByTestId('job-row-job_new'));
    const viewReport = screen.getByTestId('view-report-job_new');
    const debug = screen.getByTestId('debug-job_new');
    expect(viewReport).toHaveAttribute('href', '/?job_id=job_new');
    expect(debug).toHaveAttribute('href', '/jobs/job_new');
  });
});
