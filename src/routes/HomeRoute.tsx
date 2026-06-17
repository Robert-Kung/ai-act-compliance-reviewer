import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Loader2 } from 'lucide-react';
import Header from '../components/Header';
import UploadArea from '../components/UploadArea';
import AgentTrail from '../components/AgentTrail';
import SplitView from '../components/SplitView';
import type { AppState, GapReport } from '../App';

export default function HomeRoute() {
  const { t, i18n } = useTranslation();
  const activeLocale = i18n.language === 'zh-Hant' ? 'zh-Hant' : 'en';
  const [searchParams, setSearchParams] = useSearchParams();
  const queryJobId = searchParams.get('job_id');

  const [appState, setAppState] = useState<AppState>('upload');
  const [jobId, setJobId] = useState<string | null>(null);
  const [report, setReport] = useState<GapReport | null>(null);
  const [translating, setTranslating] = useState(false);
  const [hydrationError, setHydrationError] = useState<string | null>(null);
  // `t` changes identity on every language switch; keep it in a ref so the
  // load effect (used only for error strings) does NOT re-run — and thus does
  // NOT clobber a manually-translated report — when the UI locale toggles.
  const tRef = useRef(t);
  tRef.current = t;

  // Deep-link: a ?job_id= shows that report's results.
  useEffect(() => {
    if (queryJobId) {
      setJobId(queryJobId);
      setAppState('results');
    }
  }, [queryJobId]);

  // Initial load: fetch the report in its ORIGINAL generation language (no
  // ?lang=). The UI-language toggle does NOT re-fetch — report translation is
  // an explicit user action (the Translate button), so this effect is not keyed
  // on activeLocale. Retries on 202 while the just-submitted report lags AgentTrail.
  useEffect(() => {
    if (appState !== 'results' || !jobId) return;
    let cancelled = false;
    let attempts = 0;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    const maxAttempts = 20;
    setReport(null);
    setHydrationError(null);
    const poll = () => {
      fetch(`/api/v1/reports/${encodeURIComponent(jobId)}`)
        .then(async res => {
          if (cancelled) return;
          if (res.status === 404) {
            setHydrationError(tRef.current('home.hydrationNotFound', { jobId }));
            setAppState('upload');
            return;
          }
          if (res.status === 202) {
            if (attempts < maxAttempts) { attempts++; retryTimer = setTimeout(poll, 3000); }
            return;
          }
          if (!res.ok) {
            setHydrationError(tRef.current('home.hydrationHttpError', { status: res.status }));
            setAppState('upload');
            return;
          }
          const data = await res.json();
          if (cancelled) return;
          if (data && Array.isArray(data.gaps)) {
            setReport(data);
          } else {
            setHydrationError(tRef.current('home.hydrationMalformed'));
            setAppState('upload');
          }
        })
        .catch(err => {
          if (cancelled) return;
          if (attempts < maxAttempts) { attempts++; retryTimer = setTimeout(poll, 3000); return; }
          setHydrationError(err instanceof Error ? err.message : String(err));
          setAppState('upload');
        });
    };
    poll();
    return () => {
      cancelled = true;
      if (retryTimer !== null) clearTimeout(retryTimer);
    };
  }, [jobId, appState]);

  // Explicit report-translation actions (manual button). `target` null → fetch
  // the original native report. The in-flight guard disables the button so
  // rapid clicks can't stack requests; the backend per-(job,locale) lock also
  // dedupes any that do overlap.
  const fetchReportInLocale = async (target: 'en' | 'zh-Hant' | null) => {
    if (!jobId || translating) return;
    setTranslating(true);
    try {
      const url = target
        ? `/api/v1/reports/${encodeURIComponent(jobId)}?lang=${target}`
        : `/api/v1/reports/${encodeURIComponent(jobId)}`;
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        if (data && Array.isArray(data.gaps)) setReport(data);
      }
    } finally {
      setTranslating(false);
    }
  };

  const handleUploadComplete = (newJobId: string) => {
    setJobId(newJobId);
    setAppState('processing');
  };

  const handleProcessingComplete = () => {
    // Job is DONE — entering 'results' triggers the report fetch effect.
    setAppState('results');
  };

  const resetApp = () => {
    setAppState('upload');
    setJobId(null);
    setReport(null);
    setHydrationError(null);
    if (queryJobId) {
      const next = new URLSearchParams(searchParams);
      next.delete('job_id');
      setSearchParams(next, { replace: true });
    }
  };

  return (
    <div className="min-h-screen bg-bg flex flex-col font-sans h-screen text-ink text-[14px]">
      <Header onReset={resetApp} />

      <main className="flex-1 flex flex-col overflow-hidden relative">
        {appState === 'upload' && (
          <div className="flex-1 overflow-y-auto w-full max-w-7xl mx-auto p-6 md:p-12 h-full">
             <div className="max-w-3xl mx-auto space-y-8 mt-4 md:mt-12">
               <div className="text-center space-y-4">
                  <h1 className="text-3xl md:text-5xl font-serif text-ink mb-2">{t('home.title')}</h1>
                  <p className="text-muted md:text-lg">{t('home.subtitle')}</p>
               </div>
               {hydrationError && (
                 <div
                   data-testid="hydration-error"
                   className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-[12px] text-amber-800"
                 >
                   {hydrationError}
                 </div>
               )}
               <UploadArea onUpload={handleUploadComplete} />
             </div>
          </div>
        )}

        {appState === 'processing' && (
          <div className="flex-1 overflow-y-auto p-6 bg-bg flex items-center h-full">
            <AgentTrail jobId={jobId} onComplete={handleProcessingComplete} />
          </div>
        )}

        {appState === 'results' && (
          report
            ? (
              <SplitView
                report={report}
                activeLocale={activeLocale}
                translating={translating}
                onTranslate={(target) => void fetchReportInLocale(target)}
                onViewOriginal={() => void fetchReportInLocale(null)}
              />
            )
            : (
              <div
                data-testid="report-loading"
                className="flex-1 flex flex-col items-center justify-center gap-3 text-muted p-6"
              >
                <Loader2 className="w-6 h-6 animate-spin text-accent" />
                <p className="text-[13px]">{t('report.loading')}</p>
              </div>
            )
        )}
      </main>
    </div>
  );
}
