// Locale-aware date/number formatting via the Intl APIs, keyed to the active
// UI locale (design Decision 9). Maps our locale codes to BCP-47 tags Intl
// understands.

const INTL_LOCALE: Record<string, string> = {
  en: 'en-US',
  'zh-Hant': 'zh-Hant-TW',
};

function intlLocale(locale: string): string {
  return INTL_LOCALE[locale] ?? locale;
}

/** Format an ISO timestamp for display in the active locale. Falls back to the
 *  raw string for unparseable input. */
export function formatDateTime(iso: string, locale: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat(intlLocale(locale), {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }).format(d);
  } catch {
    return iso;
  }
}

/** Format a number for display in the active locale. */
export function formatNumber(n: number, locale: string): string {
  try {
    return new Intl.NumberFormat(intlLocale(locale)).format(n);
  } catch {
    return String(n);
  }
}
