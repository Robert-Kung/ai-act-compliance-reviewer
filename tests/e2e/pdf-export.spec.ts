import { test, expect } from '@playwright/test';

const REPORT_FIXTURE = {
  job_id: 'pdf-test-job',
  summary: { high_risk: 1, medium_risk: 1, low_risk: 0, total_gaps: 2 },
  gaps: [
    {
      id: 'g1',
      severity: 'high',
      title: '透明度義務未揭露',
      description: '系統未向終端使用者揭露 AI 互動的事實。',
      suggestion: '依 Article 50(1) 加入「您正在與 AI 互動」的開場提示。',
      tags: ['transparency', 'article-50'],
      confidence: 0.92,
      references: [
        { node_id: 'art-50-1', text: 'Providers shall ensure that AI systems intended to interact directly with natural persons are designed and developed in such a way that the natural persons concerned are informed that they are interacting with an AI system...' },
      ],
    },
    {
      id: 'g2',
      severity: 'medium',
      title: '高風險分類資料保留期過短',
      description: '訓練資料保留 30 天，少於 Annex IV 要求的最短保留期。',
      suggestion: '將保留期延長至最少 6 個月。',
      tags: ['data-retention', 'annex-iv'],
      confidence: 0.71,
      references: [{ node_id: 'annex-iv-2c', text: 'A description of the data requirements...' }],
    },
  ],
};

test('Results page exposes an Export PDF button and triggers window.print', async ({ page }) => {
  // Stub the upload + report endpoints so we don't need a real LLM/KB stack.
  await page.route('**/api/v1/documents/analyze', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ job_id: 'pdf-test-job', status: 'QUEUED' }),
    });
  });
  await page.route('**/api/v1/reports/pdf-test-job', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(REPORT_FIXTURE),
    });
  });
  // Force AgentTrail's WebSocket to fail so it falls back to its timer simulation.
  await page.route('**/ws/v1/agents/status/**', async (route) => { await route.abort(); });

  // Spy on window.print before any page modules load.
  await page.addInitScript(() => {
    (window as unknown as { __printCalls: number }).__printCalls = 0;
    const orig = window.print;
    window.print = () => {
      (window as unknown as { __printCalls: number }).__printCalls += 1;
      try { orig?.call(window); } catch { /* headless print may no-op */ }
    };
  });

  await page.goto('/');

  // Drop a fake markdown file on the upload input.
  await page.setInputFiles('input[type="file"]', {
    name: 'test-spec.md',
    mimeType: 'text/markdown',
    buffer: Buffer.from('# Test System\n\nA chatbot.'),
  });

  // Click the analyze button that appears after a file is selected.
  await page.getByRole('button', { name: /Analyze with AI Act Agents/i }).click();

  // AgentTrail's timer-based fallback completes in ~6–10s, then HomeRoute renders SplitView.
  // CJK text content from the stubbed report appears in the gap card.
  await expect(page.getByText('透明度義務未揭露')).toBeVisible({ timeout: 30_000 });

  // Export PDF button is on the results page.
  const exportBtn = page.getByRole('button', { name: /Export report as PDF/i });
  await expect(exportBtn).toBeVisible();

  // Click triggers window.print at least once.
  await exportBtn.click();
  const printCalls = await page.evaluate(() => (window as unknown as { __printCalls: number }).__printCalls);
  expect(printCalls).toBeGreaterThan(0);
});
