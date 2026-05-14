import { useState, useEffect } from 'react';
import { Bot, Search, Scale, FileSignature, CheckCircle2, Loader2 } from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';

const AGENTS = [
  { id: 'analyzer', name: 'System Analyzer Agent', role: 'Deconstruct architecture specs', icon: Bot, color: 'text-blue-600', bg: 'bg-blue-100' },
  { id: 'retriever', name: 'Legal Retriever Agent', role: 'Query AI Act vectors', icon: Search, color: 'text-indigo-600', bg: 'bg-indigo-100' },
  { id: 'auditor', name: 'Compliance Auditor', role: 'Gap analysis & risk mapping', icon: Scale, color: 'text-amber-600', bg: 'bg-amber-100' },
  { id: 'synthesizer', name: 'Report Synthesizer', role: 'Generate final compliance report', icon: FileSignature, color: 'text-emerald-600', bg: 'bg-emerald-100' },
];

export default function AgentTrail({ onComplete }: { onComplete: () => void }) {
  const [currentStep, setCurrentStep] = useState(0);

  useEffect(() => {
    let timeout: NodeJS.Timeout;
    
    const runProcess = () => {
      if (currentStep < AGENTS.length) {
        timeout = setTimeout(() => {
          setCurrentStep(prev => prev + 1);
        }, 1500 + Math.random() * 1000); // 1.5 - 2.5s per step
      } else if (currentStep === AGENTS.length) {
         timeout = setTimeout(() => {
             onComplete();
         }, 800)
      }
    };

    runProcess();
    return () => clearTimeout(timeout);
  }, [currentStep, onComplete]);

  return (
    <div className="w-full max-w-2xl mx-auto p-4 md:p-8">
      <div className="mb-10 text-center">
        <h2 className="text-[28px] font-serif text-ink mb-2">Multi-Agent Workflow Initialized</h2>
        <p className="text-muted">The committee is currently evaluating your system architecture against the EU AI Act.</p>
      </div>
      
      <div className="space-y-6 relative before:absolute before:inset-0 before:ml-[1.4rem] before:h-full before:w-[2px] before:bg-line">
        {AGENTS.map((agent, index) => {
          const isActive = index === currentStep;
          const isPast = index < currentStep;
          const Icon = agent.icon;

          return (
            <motion.div 
              key={agent.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: isActive || isPast ? 1 : 0.4, y: 0 }}
              className={`relative flex items-start gap-4 transition-opacity duration-300`}
            >
              <div className="flex items-center justify-center w-12 h-12 rounded-full border-[4px] border-bg bg-card shadow-sm shrink-0 z-10">
                {isPast ? (
                  <CheckCircle2 className="w-6 h-6 text-accent" />
                ) : isActive ? (
                   <Loader2 className={`w-6 h-6 animate-spin text-[#d4a017]`} />
                ) : (
                  <Icon className={`w-5 h-5 text-muted`} />
                )}
              </div>
              
              <div className="flex-1 pt-1.5 pb-6">
                <div className="flex items-center gap-2 mb-1">
                   <h3 className={`font-semibold text-[14px] ${isPast || isActive ? 'text-ink' : 'text-muted'}`}>{agent.name}</h3>
                </div>
                <p className="text-[12px] text-muted mb-2">{agent.role}</p>
                
                <AnimatePresence>
                    {isActive && index === 0 && (
                        <motion.div initial={{opacity:0, height: 0}} animate={{opacity: 1, height: 'auto'}} className="p-4 bg-bg border border-line rounded-[12px] text-[11px] font-mono text-muted flex flex-col gap-1.5 border-dashed">
                            <span className="text-accent font-semibold mb-1">Analyzing...</span>
                            <span>&gt; Parsing document structure...</span>
                            <span>&gt; Extracting component nodes...</span>
                            <span>&gt; Identified: [LLM], [ASR], [No-Direct-Decision]</span>
                        </motion.div>
                    )}
                    {isActive && index === 1 && (
                        <motion.div initial={{opacity:0, height: 0}} animate={{opacity: 1, height: 'auto'}} className="p-4 bg-bg border border-line rounded-[12px] text-[11px] font-mono text-muted flex flex-col gap-1.5 border-dashed">
                            <span className="text-[#d4a017] font-semibold mb-1">Retrieving...</span>
                            <span>&gt; Querying Vector DB (Qdrant)...</span>
                            <span>&gt; Graph expansion via Neo4j...</span>
                            <span>&gt; Extracted: Article 50, Annex III...</span>
                        </motion.div>
                    )}
                    {isActive && index === 2 && (
                        <motion.div initial={{opacity:0, height: 0}} animate={{opacity: 1, height: 'auto'}} className="p-4 bg-bg border border-line rounded-[12px] text-[11px] font-mono text-muted flex flex-col gap-1.5 border-dashed">
                            <span className="text-accent font-semibold mb-1">Auditing...</span>
                            <span>&gt; Performing gap analysis...</span>
                            <span>&gt; Flagged: Transparency requirement missing...</span>
                            <span>&gt; Validating against Article 50 requirements...</span>
                        </motion.div>
                    )}
                    {isActive && index === 3 && (
                        <motion.div initial={{opacity:0, height: 0}} animate={{opacity: 1, height: 'auto'}} className="p-4 bg-bg border border-line rounded-[12px] text-[11px] font-mono text-muted flex flex-col gap-1.5 border-dashed">
                            <span className="text-[#d4a017] font-semibold mb-1">Synthesizing...</span>
                            <span>&gt; Formatting JSON mappings...</span>
                            <span>&gt; Generating remediation steps...</span>
                            <span>&gt; Finalizing Split-View Document...</span>
                        </motion.div>
                    )}
                </AnimatePresence>
              </div>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}
