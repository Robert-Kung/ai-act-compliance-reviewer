import { useTranslation } from 'react-i18next';
import { setLocale, type Locale } from '../i18n';

const SEGMENTS: Array<{ locale: Locale; label: string; ariaKey: 'toChinese' | 'toEnglish' }> = [
  { locale: 'zh-Hant', label: '中', ariaKey: 'toChinese' },
  { locale: 'en', label: 'EN', ariaKey: 'toEnglish' },
];

/**
 * Segmented `中 / EN` language toggle (design Decision 10). radiogroup of two
 * aria-pressed buttons; active segment filled `bg-accent text-white`. Labels in
 * their own script (no flags); aria-labels are in English.
 */
export default function LanguageToggle() {
  const { t, i18n } = useTranslation();
  const active = (i18n.language === 'zh-Hant' ? 'zh-Hant' : 'en') as Locale;

  return (
    <div
      role="radiogroup"
      aria-label="Language"
      data-testid="language-toggle"
      className="inline-flex items-center rounded-[100px] border border-line bg-bg p-0.5 shadow-sm"
    >
      {SEGMENTS.map(({ locale, label, ariaKey }) => {
        const isActive = active === locale;
        return (
          <button
            key={locale}
            type="button"
            role="radio"
            aria-checked={isActive}
            aria-pressed={isActive}
            aria-label={t(`langToggle.${ariaKey}`)}
            data-testid={`lang-${locale}`}
            onClick={() => { if (!isActive) void setLocale(locale); }}
            className={`px-3 py-1 rounded-[100px] text-[12px] font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
              isActive ? 'bg-accent text-white' : 'text-muted hover:text-ink'
            }`}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}
