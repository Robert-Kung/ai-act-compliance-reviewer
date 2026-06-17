import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { RefreshCw, FileText, Bug, AlertCircle, ChevronDown, ChevronUp } from 'lucide-react';
import Header from '../components/Header';
import { formatDateTime } from '../i18n/format';
import { fetchJobs, type JobSummary } from '../types/jobs';

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; jobs: JobSummary[] };

type SortDir = 'desc' | 'asc';

export default function JobListRoute() {
  const { t, i18n } = useTranslation();
  const [state, setState] = useState<LoadState>({ kind: 'loading' });
  const [query, setQuery] = useState('');
  const [sortDir, setSortDir] = useState<SortDir>('desc');
  const [expandedErrors, setExpandedErrors] = useState<Set<string>>(() => new Set());
  const requestSeqRef = useRef(0);

  const load = useCallback(async () => {
    const seq = ++requestSeqRef.current;
    setState({ kind: 'loading' });
    try {
      const jobs = await fetchJobs();
      if (seq !== requestSeqRef.current) return;
      setState({ kind: 'loaded', jobs });
    } catch (e) {
      if (seq !== requestSeqRef.current) return;
      setState({ kind: 'error', message: e instanceof Error ? e.message : String(e) });
    }
  }, []);

  const toggleError = useCallback((jobId: string) => {
    setExpandedErrors(prev => {
      const next = new Set(prev);
      if (next.has(jobId)) next.delete(jobId);
      else next.add(jobId);
      return next;
    });
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const visibleJobs = useMemo<JobSummary[]>(() => {
    if (state.kind !== 'loaded') return [];
    const q = query.trim().toLowerCase();
    const filtered = q
      ? state.jobs.filter(j => j.filename.toLowerCase().includes(q))
      : state.jobs;
    const sorted = filtered.slice().sort((a, b) => {
      const cmp = a.created_at.localeCompare(b.created_at);
      return sortDir === 'desc' ? -cmp : cmp;
    });
    return sorted;
  }, [state, query, sortDir]);

  return (
    <div className="min-h-screen bg-bg flex flex-col font-sans h-screen text-ink text-[14px]">
      <Header />
      <main className="flex-1 overflow-auto p-6">
        <div className="max-w-6xl mx-auto space-y-6">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <div className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">{t('jobs.eyebrow')}</div>
              <h2 className="text-2xl font-serif text-ink">{t('jobs.heading')}</h2>
            </div>
            <div className="flex items-center gap-3">
              <input
                data-testid="jobs-search"
                type="text"
                placeholder={t('jobs.searchPlaceholder')}
                value={query}
                onChange={e => setQuery(e.target.value)}
                className="px-3 py-2 text-[12px] border border-line rounded-lg bg-card focus:outline-none focus:ring-2 focus:ring-accent w-56"
              />
              <button
                data-testid="jobs-refresh"
                type="button"
                onClick={() => void load()}
                disabled={state.kind === 'loading'}
                className="flex items-center gap-1.5 px-3 py-2 text-[12px] font-semibold border border-line rounded-lg bg-card hover:bg-bg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                aria-label={t('jobs.refreshAria')}
              >
                <RefreshCw className={`w-3.5 h-3.5 ${state.kind === 'loading' ? 'animate-spin' : ''}`} />
                {t('common.refresh')}
              </button>
            </div>
          </div>

          {state.kind === 'loading' && (
            <div data-testid="jobs-loading" className="text-muted text-center py-12">
              {t('jobs.loading')}
            </div>
          )}

          {state.kind === 'error' && (
            <div data-testid="jobs-error" className="bg-red-50 border border-red-200 rounded-xl p-4 flex items-start justify-between gap-3">
              <div>
                <div className="font-semibold text-red-700 mb-1">{t('jobs.loadFailed')}</div>
                <div className="text-[12px] font-mono text-red-600">{state.message}</div>
              </div>
              <button
                type="button"
                onClick={() => void load()}
                className="px-3 py-1.5 text-[12px] font-semibold border border-red-300 text-red-700 rounded-lg hover:bg-red-100"
              >
                {t('common.retry')}
              </button>
            </div>
          )}

          {state.kind === 'loaded' && state.jobs.length === 0 && (
            <div data-testid="jobs-empty" className="text-center py-12 text-muted">
              <FileText className="w-10 h-10 mx-auto mb-3 opacity-40" />
              <div className="font-semibold text-ink mb-1">{t('jobs.emptyTitle')}</div>
              <div className="text-[12px]">{t('jobs.emptyHint')}</div>
            </div>
          )}

          {state.kind === 'loaded' && state.jobs.length > 0 && (
            <div className="bg-card border border-line rounded-xl overflow-hidden">
              <div className="overflow-x-auto">
              <table className="w-full text-[12px] min-w-[640px]">
                <thead className="bg-bg border-b border-line">
                  <tr>
                    <th
                      data-testid="jobs-th-created"
                      className="text-left px-4 py-3 font-semibold tracking-wider uppercase text-[10px] text-muted cursor-pointer select-none"
                      onClick={() => setSortDir(d => (d === 'desc' ? 'asc' : 'desc'))}
                    >
                      <span className="flex items-center gap-1">
                        {t('jobs.colCreated')}
                        {sortDir === 'desc' ? <ChevronDown className="w-3 h-3" /> : <ChevronUp className="w-3 h-3" />}
                      </span>
                    </th>
                    <th className="text-left px-4 py-3 font-semibold tracking-wider uppercase text-[10px] text-muted">{t('jobs.colFilename')}</th>
                    <th className="text-left px-4 py-3 font-semibold tracking-wider uppercase text-[10px] text-muted">{t('jobs.colStatus')}</th>
                    <th className="text-right px-4 py-3 font-semibold tracking-wider uppercase text-[10px] text-muted">{t('jobs.colGaps')}</th>
                    <th className="text-right px-4 py-3 font-semibold tracking-wider uppercase text-[10px] text-muted">{t('jobs.colActions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleJobs.length === 0 && (
                    <tr>
                      <td colSpan={5} className="text-center py-8 text-muted text-[12px]">
                        {t('jobs.noMatch', { query })}
                      </td>
                    </tr>
                  )}
                  {visibleJobs.map(job => {
                    const isErrorOpen = expandedErrors.has(job.job_id);
                    const onToggleError = () => toggleError(job.job_id);
                    return (
                      <Fragment key={job.job_id}>
                        <tr data-testid={`job-row-${job.job_id}`} className="border-b border-line last:border-b-0 hover:bg-bg/50">
                          <td className="px-4 py-3 font-mono text-[11px] text-muted whitespace-nowrap">
                            {formatDateTime(job.created_at, i18n.language)}
                          </td>
                          <td className="px-4 py-3 text-ink">
                            <div className="font-medium flex items-center gap-2">
                              <span>{job.filename}</span>
                              {/* Neutral language badge (gap-tag style, never severity palette);
                                  shown only when the row's generation language differs from the
                                  active UI locale — "this one needs translation if opened"
                                  (design Decision 11). Does NOT translate the row. */}
                              {job.language && job.language !== i18n.language && (
                                <span
                                  data-testid={`job-lang-${job.job_id}`}
                                  className="px-2 py-0.5 bg-bg text-muted border border-line rounded-full text-[10px] font-semibold uppercase"
                                >
                                  {job.language === 'zh-Hant' ? '中文' : 'EN'}
                                </span>
                              )}
                            </div>
                            <div className="text-[10px] font-mono text-muted">{job.job_id}</div>
                          </td>
                          <td className="px-4 py-3"><StatusBadge status={job.status} /></td>
                          <td className="px-4 py-3 text-right tabular-nums">
                            {job.gap_count !== null ? job.gap_count : <span className="text-muted">—</span>}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <RowActions job={job} isErrorOpen={isErrorOpen} onToggleError={onToggleError} />
                          </td>
                        </tr>
                        {isErrorOpen && job.error && (
                          <tr data-testid={`job-error-${job.job_id}`}>
                            <td colSpan={5} className="px-4 py-3 bg-red-50 border-b border-line">
                              <div className="text-[11px] font-semibold text-red-700 mb-1">{t('jobs.pipelineError')}</div>
                              <div className="text-[12px] font-mono text-red-600 whitespace-pre-wrap">{job.error}</div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

function RowActions({
  job,
  isErrorOpen,
  onToggleError,
}: {
  job: JobSummary;
  isErrorOpen: boolean;
  onToggleError: () => void;
}) {
  const { t } = useTranslation();
  if (job.status === 'DONE') {
    return (
      <div className="flex justify-end gap-2">
        <Link
          data-testid={`view-report-${job.job_id}`}
          to={`/?job_id=${encodeURIComponent(job.job_id)}`}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold border border-line rounded-md bg-bg hover:bg-card transition-colors"
        >
          <FileText className="w-3 h-3" />
          {t('jobs.viewReport')}
        </Link>
        <Link
          data-testid={`debug-${job.job_id}`}
          to={`/jobs/${encodeURIComponent(job.job_id)}`}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold border border-line rounded-md bg-bg hover:bg-card transition-colors"
        >
          <Bug className="w-3 h-3" />
          {t('common.debug')}
        </Link>
      </div>
    );
  }

  if (job.status === 'FAILED') {
    return (
      <div className="flex justify-end gap-2">
        <button
          data-testid={`view-error-${job.job_id}`}
          type="button"
          onClick={onToggleError}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold border border-red-300 text-red-700 rounded-md bg-red-50 hover:bg-red-100 transition-colors"
          aria-expanded={isErrorOpen}
        >
          <AlertCircle className="w-3 h-3" />
          {isErrorOpen ? t('jobs.hideError') : t('jobs.viewError')}
        </button>
        <Link
          data-testid={`debug-${job.job_id}`}
          to={`/jobs/${encodeURIComponent(job.job_id)}`}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold border border-line rounded-md bg-bg hover:bg-card transition-colors"
        >
          <Bug className="w-3 h-3" />
          {t('common.debug')}
        </Link>
      </div>
    );
  }

  return (
    <div className="flex justify-end">
      <Link
        data-testid={`debug-${job.job_id}`}
        to={`/jobs/${encodeURIComponent(job.job_id)}`}
        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold border border-line rounded-md bg-bg hover:bg-card transition-colors"
      >
        <Bug className="w-3 h-3" />
        {t('common.debug')}
      </Link>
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
    <span data-testid="job-status-badge" className={`px-2 py-0.5 text-[10px] font-semibold uppercase rounded-full border border-line ${cls}`}>
      {status}
    </span>
  );
}

