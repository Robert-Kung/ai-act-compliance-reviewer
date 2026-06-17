// Types and API client for the jobs list endpoint.
// Mirrors backend app.models.JobSummary.

import type { JobStatus } from './debug';

export interface JobSummary {
  job_id: string;
  filename: string;
  status: JobStatus;
  created_at: string;
  completed_at: string | null;
  gap_count: number | null;
  error: string | null;
  language: string | null;
}

export async function fetchJobs(): Promise<JobSummary[]> {
  const res = await fetch('/api/v1/jobs');
  if (!res.ok) {
    throw new Error(`Failed to fetch jobs (HTTP ${res.status})`);
  }
  return (await res.json()) as JobSummary[];
}
