import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import Header from '../components/Header';
import UploadArea from '../components/UploadArea';
import AgentTrail from '../components/AgentTrail';
import SplitView from '../components/SplitView';
import type { AppState, GapReport } from '../App';

export default function HomeRoute() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryJobId = searchParams.get('job_id');

  const [appState, setAppState] = useState<AppState>('upload');
  const [jobId, setJobId] = useState<string | null>(null);
  const [report, setReport] = useState<GapReport | null>(null);
  const [hydrationError, setHydrationError] = useState<string | null>(null);

  // Hydrate from ?job_id= on mount: fetch the report and jump to results.
  useEffect(() => {
    if (!queryJobId) return;
    let cancelled = false;
    setAppState('results');
    setJobId(queryJobId);
    setReport(null);
    setHydrationError(null);
    fetch(`/api/v1/reports/${encodeURIComponent(queryJobId)}`)
      .then(async res => {
        if (cancelled) return;
        if (res.status === 404) {
          setHydrationError(`Report not found for job ${queryJobId}. The server may have restarted.`);
          setAppState('upload');
          return;
        }
        if (!res.ok) {
          setHydrationError(`Failed to load report (HTTP ${res.status}).`);
          setAppState('upload');
          return;
        }
        const data = await res.json();
        if (cancelled) return;
        if (data && Array.isArray(data.gaps)) {
          setReport(data);
        } else {
          setHydrationError('Report payload was malformed.');
          setAppState('upload');
        }
      })
      .catch(err => {
        if (cancelled) return;
        setHydrationError(err instanceof Error ? err.message : String(err));
        setAppState('upload');
      });
    return () => { cancelled = true; };
  }, [queryJobId]);

  const handleUploadComplete = (newJobId: string) => {
    setJobId(newJobId);
    setAppState('processing');
  };

  const handleProcessingComplete = () => {
    if (jobId) {
      let attempts = 0;
      const maxAttempts = 20;
      const poll = () => {
        fetch(`/api/v1/reports/${jobId}`)
          .then(res => res.ok ? res.json() : null)
          .then(data => {
            if (data && Array.isArray(data.gaps)) {
              setReport(data);
            } else if (attempts < maxAttempts) {
              attempts++;
              setTimeout(poll, 3000);
            }
          })
          .catch(() => {
            if (attempts < maxAttempts) { attempts++; setTimeout(poll, 3000); }
          });
      };
      poll();
    }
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
                  <h1 className="text-3xl md:text-5xl font-serif text-ink mb-2">AI Act Compliance Reviewer</h1>
                  <p className="text-muted md:text-lg">Multi-Agent workflow for identifying system architecture gaps against EU AI Act requirements.</p>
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
          <SplitView report={report} />
        )}
      </main>
    </div>
  );
}
