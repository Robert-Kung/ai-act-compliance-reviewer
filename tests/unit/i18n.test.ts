import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import i18n, { resolveInitialLocale, setLocale } from '../../src/i18n';

function setNavigatorLanguage(lang: string) {
  Object.defineProperty(window.navigator, 'language', {
    value: lang,
    configurable: true,
  });
}

describe('resolveInitialLocale', () => {
  beforeEach(() => {
    localStorage.clear();
  });
  afterEach(() => {
    localStorage.clear();
    setNavigatorLanguage('en-US');
  });

  it('persisted explicit choice wins over navigator', () => {
    localStorage.setItem('lang', 'zh-Hant');
    setNavigatorLanguage('en-US');
    expect(resolveInitialLocale()).toBe('zh-Hant');

    localStorage.setItem('lang', 'en');
    setNavigatorLanguage('zh-TW');
    expect(resolveInitialLocale()).toBe('en');
  });

  it('ignores an invalid stored value and falls back to navigator', () => {
    localStorage.setItem('lang', 'fr');
    setNavigatorLanguage('zh-TW');
    expect(resolveInitialLocale()).toBe('zh-Hant');
  });

  it('maps navigator zh* → zh-Hant when no stored preference', () => {
    setNavigatorLanguage('zh-TW');
    expect(resolveInitialLocale()).toBe('zh-Hant');
    setNavigatorLanguage('zh');
    expect(resolveInitialLocale()).toBe('zh-Hant');
  });

  it('defaults to en for non-Chinese navigator with no stored preference', () => {
    setNavigatorLanguage('fr-FR');
    expect(resolveInitialLocale()).toBe('en');
  });
});

describe('<html lang> sync', () => {
  afterEach(async () => {
    await setLocale('en');
  });

  it('setLocale updates document.documentElement.lang and persists', async () => {
    await setLocale('zh-Hant');
    expect(document.documentElement.lang).toBe('zh-Hant');
    expect(localStorage.getItem('lang')).toBe('zh-Hant');
    expect(i18n.language).toBe('zh-Hant');

    await setLocale('en');
    expect(document.documentElement.lang).toBe('en');
    expect(localStorage.getItem('lang')).toBe('en');
  });

  it('loads the zh-Hant bundle so chrome keys resolve to Chinese', async () => {
    await setLocale('zh-Hant');
    expect(i18n.t('common.recentJobs')).toBe('近期任務');
    await setLocale('en');
    expect(i18n.t('common.recentJobs')).toBe('Recent Jobs');
  });
});
