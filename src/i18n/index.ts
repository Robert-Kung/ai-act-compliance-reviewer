import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from './locales/en.json';

export const SUPPORTED_LOCALES = ['en', 'zh-Hant'] as const;
export type Locale = (typeof SUPPORTED_LOCALES)[number];

const STORAGE_KEY = 'lang';

function isLocale(v: string | null | undefined): v is Locale {
  return v === 'en' || v === 'zh-Hant';
}

/**
 * Resolve the initial locale synchronously (no first-paint flash of the wrong
 * choice): a persisted explicit choice wins; otherwise map `navigator.language`
 * `zh*` → `zh-Hant`, else `en`.
 */
export function resolveInitialLocale(): Locale {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (isLocale(stored)) return stored;
  } catch {
    /* localStorage unavailable (SSR / privacy mode) — fall through */
  }
  const nav = (typeof navigator !== 'undefined' && navigator.language) || 'en';
  return nav.toLowerCase().startsWith('zh') ? 'zh-Hant' : 'en';
}

// `en` ships in the main bundle (default + fallback, no flash for the common
// case). `zh-Hant` is code-split and fetched on demand so the inactive locale
// isn't shipped eagerly (design Decision 9).
const loadedBundles = new Set<string>(['en']);

export async function ensureBundle(lng: Locale): Promise<void> {
  if (loadedBundles.has(lng)) return;
  if (lng === 'zh-Hant') {
    const mod = await import('./locales/zh-Hant.json');
    i18n.addResourceBundle('zh-Hant', 'translation', mod.default, true, true);
    loadedBundles.add('zh-Hant');
  }
}

const initialLocale = resolveInitialLocale();

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en } },
  lng: initialLocale,
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
  returnNull: false,
});

function applyLocaleSideEffects(lng: string): void {
  try {
    localStorage.setItem(STORAGE_KEY, lng);
  } catch {
    /* ignore */
  }
  if (typeof document !== 'undefined' && document.documentElement) {
    document.documentElement.lang = lng;
  }
}

i18n.on('languageChanged', applyLocaleSideEffects);

// Apply the resolved choice on first load (sets <html lang>, persists), and
// fetch the zh-Hant bundle if that's the active locale.
applyLocaleSideEffects(initialLocale);
if (initialLocale === 'zh-Hant') {
  void ensureBundle('zh-Hant').then(() => i18n.changeLanguage('zh-Hant'));
}

/** Change the active locale, loading its (possibly code-split) bundle first. */
export async function setLocale(lng: Locale): Promise<void> {
  await ensureBundle(lng);
  await i18n.changeLanguage(lng);
}

export default i18n;
