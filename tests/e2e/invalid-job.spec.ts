import { test, expect } from '@playwright/test';

test('GET /jobs/{nonexistent-id} surfaces a "Job not found" state', async ({ page }) => {
  await page.goto('/jobs/nonexistent-id-12345');
  await expect(page.getByRole('heading', { name: /Job not found/i })).toBeVisible();
  await expect(page.getByText('nonexistent-id-12345')).toBeVisible();
});
