import { test, expect } from '@playwright/test';

const RUNNING_SNAPSHOT = {
  job_id: 'job_live_test',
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
  current_step: 'analyzing',
  iteration_count: 0,
  context_retry_count: 0,
  messages: [],
};

const DONE_SNAPSHOT = {
  ...RUNNING_SNAPSHOT,
  status: 'DONE',
  completed_at: '2026-05-23T11:05:00Z',
  system_features: [{ name: 'LLM Chat Engine' }],
  intended_purpose: 'customer support',
  current_step: 'done',
  messages: [
    {
      agent: 'System_Analyzer',
      status: 'DONE',
      message: 'Extracted 1 feature',
      timestamp: '2026-05-23T11:01:00Z',
      duration_ms: 4200,
    },
  ],
};

test('JobDebugRoute renders pipeline graph and reflects state transitions', async ({ page }) => {
  let callCount = 0;
  await page.route('**/api/v1/jobs/job_live_test/debug', async (route) => {
    callCount += 1;
    const body = callCount === 1 ? RUNNING_SNAPSHOT : DONE_SNAPSHOT;
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
  // Abort WS so the hook falls back to polling cleanly.
  await page.route('**/ws/v1/agents/status/**', async (route) => { await route.abort(); });

  await page.goto('/jobs/job_live_test');

  // Pipeline section appears with all 4 agent labels (proves PipelineGraph mounted).
  await expect(page.getByRole('heading', { name: /LangGraph Pipeline/i })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('System Analyzer').first()).toBeAttached();
  await expect(page.getByText('Legal Retriever').first()).toBeAttached();
  await expect(page.getByText('Compliance Auditor').first()).toBeAttached();
  await expect(page.getByText('Report Synthesizer').first()).toBeAttached();

  // D12 signal: after the 5s polling tick, the second /debug fetch returns DONE_SNAPSHOT
  // which carries a message with duration_ms 4200. The PipelineGraph re-renders with "4.2s"
  // in the System Analyzer card — this is the live-update we want to prove.
  await expect(page.getByText('4.2s').first()).toBeAttached({ timeout: 20_000 });

  // The "customer support" intended_purpose from DONE_SNAPSHOT also appears.
  await expect(page.getByText('customer support')).toBeVisible();
});
