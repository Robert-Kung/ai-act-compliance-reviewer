import { ShieldAlert, History } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import LanguageToggle from './LanguageToggle';

interface HeaderProps {
  /** Reset callback for the home route. Optional — other routes navigate home instead. */
  onReset?: () => void;
}

export default function Header({ onReset }: HeaderProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const { t } = useTranslation();

  const handleLogoClick = () => {
    if (location.pathname === '/') {
      onReset?.();
    } else {
      navigate('/');
    }
  };

  return (
    <header className="bg-card border-b border-line px-8 h-16 flex items-center justify-between shrink-0 z-10 w-full relative">
      <button
        type="button"
        onClick={handleLogoClick}
        aria-label={t('common.returnHome')}
        className="flex items-center gap-3 cursor-pointer group bg-transparent border-0 p-0 m-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded-lg"
      >
        <div className="bg-accent p-2 rounded-lg text-white shadow-sm transition-colors opacity-90 group-hover:opacity-100">
          <ShieldAlert className="w-5 h-5" />
        </div>
        <span className="font-serif italic font-bold text-[20px] text-accent tracking-[-0.5px]">
          AI Act Guardian
        </span>
      </button>

      <div className="flex items-center gap-4 text-[12px] font-semibold">
        <Link
          to="/jobs"
          data-testid="nav-recent-jobs"
          className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-muted hover:text-ink hover:bg-bg transition-colors uppercase tracking-wider"
        >
          <History className="w-3.5 h-3.5" />
          {t('common.recentJobs')}
        </Link>
        <LanguageToggle />
        <span className="px-[10px] py-[10px] sm:px-[20px] bg-bg text-accent rounded-[100px] border border-line flex items-center gap-2 shadow-sm uppercase tracking-wider">
          <span className="w-2 h-2 rounded-full bg-[#d4a017] shadow-[0_0_8px_rgba(212,160,23,0.4)] animate-pulse"></span>
          {/* Status is ambient — collapse to its dot on narrow widths (Decision 10). */}
          <span className="hidden sm:inline">{t('common.systemOnline')}</span>
        </span>
      </div>
    </header>
  );
}
