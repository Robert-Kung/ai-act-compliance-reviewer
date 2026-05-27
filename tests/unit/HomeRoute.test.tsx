import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import HomeRoute from '../../src/routes/HomeRoute';

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/" element={<HomeRoute />} />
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

const VALID_REPORT = {
  job_id: 'job_done',
  summary: { high_risk: 1, medium_risk: 0, low_risk: 0, total_gaps: 1 },
  gaps: [
    {
      id: 'g1',
      severity: 'high',
      title: 'Missing transparency disclosure',
      description: 'desc',
      suggestion: 'sugg',
      tags: [],
      confidence: 0.9,
      references: [],
    },
  ],
  generated_at: '2026-05-26T15:00:00Z',
};

describe('HomeRoute with ?job_id=', () => {
  it('valid job_id skips upload stage and renders results UI', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(VALID_REPORT, 200));
    renderAt('/?job_id=job_done');

    await waitFor(() => {
      expect(screen.getByText('Compliance Gap Report')).toBeInTheDocument();
    });
    // Upload stage heading must not be present.
    expect(screen.queryByText('AI Act Compliance Reviewer')).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/reports/job_done');
  });

  it('invalid job_id shows fallback banner and lands on upload stage', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse({}, 404));
    renderAt('/?job_id=missing');

    await waitFor(() => {
      expect(screen.getByTestId('hydration-error')).toBeInTheDocument();
    });
    expect(screen.getByTestId('hydration-error').textContent).toContain('Report not found');
    expect(screen.getByText('AI Act Compliance Reviewer')).toBeInTheDocument();
  });

  it('no job_id renders upload stage without fetching reports', () => {
    renderAt('/');
    expect(screen.getByText('AI Act Compliance Reviewer')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
