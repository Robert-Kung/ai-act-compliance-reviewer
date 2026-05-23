import { useState } from 'react';
import { AlertTriangle, CheckCircle, Info, ExternalLink, MessageSquareWarning, ArrowRight, Scale } from 'lucide-react';
import { motion } from 'motion/react';
import type { GapReport } from '../App';
import PdfExportButton from './PdfExportButton';

interface Props {
  report?: GapReport | null;
}

export default function SplitView({ report }: Props) {
  const data = report || { job_id: '', summary: { high_risk: 0, medium_risk: 0, low_risk: 0, total_gaps: 0 }, gaps: [] };
  const [activeGapIdx, setActiveGapIdx] = useState(0);

  const activeGap = data.gaps[activeGapIdx];
  const activeRef = activeGap?.references?.[0];
  const generatedAt = new Date().toISOString();

  return (
    <div className="flex-1 flex flex-col md:flex-row overflow-hidden bg-bg h-full text-ink text-[14px] pdf-stack">
      {/* PDF-only header (printed at top of every page) */}
      <div className="pdf-only" aria-hidden="true">
        <div style={{ borderBottom: '2px solid #5a5a40', paddingBottom: '12px', marginBottom: '20px' }}>
          <div style={{ fontFamily: 'Georgia, serif', fontSize: '20px', fontWeight: 'bold', color: '#2a2a24' }}>AI Act Guardian — Compliance Gap Report</div>
          <div style={{ fontSize: '11px', color: '#666', marginTop: '4px' }}>
            Generated: {generatedAt} {data.job_id && <>· Job: {data.job_id}</>}
          </div>
        </div>
      </div>

      {/* Left Panel: Compliance Report */}
      <div className="w-full md:w-1/2 flex flex-col border-b md:border-b-0 md:border-r border-line bg-bg h-1/2 md:h-full overflow-hidden">
        <div className="px-6 py-4 border-b border-line bg-card shrink-0 flex items-center justify-between">
            <div>
               <h2 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">Compliance Gap Report</h2>
            </div>
            <div className="flex items-center gap-2">
                {data.summary.high_risk > 0 && (
                  <span className="hidden sm:inline-flex px-[8px] py-[4px] bg-[#fce8e8] text-[#a82a2a] font-semibold text-[10px] rounded-[100px] uppercase">{data.summary.high_risk} High Risk</span>
                )}
                {data.summary.medium_risk > 0 && (
                  <span className="hidden sm:inline-flex px-[8px] py-[4px] bg-amber-50 text-amber-700 font-semibold text-[10px] rounded-[100px] uppercase">{data.summary.medium_risk} Warning</span>
                )}
                <PdfExportButton />
            </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4">
          {data.gaps.map((item, idx) => (
            <div
                key={item.id}
                onClick={() => setActiveGapIdx(idx)}
                className={`pdf-card pdf-avoid-break bg-card rounded-[24px] p-6 md:p-8 border transition-all cursor-pointer hover:shadow-[0_4px_20px_rgba(0,0,0,0.03)] ${activeGapIdx === idx ? 'border-accent shadow-[0_4px_20px_rgba(0,0,0,0.03)]' : 'border-line'}`}
            >
              <div className="flex justify-between items-start mb-6">
                 <div>
                    {item.severity === 'high' && <span className="px-[8px] py-[4px] bg-[#fce8e8] text-[#a82a2a] font-semibold text-[10px] rounded-[100px] uppercase inline-block mb-3">High Risk Flag</span>}
                    {item.severity === 'medium' && <span className="px-[8px] py-[4px] bg-amber-50 text-amber-700 font-semibold text-[10px] rounded-[100px] uppercase inline-block mb-3">Warning Flag</span>}
                    {item.severity === 'low' && <span className="px-[8px] py-[4px] bg-blue-50 text-blue-700 font-semibold text-[10px] rounded-[100px] uppercase inline-block mb-3">Info Flag</span>}
                    <h3 className="font-serif text-[28px] text-ink leading-tight mb-4">{item.title}</h3>
                 </div>
                 <div className="text-right">
                    <span className="text-[11px] text-muted block">Confidence Score</span>
                    <div className="text-[18px] font-semibold text-accent">{(item.confidence * 100).toFixed(1)}%</div>
                 </div>
              </div>
              <p className="text-[14px] text-[#444] mb-6 leading-[1.6]">{item.description}</p>
                 
               <div className="bg-bg rounded-[12px] p-5 border border-dashed border-line">
                  <div className="flex items-center gap-2 mb-2">
                      <CheckCircle className="w-[14px] h-[14px] text-accent" />
                      <span className="text-[12px] font-semibold text-ink">Auditor Recommendation</span>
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
                      View Legal Text <ArrowRight className="w-3 h-3" />
                   </button>
               </div>

               {/* PDF-only: inline all references under the gap */}
               {item.references && item.references.length > 0 && (
                 <div className="pdf-only" style={{ marginTop: '16px', paddingTop: '12px', borderTop: '1px dashed #ccc' }}>
                   <div style={{ fontSize: '11px', fontWeight: 600, textTransform: 'uppercase', color: '#666', marginBottom: '6px' }}>References</div>
                   {item.references.map((ref, ridx) => (
                     <div key={ridx} style={{ fontSize: '12px', color: '#333', marginBottom: '6px' }}>
                       <strong>{ref.node_id}</strong>: {ref.text}
                     </div>
                   ))}
                 </div>
               )}
            </div>
          ))}

          {/* PDF-only footer with disclaimer */}
          <div className="pdf-only" style={{ marginTop: '24px', paddingTop: '12px', borderTop: '1px solid #ddd', fontSize: '10px', color: '#666', textAlign: 'center' }}>
            For informational purposes only — not legal advice.
          </div>
        </div>
      </div>

      {/* Right Panel: AI Act Viewer (hidden in print) */}
      <div className="no-print w-full md:w-1/2 flex flex-col bg-card h-1/2 md:h-full overflow-hidden border-l border-line">
        <div className="px-6 py-4 border-b border-line bg-card shrink-0 flex items-center justify-between">
             <div className="flex items-center gap-2 text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">
                 <span>Source: EU AI Act (2024)</span>
             </div>
             <a href="https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng" target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-[11px] text-accent hover:opacity-80 font-semibold uppercase bg-bg px-3 py-1.5 rounded-[100px] border border-line shadow-sm transition-colors cursor-pointer">
                Full Text <ExternalLink className="w-3 h-3" />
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
                    <div className="text-[12px] font-semibold text-muted mb-[8px] uppercase">Referenced Appendices</div>
                    <div className="text-[13px] italic text-[#666] mb-[12px]">&rarr; Annex IV: Technical Documentation</div>
                    <div className="text-[13px] italic text-[#666]">&rarr; Annex III: High-Risk AI Categories</div>
                  </>
                ) : (
                  <div className="text-muted text-center py-12">
                    <p>Select a compliance gap to view the referenced legal text.</p>
                  </div>
                )}
            </motion.div>
        </div>
      </div>
    </div>
  );
}
