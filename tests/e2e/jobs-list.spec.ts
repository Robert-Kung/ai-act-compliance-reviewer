import { test, expect } from '@playwright/test';

const FIXTURE = [
  {
    job_id: 'job_done_recent',
    filename: 'q3-architecture.pdf',
    status: 'DONE',
    created_at: '2026-05-26T14:30:00Z',
    completed_at: '2026-05-26T14:35:00Z',
    gap_count: 12,
    error: null,
  },
  {
    job_id: 'job_done_old',
    filename: 'legacy-contract.pdf',
    status: 'DONE',
    created_at: '2026-05-20T09:00:00Z',
    completed_at: '2026-05-20T09:04:00Z',
    gap_count: 3,
    error: null,
  },
  {
    job_id: 'job_failed',
    filename: 'malformed.docx',
    status: 'FAILED',
    created_at: '2026-05-22T11:00:00Z',
    completed_at: '2026-05-22T11:00:08Z',
    gap_count: null,
    error: 'OpenAI rate limit exceeded after 3 retries.',
  },
  {
    job_id: 'job_running',
    filename: 'wip-policy.md',
    status: 'PROCESSING',
    created_at: '2026-05-27T11:30:00Z',
    completed_at: null,
    gap_count: null,
    error: null,
  },
];

test.describe('/jobs page', () => {
  test('empty state renders when no jobs', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify([]) }),
    );
    await page.goto('/jobs');
    await expect(page.getByTestId('jobs-empty')).toBeVisible();
    await expect(page.getByText('No jobs yet')).toBeVisible();
  });

  test('renders rows in desc order by default', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify(FIXTURE) }),
    );
    await page.goto('/jobs');

    await expect(page.getByTestId('job-row-job_running')).toBeVisible();
    await expect(page.getByTestId('job-row-job_done_recent')).toBeVisible();
    await expect(page.getByTestId('job-row-job_failed')).toBeVisible();
    await expect(page.getByTestId('job-row-job_done_old')).toBeVisible();

    // Order should be desc by created_at: running(05-27) > done_recent(05-26) > failed(05-22) > done_old(05-20)
    const rows = await page.locator('[data-testid^="job-row-"]').all();
    const ids = await Promise.all(rows.map(r => r.getAttribute('data-testid')));
    expect(ids).toEqual([
      'job-row-job_running',
      'job-row-job_done_recent',
      'job-row-job_failed',
      'job-row-job_done_old',
    ]);
  });

  test('filename search filters rows case-insensitively', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify(FIXTURE) }),
    );
    await page.goto('/jobs');
    await page.getByTestId('jobs-search').fill('LEGACY');
    await expect(page.getByTestId('job-row-job_done_old')).toBeVisible();
    await expect(page.getByTestId('job-row-job_done_recent')).toBeHidden();
    await expect(page.getByTestId('job-row-job_failed')).toBeHidden();
  });

  test('toggle Created header reverses sort', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify(FIXTURE) }),
    );
    await page.goto('/jobs');
    await page.getByTestId('jobs-th-created').click();
    const rows = await page.locator('[data-testid^="job-row-"]').all();
    const ids = await Promise.all(rows.map(r => r.getAttribute('data-testid')));
    expect(ids).toEqual([
      'job-row-job_done_old',
      'job-row-job_failed',
      'job-row-job_done_recent',
      'job-row-job_running',
    ]);
  });

  test('FAILED row reveals error inline on View Error', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify(FIXTURE) }),
    );
    await page.goto('/jobs');
    await expect(page.getByTestId('job-error-job_failed')).toBeHidden();
    await page.getByTestId('view-error-job_failed').click();
    await expect(page.getByTestId('job-error-job_failed')).toBeVisible();
    await expect(
      page.getByTestId('job-error-job_failed').getByText(/rate limit exceeded/i),
    ).toBeVisible();
  });

  test('Header nav link navigates from home to /jobs', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify(FIXTURE) }),
    );
    await page.goto('/');
    await page.getByTestId('nav-recent-jobs').click();
    await expect(page).toHaveURL(/\/jobs$/);
    await expect(page.getByText('Job History')).toBeVisible();
  });

  test('DONE row View Report deep-links to home with ?job_id=', async ({ page }) => {
    await page.route('**/api/v1/jobs', route =>
      route.fulfill({ status: 200, body: JSON.stringify(FIXTURE) }),
    );
    // Mock the reports endpoint so HomeRoute hydration succeeds.
    await page.route('**/api/v1/reports/job_done_recent', route =>
      route.fulfill({
        status: 200,
        body: JSON.stringify({
          job_id: 'job_done_recent',
          summary: { high_risk: 5, medium_risk: 4, low_risk: 3, total_gaps: 12 },
          gaps: [
            {
              id: 'g1',
              severity: 'high',
              title: 'Missing transparency disclosure',
              description: 'AI system outputs must include AI-generated label.',
              suggestion: 'Add user-facing label per Article 50.',
              tags: ['art-50'],
              confidence: 0.9,
              references: [],
            },
          ],
          generated_at: '2026-05-26T14:35:00Z',
        }),
      }),
    );
    await page.goto('/jobs');
    await page.getByTestId('view-report-job_done_recent').click();
    await expect(page).toHaveURL(/\/\?job_id=job_done_recent$/);
    // Assert on the rendered gap content (unique) rather than the header
    // text "Compliance Gap Report" which appears in both the visible header
    // and a print-only header (would trip strict-mode multi-match).
    await expect(page.getByText('Missing transparency disclosure')).toBeVisible();
  });
});
