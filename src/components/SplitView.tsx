import { useState } from 'react';
import { AlertTriangle, CheckCircle, Info, ExternalLink, MessageSquareWarning, ArrowRight, Scale } from 'lucide-react';
import { motion } from 'motion/react';
import type { GapReport } from '../App';

const MOCK_REPORT: GapReport = {
  job_id: 'mock',
  summary: { high_risk: 1, medium_risk: 1, low_risk: 1, total_gaps: 3 },
  gaps: [
    {
      id: 'gap-01',
      severity: 'high',
      title: 'Missing Transparency Disclaimer (Article 50)',
      description: 'The architecture indicates the use of an LLM for conversational interface but lacks a mechanism to explicitly inform end-users they are interacting with an AI system.',
      suggestion: 'Implement a mandatory disclaimer banner at the start of the chat session, e.g., "Hi, I am an AI assistant."',
      tags: ['Transparency', 'Chatbots', 'Article 50'],
      confidence: 0.942,
      references: [{ node_id: 'art-50-1', text: 'Article 50: Transparency obligations for providers and deployers of certain AI systems\n\n1. Providers shall ensure that AI systems intended to interact directly with natural persons are designed and developed in such a way that the natural persons concerned are informed that they are interacting with an AI system, unless this is obvious from the point of view of a reasonable natural person who is reasonably well-informed, observant and circumspect, taking into account the circumstances and the context of use.\n\n2. Providers of AI systems, including GPAI systems, generating synthetic audio, image, video or text content, shall ensure that the outputs of the AI system are marked in a machine-readable format and detectable as artificially generated or manipulated.' }]
    },
    {
      id: 'gap-02',
      severity: 'medium',
      title: 'Emotion Recognition in Workplace (Prohibited Risk Check)',
      description: 'Voice-to-text module is integrated. Ensure no latent emotion recognition algorithms are active, as this constitutes a prohibited AI practice in workplace contexts under Article 5(1)(f).',
      suggestion: 'Add an explicit configuration in the ASR module to disable voice-stress or emotion detection metadata extraction.',
      tags: ['Prohibited', 'Emotion Recognition', 'Article 5'],
      confidence: 0.87,
      references: [{ node_id: 'art-5-f', text: 'Article 5: Prohibited AI Practices\n\n1. The following AI practices shall be prohibited:\n\n(f) the placing on the market, the putting into service for this specific purpose, or the use of AI systems to infer emotions of a natural person in the areas of workplace and education institutions, except where the use of the AI system is intended to be put in place or into the market for medical or safety reasons.\n\n...' }]
    },
    {
      id: 'gap-03',
      severity: 'low',
      title: 'Human Oversight Logging (Article 14)',
      description: 'Though the system has "No Direct Decision Making," interactions should be logged to allow for periodic human oversight if the AI generates harmful content.',
      suggestion: 'Document the data retention policy for chat logs and ensure human reviewers have administrative access.',
      tags: ['Oversight', 'Logging', 'Article 14'],
      confidence: 0.78,
      references: [{ node_id: 'art-14-2', text: 'Article 14: Human Oversight\n\n1. High-risk AI systems shall be designed and developed in such a way, including with appropriate human-machine interface tools, that they can be effectively overseen by natural persons during the period in which the AI system is in use.\n\n2. Human oversight shall aim at preventing or minimising the risks to health, safety or fundamental rights that may emerge when a high-risk AI system is used in accordance with its intended purpose or under conditions of reasonably foreseeable misuse...' }]
    }
  ],
};

interface Props {
  report?: GapReport | null;
}

export default function SplitView({ report }: Props) {
  const data = report || MOCK_REPORT;
  const [activeGapIdx, setActiveGapIdx] = useState(0);

  const activeGap = data.gaps[activeGapIdx];
  const activeRef = activeGap?.references?.[0];

  return (
    <div className="flex-1 flex flex-col md:flex-row overflow-hidden bg-bg h-full text-ink text-[14px]">
      {/* Left Panel: Compliance Report */}
      <div className="w-full md:w-1/2 flex flex-col border-b md:border-b-0 md:border-r border-line bg-bg h-1/2 md:h-full overflow-hidden">
        <div className="px-6 py-4 border-b border-line bg-card shrink-0 flex items-center justify-between">
            <div>
               <h2 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">Compliance Gap Report</h2>
            </div>
            <div className="hidden sm:flex items-center gap-2">
                {data.summary.high_risk > 0 && (
                  <span className="px-[8px] py-[4px] bg-[#fce8e8] text-[#a82a2a] font-semibold text-[10px] rounded-[100px] uppercase">{data.summary.high_risk} High Risk</span>
                )}
                {data.summary.medium_risk > 0 && (
                  <span className="px-[8px] py-[4px] bg-amber-50 text-amber-700 font-semibold text-[10px] rounded-[100px] uppercase">{data.summary.medium_risk} Warning</span>
                )}
            </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4">
          {data.gaps.map((item, idx) => (
            <div 
                key={item.id} 
                onClick={() => setActiveGapIdx(idx)}
                className={`bg-card rounded-[24px] p-6 md:p-8 border transition-all cursor-pointer hover:shadow-[0_4px_20px_rgba(0,0,0,0.03)] ${activeGapIdx === idx ? 'border-accent shadow-[0_4px_20px_rgba(0,0,0,0.03)]' : 'border-line'}`}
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
                   <button className={`text-[12px] flex items-center gap-1 font-semibold bg-transparent border-0 self-end sm:self-auto ${activeGapIdx === idx ? 'text-accent' : 'text-muted group-hover:text-accent'}`}>
                      View Legal Text <ArrowRight className="w-3 h-3" />
                   </button>
               </div>
            </div>
          ))}
        </div>
      </div>

      {/* Right Panel: AI Act Viewer */}
      <div className="w-full md:w-1/2 flex flex-col bg-card h-1/2 md:h-full overflow-hidden border-l border-line">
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
