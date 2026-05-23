import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import Header from '../components/Header';

type LoadState =
  | { kind: 'loading' }
  | { kind: 'notFound' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; snapshot: Record<string, unknown> };

export default function JobDebugRoute() {
  const { job_id } = useParams<{ job_id: string }>();
  const [state, setState] = useState<LoadState>({ kind: 'loading' });

  useEffect(() => {
    if (!job_id) {
      setState({ kind: 'notFound' });
      return;
    }
    let cancelled = false;
    fetch(`/api/v1/jobs/${job_id}/debug`)
      .then(async res => {
        if (cancelled) return;
        if (res.status === 404) {
          setState({ kind: 'notFound' });
          return;
        }
        if (!res.ok) {
          setState({ kind: 'error', message: `HTTP ${res.status}` });
          return;
        }
        const snapshot = await res.json();
        setState({ kind: 'loaded', snapshot });
      })
      .catch(err => {
        if (cancelled) return;
        setState({ kind: 'error', message: err instanceof Error ? err.message : String(err) });
      });
    return () => { cancelled = true; };
  }, [job_id]);

  return (
    <div className="min-h-screen bg-bg flex flex-col font-sans h-screen text-ink text-[14px]">
      <Header onReset={() => { /* no-op until Lane C makes onReset optional */ }} />

      <main className="flex-1 overflow-auto p-6">
        {state.kind === 'loading' && (
          <div className="text-muted text-center py-12">Loading job debug snapshot...</div>
        )}
        {state.kind === 'notFound' && (
          <div className="max-w-2xl mx-auto py-12 text-center">
            <h2 className="text-2xl font-serif text-ink mb-2">Job not found</h2>
            <p className="text-muted">No job with id <code className="font-mono">{job_id}</code> exists in the store.</p>
          </div>
        )}
        {state.kind === 'error' && (
          <div className="max-w-2xl mx-auto py-12 text-center">
            <h2 className="text-2xl font-serif text-red-600 mb-2">Error loading debug snapshot</h2>
            <p className="text-muted font-mono">{state.message}</p>
          </div>
        )}
        {state.kind === 'loaded' && (
          <div className="max-w-5xl mx-auto">
            <h2 className="text-2xl font-serif text-ink mb-4">Job Debug — {job_id}</h2>
            <pre className="bg-card border border-line rounded-lg p-4 text-[12px] overflow-auto">
              {JSON.stringify(state.snapshot, null, 2)}
            </pre>
          </div>
        )}
      </main>
    </div>
  );
}
