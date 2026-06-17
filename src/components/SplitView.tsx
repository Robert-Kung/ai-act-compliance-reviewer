import { useState } from 'react';
import { CheckCircle, Info, ExternalLink, ArrowRight, Languages, Loader2 } from 'lucide-react';
import { motion } from 'motion/react';
import { useTranslation } from 'react-i18next';
import type { GapReport, Locale } from '../App';
import { formatDateTime } from '../i18n/format';
import PdfExportButton from './PdfExportButton';

interface Props {
  report?: GapReport | null;
  /** Active UI locale (the chrome language). */
  activeLocale?: Locale;
  /** True while a report translation request is in flight. */
  translating?: boolean;
  /** Translate the report to the given locale (explicit user action). */
  onTranslate?: (target: Locale) => void;
  /** Re-fetch the report in its original generation language. */
  onViewOriginal?: () => void;
}

/** Map a locale code to the langName resource key. */
function langKey(locale: string): string {
  return locale === 'zh-Hant' ? 'zhHant' : 'en';
}

export default function SplitView({ report, activeLocale = 'en', translating = false, onTranslate, onViewOriginal }: Props) {
  const { t, i18n } = useTranslation();
  const data = report || { job_id: '', summary: { high_risk: 0, medium_risk: 0, low_risk: 0, total_gaps: 0 }, gaps: [] };
  const [activeGapIdx, setActiveGapIdx] = useState(0);

  const activeGap = data.gaps[activeGapIdx];
  const activeRef = activeGap?.references?.[0];
  // Prefer the backend-recorded generation timestamp so re-renders (e.g. opening
  // the print dialog) don't shift the "Generated:" line.
  const generatedAt = data.generated_at ?? new Date().toISOString();
  const isMachineTranslated = !!data.machine_translated;
  // Offer translation only when the report's (known) generation language differs
  // from the active UI locale and it isn't already a machine translation.
  const canTranslate = !isMachineTranslated && !!data.language && data.language !== activeLocale;

  return (
    <div className="flex-1 flex flex-col md:flex-row overflow-hidden bg-bg h-full text-ink text-[14px] pdf-stack">
      {/* PDF-only header (printed at top of every page) */}
      <div className="pdf-only" aria-hidden="true">
        <div className="pdf-header">
          <div className="pdf-header-title">{t('report.pdfTitle')}</div>
          <div className="pdf-header-meta">
            {t('report.pdfGenerated', { date: formatDateTime(generatedAt, i18n.language) })}
            {data.job_id && <> · {t('report.pdfJob', { jobId: data.job_id })}</>}
          </div>
        </div>
      </div>

      {/* Left Panel: Compliance Report */}
      <div className="w-full md:w-1/2 flex flex-col border-b md:border-b-0 md:border-r border-line bg-bg h-1/2 md:h-full overflow-hidden">
        <div className="px-6 py-4 border-b border-line bg-card shrink-0 flex items-center justify-between">
            <div>
               <h2 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">{t('report.title')}</h2>
            </div>
            <div className="flex items-center gap-2">
                {data.summary.high_risk > 0 && (
                  <span className="hidden sm:inline-flex px-[8px] py-[4px] bg-[#fce8e8] text-[#a82a2a] font-semibold text-[10px] rounded-[100px] uppercase">{t('report.highRiskCount', { count: data.summary.high_risk })}</span>
                )}
                {data.summary.medium_risk > 0 && (
                  <span className="hidden sm:inline-flex px-[8px] py-[4px] bg-amber-50 text-amber-700 font-semibold text-[10px] rounded-[100px] uppercase">{t('report.warningCount', { count: data.summary.medium_risk })}</span>
                )}
                <PdfExportButton />
            </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4">
          {/* Machine-translation disclaimer (info-level, never red/amber). Shown
              on a translated copy; "View original" re-fetches the native report. */}
          {isMachineTranslated && (
            <div
              data-testid="mt-disclaimer"
              className="no-print flex items-start gap-2 p-3 rounded-[12px] bg-accent/10 text-accent border border-line text-[12px]"
            >
              <Info className="w-4 h-4 shrink-0 mt-0.5" />
              <div className="flex-1">
                <span>{t('mt.disclaimer')}</span>
                <button
                  type="button"
                  onClick={() => onViewOriginal?.()}
                  disabled={translating}
                  data-testid="mt-view-original"
                  className="ml-2 font-semibold underline hover:opacity-80 whitespace-nowrap bg-transparent border-0 p-0 cursor-pointer text-accent disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {t('mt.viewOriginal')} ↗
                </button>
              </div>
            </div>
          )}

          {/* Manual translate prompt: the report is in another language than the
              active UI locale. Translation fires ONLY on this explicit click;
              the button carries the loading/disabled state (rapid-click guard). */}
          {canTranslate && (
            <div
              data-testid="translate-banner"
              className="no-print flex items-center justify-between gap-3 p-3 rounded-[12px] bg-accent/10 text-accent border border-line text-[12px]"
            >
              <div className="flex items-center gap-2">
                <Languages className="w-4 h-4 shrink-0" />
                <span>{t('mt.bannerOriginal', { lang: t(`langName.${langKey(data.language!)}`) })}</span>
              </div>
              <button
                type="button"
                onClick={() => onTranslate?.(activeLocale)}
                disabled={translating}
                data-testid="translate-report"
                className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[100px] bg-accent text-white font-semibold hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {translating
                  ? <><Loader2 className="w-3.5 h-3.5 animate-spin" /> {t('mt.translating')}</>
                  : t('mt.translateTo', { lang: t(`langName.${langKey(activeLocale)}`) })}
              </button>
            </div>
          )}
          {data.gaps.map((item, idx) => (
            <div
                key={`${item.id}-${idx}`}
                onClick={() => setActiveGapIdx(idx)}
                className={`pdf-card pdf-avoid-break bg-card rounded-[24px] p-6 md:p-8 border transition-all cursor-pointer hover:shadow-[0_4px_20px_rgba(0,0,0,0.03)] ${activeGapIdx === idx ? 'border-accent shadow-[0_4px_20px_rgba(0,0,0,0.03)]' : 'border-line'}`}
            >
              <div className="flex justify-between items-start mb-6">
                 <div>
                    {item.severity === 'high' && <span className="px-[8px] py-[4px] bg-[#fce8e8] text-[#a82a2a] font-semibold text-[10px] rounded-[100px] uppercase inline-block mb-3">{t('report.highRiskFlag')}</span>}
                    {item.severity === 'medium' && <span className="px-[8px] py-[4px] bg-amber-50 text-amber-700 font-semibold text-[10px] rounded-[100px] uppercase inline-block mb-3">{t('report.warningFlag')}</span>}
                    {item.severity === 'low' && <span className="px-[8px] py-[4px] bg-blue-50 text-blue-700 font-semibold text-[10px] rounded-[100px] uppercase inline-block mb-3">{t('report.infoFlag')}</span>}
                    <h3 className="font-serif text-[28px] text-ink leading-tight mb-4">{item.title}</h3>
                 </div>
                 <div className="text-right">
                    <span className="text-[11px] text-muted block">{t('report.confidenceScore')}</span>
                    <div className="text-[18px] font-semibold text-accent">{(item.confidence * 100).toFixed(1)}%</div>
                 </div>
              </div>
              <p className="text-[14px] text-[#444] mb-6 leading-[1.6]">{item.description}</p>
                 
               <div className="bg-bg rounded-[12px] p-5 border border-dashed border-line">
                  <div className="flex items-center gap-2 mb-2">
                      <CheckCircle className="w-[14px] h-[14px] text-accent" />
                      <span className="text-[12px] font-semibold text-ink">{t('report.auditorRecommendation')}</span>
                  </div>
                  <p className="text-[13px] text-[#555]">{item.suggestion}</p>
               </div>
               
               <div className="mt-6 flex sm:items-center flex-col sm:flex-row justify-between gap-3">
                   <div className="flex flex-wrap gap-2">
                      {item.tags.map(tag => (
                          <span key={tag} className="px-2 py-1 bg-bg text-muted text-[10px] font-semibold rounded-[100px] border border-line uppercase">
                              {tag}
                          </span>
                      ))}
                   </div>
                   <button className={`no-print text-[12px] flex items-center gap-1 font-semibold bg-transparent border-0 self-end sm:self-auto ${activeGapIdx === idx ? 'text-accent' : 'text-muted group-hover:text-accent'}`}>
                      {t('report.viewLegalText')} <ArrowRight className="w-3 h-3" />
                   </button>
               </div>

               {/* PDF-only: inline all references under the gap */}
               {item.references && item.references.length > 0 && (
                 <div className="pdf-only pdf-references">
                   <div className="pdf-references-label">{t('report.references')}</div>
                   {item.references.map((ref, ridx) => (
                     <div key={ridx} className="pdf-reference-item">
                       <strong>{ref.node_id}</strong>: {ref.text}
                     </div>
                   ))}
                 </div>
               )}
            </div>
          ))}

          {/* PDF-only footer with disclaimer */}
          <div className="pdf-only pdf-footer">
            {t('report.pdfFooter')}
          </div>
        </div>
      </div>

      {/* Right Panel: AI Act Viewer (hidden in print) */}
      <div className="no-print w-full md:w-1/2 flex flex-col bg-card h-1/2 md:h-full overflow-hidden border-l border-line">
        <div className="px-6 py-4 border-b border-line bg-card shrink-0 flex items-center justify-between">
             <div className="flex items-center gap-2 text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">
                 <span>{t('report.source')}</span>
             </div>
             <a href="https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng" target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-[11px] text-accent hover:opacity-80 font-semibold uppercase bg-bg px-3 py-1.5 rounded-[100px] border border-line shadow-sm transition-colors cursor-pointer">
                {t('report.fullText')} <ExternalLink className="w-3 h-3" />
             </a>
        </div>
        
        <div className="flex-1 overflow-y-auto p-6 md:p-8 font-serif leading-[1.6] bg-[#fafafa]">
            <motion.div
                key={activeGapIdx}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3 }}
            >
                {activeRef ? (
                  <>
                    <div className="text-[12px] font-semibold text-accent mb-[12px] uppercase">{activeRef.node_id}</div>
                    {activeRef.text.split('\n\n').map((paragraph, i) => {
                        const isHighlight = i === 1; 
                        return (
                            <p key={i} className={`mb-6 text-[15px] text-[#333] leading-[1.6]`}>
                                {isHighlight ? (
                                    <>
                                      {paragraph.substring(0, Math.min(100, paragraph.length))}
                                      <span className="bg-[#fff8e1] border-b-2 border-[#ffd54f]">
                                        {paragraph.substring(100, Math.min(140, paragraph.length))}
                                      </span>
                                      {paragraph.substring(140)}
                                    </>
                                ) : paragraph}
                            </p>
                        );
                    })}
                    <div className="h-[1px] bg-line my-[24px]"></div>
                    <div className="text-[12px] font-semibold text-muted mb-[8px] uppercase">{t('report.referencedAppendices')}</div>
                    <div className="text-[13px] italic text-[#666] mb-[12px]">&rarr; {t('report.annexIV')}</div>
                    <div className="text-[13px] italic text-[#666]">&rarr; {t('report.annexIII')}</div>
                  </>
                ) : (
                  <div className="text-muted text-center py-12">
                    <p>{t('report.emptyState')}</p>
                  </div>
                )}
            </motion.div>
        </div>
      </div>
    </div>
  );
}
