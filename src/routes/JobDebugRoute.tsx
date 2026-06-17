import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Wifi, WifiOff } from 'lucide-react';
import Header from '../components/Header';
import PipelineGraph from '../components/debug/PipelineGraph';
import RetrievalView from '../components/debug/RetrievalView';
import MessageLog from '../components/debug/MessageLog';
import { useJobDebug } from '../hooks/useJobDebug';
import type { JobDebugSnapshot } from '../types/debug';

export default function JobDebugRoute() {
  const { job_id } = useParams<{ job_id: string }>();
  const { t } = useTranslation();
  const state = useJobDebug(job_id);

  return (
    <div className="min-h-screen bg-bg flex flex-col font-sans h-screen text-ink text-[14px]">
      <Header />

      <main className="flex-1 overflow-auto p-6">
        {state.kind === 'loading' && (
          <div data-testid="debug-loading" className="text-muted text-center py-12">
            {t('debug.loading')}
          </div>
        )}

        {state.kind === 'notFound' && (
          <div data-testid="debug-not-found" className="max-w-2xl mx-auto py-12 text-center">
            <h2 className="text-2xl font-serif text-ink mb-2">{t('debug.notFoundTitle')}</h2>
            <p className="text-muted">
              {t('debug.notFoundBody', { jobId: job_id })}
            </p>
          </div>
        )}

        {state.kind === 'error' && (
          <div data-testid="debug-error" className="max-w-2xl mx-auto py-12 text-center">
            <h2 className="text-2xl font-serif text-red-600 mb-2">{t('debug.errorTitle')}</h2>
            <p className="text-muted font-mono">{state.message}</p>
          </div>
        )}

        {state.kind === 'loaded' && (
          <LoadedView snapshot={state.snapshot} isLive={state.isLive} />
        )}
      </main>
    </div>
  );
}

function LoadedView({
  snapshot,
  isLive,
}: {
  snapshot: JobDebugSnapshot;
  isLive: boolean;
}) {
  const { t } = useTranslation();
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Header strip */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">{t('debug.eyebrow')}</div>
          <h2 className="text-2xl font-serif text-ink">
            {snapshot.filename}
            <span className="ml-2 text-[12px] font-sans text-muted font-mono">{snapshot.job_id}</span>
          </h2>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={snapshot.status} />
          <LiveBadge status={snapshot.status} isLive={isLive} />
        </div>
      </div>

      {snapshot.error && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-[12px] text-red-700">
          <div className="font-semibold mb-1">{t('debug.pipelineError')}</div>
          <div className="font-mono">{snapshot.error}</div>
        </div>
      )}

      {/* Pipeline graph */}
      <PipelineGraph
        messages={snapshot.messages}
        contextRetryCount={snapshot.context_retry_count}
      />

      {/* Intended purpose + system features summary */}
      <div className="grid md:grid-cols-2 gap-4">
        <div className="bg-bg border border-line rounded-xl p-4">
          <div className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted mb-1">{t('debug.intendedPurpose')}</div>
          <div className="text-[13px] text-ink">{snapshot.intended_purpose || <span className="text-muted">{t('debug.notYetExtracted')}</span>}</div>
        </div>
        <div className="bg-bg border border-line rounded-xl p-4">
          <div className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted mb-1">{t('debug.systemFeatures')}</div>
          {snapshot.system_features && snapshot.system_features.length > 0 ? (
            <ul className="text-[12px] text-ink space-y-0.5">
              {snapshot.system_features.slice(0, 10).map((f, i) => (
                <li key={i}>
                  <span className="font-semibold">{f.name}</span>
                  {f.risk_domain && <span className="text-muted"> · {f.risk_domain}</span>}
                </li>
              ))}
              {snapshot.system_features.length > 10 && (
                <li className="text-muted">{t('debug.andMore', { count: snapshot.system_features.length - 10 })}</li>
              )}
            </ul>
          ) : (
            <div className="text-muted text-[12px]">{t('debug.notYetExtracted')}</div>
          )}
        </div>
      </div>

      {/* Retrieval results */}
      <section>
        <h3 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted mb-2">{t('debug.retrievalResults')}</h3>
        <RetrievalView results={snapshot.retrieval_results} />
      </section>

      {/* Compliance gaps preview */}
      {snapshot.compliance_gaps && snapshot.compliance_gaps.length > 0 && (
        <section>
          <h3 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted mb-2">
            {t('debug.complianceGaps', { count: snapshot.compliance_gaps.length })}
          </h3>
          <div className="space-y-2">
            {snapshot.compliance_gaps.map((g, idx) => (
              <div key={`${g.id}-${idx}`} className="bg-bg border border-line rounded-lg p-3 text-[12px]">
                <div className="flex items-center gap-2 mb-1">
                  <SeverityChip severity={g.severity} />
                  <span className="font-semibold text-ink">{g.title}</span>
                </div>
                <div className="text-ink leading-snug">{g.description}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Message log */}
      <section>
        <h3 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted mb-2">{t('debug.messageLog')}</h3>
        <MessageLog messages={snapshot.messages} />
      </section>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const cls =
    status === 'DONE' ? 'bg-accent/10 text-accent' :
    status === 'FAILED' ? 'bg-red-100 text-red-700' :
    status === 'PROCESSING' ? 'bg-amber-50 text-amber-700' :
    'bg-bg text-muted';
  return (
    <span data-testid="debug-status-badge" className={`px-3 py-1 text-[11px] font-semibold uppercase rounded-full border border-line ${cls}`}>
      {status}
    </span>
  );
}

function LiveBadge({ status, isLive }: { status: string; isLive: boolean }) {
  const { t } = useTranslation();
  if (status === 'DONE' || status === 'FAILED') return null;
  return (
    <span
      data-testid="debug-live-indicator"
      data-live={isLive}
      className={`flex items-center gap-1 text-[11px] font-semibold uppercase ${isLive ? 'text-accent' : 'text-muted'}`}
    >
      {isLive ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
      {isLive ? t('debug.live') : t('debug.polling')}
    </span>
  );
}

function SeverityChip({ severity }: { severity: string }) {
  const cls =
    severity === 'high' ? 'bg-[#fce8e8] text-[#a82a2a]' :
    severity === 'medium' ? 'bg-amber-50 text-amber-700' :
    'bg-blue-50 text-blue-700';
  return (
    <span className={`px-2 py-0.5 text-[10px] font-semibold rounded-full uppercase ${cls}`}>{severity}</span>
  );
}
