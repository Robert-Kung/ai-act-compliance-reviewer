import { test, expect } from '@playwright/test';

// A report generated in English; the backend returns a machine-translated copy
// when ?lang=zh-Hant is requested. We intercept the report endpoint so the test
// is self-contained (no live LLM / pipeline).
const EN_REPORT = {
  job_id: 'job_i18n',
  language: 'en',
  machine_translated: false,
  source_language: null,
  summary: { high_risk: 1, medium_risk: 0, low_risk: 0, total_gaps: 1 },
  gaps: [{
    id: 'gap-01', severity: 'high', title: 'Missing transparency notice',
    description: 'No Article 50 disclosure.', suggestion: 'Add a notice.',
    tags: ['transparency'], confidence: 0.9, references: [],
  }],
  generated_at: '2026-05-26T15:00:00Z',
};

const ZH_REPORT = {
  ...EN_REPORT,
  language: 'zh-Hant',
  machine_translated: true,
  source_language: 'en',
  gaps: [{ ...EN_REPORT.gaps[0], title: '缺少透明度告知', description: '未依第 50 條揭露。', suggestion: '新增告知。' }],
};

test.describe('language toggle', () => {
  test.beforeEach(async ({ page }) => {
    // The original report is generated in English. ?lang=zh-Hant returns the
    // machine-translated copy; no ?lang= (or lang=en) returns the original.
    await page.route('**/api/v1/reports/**', route => {
      const isZh = route.request().url().includes('lang=zh-Hant');
      route.fulfill({ status: 200, body: JSON.stringify(isZh ? ZH_REPORT : EN_REPORT) });
    });
  });

  test('UI toggle switches chrome instantly; report translation is an explicit button', async ({ page }) => {
    await page.goto('/?job_id=job_i18n');

    // English report loads; no disclaimer; matching locale → no translate banner.
    await expect(page.getByText('Compliance Gap Report')).toBeVisible();
    await expect(page.getByText('Missing transparency notice')).toBeVisible();
    await expect(page.getByTestId('mt-disclaimer')).toHaveCount(0);
    await expect(page.getByTestId('translate-banner')).toHaveCount(0);

    // Switch UI language to Chinese — chrome flips instantly, <html lang> updates,
    // but the REPORT stays English (no auto-translate); a translate banner appears.
    await page.getByTestId('lang-zh-Hant').click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'zh-Hant');
    await expect(page.getByText('合規缺口報告')).toBeVisible();           // chrome zh
    await expect(page.getByText('Missing transparency notice')).toBeVisible(); // report still en
    await expect(page.getByTestId('translate-banner')).toBeVisible();
    await expect(page.getByTestId('mt-disclaimer')).toHaveCount(0);

    // Explicitly translate the report.
    await page.getByTestId('translate-report').click();
    await expect(page.getByText('缺少透明度告知')).toBeVisible();          // report now zh
    await expect(page.getByTestId('mt-disclaimer')).toBeVisible();
    await expect(page.getByTestId('translate-banner')).toHaveCount(0);

    // Regression: toggling the UI language back to EN must NOT clobber the
    // translated report (it must not silently re-fetch the original). Chrome
    // flips to English, but the translated zh report + disclaimer persist.
    await page.getByTestId('lang-en').click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');
    await expect(page.getByText('缺少透明度告知')).toBeVisible();
    await expect(page.getByTestId('mt-disclaimer')).toBeVisible();

    // View original → re-fetch the native English report. UI is now English too,
    // so the report matches the locale: no disclaimer and no translate banner.
    await page.getByTestId('mt-view-original').click();
    await expect(page.getByText('Missing transparency notice')).toBeVisible();
    await expect(page.getByTestId('mt-disclaimer')).toHaveCount(0);
    await expect(page.getByTestId('translate-banner')).toHaveCount(0);

    // UI-language choice persists across reload (English), report loads original.
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');
    await expect(page.getByText('Missing transparency notice')).toBeVisible();
    await expect(page.getByTestId('mt-disclaimer')).toHaveCount(0);
  });
});
