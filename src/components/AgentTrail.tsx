import { useState, useEffect, useRef, useCallback } from 'react';
import { Bot, Search, Scale, FileSignature, CheckCircle2, Loader2, XCircle } from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';

interface AgentDef {
  id: string;
  name: string;
  role: string;
  icon: typeof Bot;
  wsName: string; // Matches backend AgentName enum
}

const AGENTS: AgentDef[] = [
  { id: 'analyzer', name: 'System Analyzer Agent', role: 'Deconstruct architecture specs', icon: Bot, wsName: 'System_Analyzer' },
  { id: 'retriever', name: 'Legal Retriever Agent', role: 'Query AI Act vectors', icon: Search, wsName: 'Legal_Retriever' },
  { id: 'auditor', name: 'Compliance Auditor', role: 'Gap analysis & risk mapping', icon: Scale, wsName: 'Compliance_Auditor' },
  { id: 'synthesizer', name: 'Report Synthesizer', role: 'Generate final compliance report', icon: FileSignature, wsName: 'Report_Synthesizer' },
];

interface AgentMessage {
  agent: string;
  status: string;
  message: string;
  duration_ms?: number;
  detail?: string;
  type?: string;
}

interface Props {
  jobId: string | null;
  onComplete: () => void;
}

export default function AgentTrail({ jobId, onComplete }: Props) {
  const [currentStep, setCurrentStep] = useState(0);
  const [messages, setMessages] = useState<Record<string, string[]>>({});
  const [durations, setDurations] = useState<Record<string, number>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [useWebSocket, setUseWebSocket] = useState(!!jobId);
  const wsRef = useRef<WebSocket | null>(null);
  const completedRef = useRef(false);

  // Determine which step an agent corresponds to
  const getStepIndex = useCallback((agentName: string): number => {
    return AGENTS.findIndex(a => a.wsName === agentName);
  }, []);

  // WebSocket connection
  useEffect(() => {
    if (!jobId || !useWebSocket) return;

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/v1/agents/status/${jobId}`;

    let ws: WebSocket;
    let intentionalClose = false; // Prevent React StrictMode double-effect false-positive
    try {
      ws = new WebSocket(wsUrl);
      wsRef.current = ws;
    } catch {
      // WebSocket connection failed, fall back to simulation
      setUseWebSocket(false);
      return;
    }

    ws.onmessage = (event) => {
      try {
        const data: AgentMessage = JSON.parse(event.data);

        if (data.type === 'ping') return; // Ignore keepalive

        // ERROR status — stop spinner, record error detail, do NOT complete
        if (data.status === 'ERROR') {
          const stepIdx = getStepIndex(data.agent);
          if (stepIdx >= 0) {
            setErrors((prev: Record<string, string>) => ({ ...prev, [data.agent]: data.detail || data.message }));
            setMessages(prev => ({
              ...prev,
              [data.agent]: [...(prev[data.agent] || []), data.message],
            }));
          }
          return;
        }

        // If pipeline is done
        if (data.status === 'DONE' && data.agent === 'Router') {
          setCurrentStep(AGENTS.length);
          setTimeout(() => {
            if (!completedRef.current) {
              completedRef.current = true;
              onComplete();
            }
          }, 800);
          return;
        }

        const stepIdx = getStepIndex(data.agent);
        if (stepIdx >= 0) {
          // Update current step
          if (data.status === 'DONE') {
            setCurrentStep(prev => Math.max(prev, stepIdx + 1));
            // Record duration when agent completes
            if (data.duration_ms != null) {
              setDurations(prev => ({ ...prev, [data.agent]: data.duration_ms! }));
            }
          } else if (data.status === 'WORKING') {
            setCurrentStep(stepIdx);
          }

          // Accumulate messages for this agent
          setMessages(prev => ({
            ...prev,
            [data.agent]: [...(prev[data.agent] || []), data.message],
          }));
        }
      } catch {
        // Ignore parse errors
      }
    };

    ws.onerror = () => {
      if (!intentionalClose) setUseWebSocket(false);
    };

    ws.onclose = () => {
      // Only fall back if this wasn't an intentional cleanup close (React StrictMode)
      if (!intentionalClose && !completedRef.current && currentStep < AGENTS.length) {
        setUseWebSocket(false);
      }
    };

    return () => {
      intentionalClose = true;
      ws.close();
    };
  }, [jobId, useWebSocket, getStepIndex, onComplete]);

  // Fallback: timer-based simulation (when no WebSocket)
  useEffect(() => {
    if (useWebSocket) return;

    let timeout: NodeJS.Timeout;

    const runProcess = () => {
      if (currentStep < AGENTS.length) {
        timeout = setTimeout(() => {
          setCurrentStep(prev => prev + 1);
        }, 1500 + Math.random() * 1000);
      } else if (currentStep === AGENTS.length) {
        timeout = setTimeout(() => {
          if (!completedRef.current) {
            completedRef.current = true;
            onComplete();
          }
        }, 800);
      }
    };

    runProcess();
    return () => clearTimeout(timeout);
  }, [currentStep, onComplete, useWebSocket]);

  // Get display messages for an agent
  const getAgentLog = (agent: AgentDef, index: number): string[] => {
    if (messages[agent.wsName]?.length) {
      return messages[agent.wsName].slice(-3);
    }
    // Default simulation messages
    const defaults: Record<number, string[]> = {
      0: ['Parsing document structure...', 'Extracting component nodes...', 'Identified: [LLM], [ASR], [No-Direct-Decision]'],
      1: ['Querying Vector DB (Qdrant)...', 'Graph expansion via Neo4j...', 'Extracted: Article 50, Annex III...'],
      2: ['Performing gap analysis...', 'Flagged: Transparency requirement missing...', 'Validating against Article 50 requirements...'],
      3: ['Formatting JSON mappings...', 'Generating remediation steps...', 'Finalizing Split-View Document...'],
    };
    return defaults[index] || [];
  };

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
          const isError = !!errors[agent.wsName];
          const Icon = agent.icon;
          const logLines = getAgentLog(agent, index);
          const durationMs = durations[agent.wsName];

          return (
            <motion.div
              key={agent.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: isActive || isPast || isError ? 1 : 0.4, y: 0 }}
              className={`relative flex items-start gap-4 transition-opacity duration-300`}
            >
              <div className="flex items-center justify-center w-12 h-12 rounded-full border-[4px] border-bg bg-card shadow-sm shrink-0 z-10">
                {isError ? (
                  <XCircle className="w-6 h-6 text-red-500" />
                ) : isPast ? (
                  <CheckCircle2 className="w-6 h-6 text-accent" />
                ) : isActive ? (
                   <Loader2 className={`w-6 h-6 animate-spin text-[#d4a017]`} />
                ) : (
                  <Icon className={`w-5 h-5 text-muted`} />
                )}
              </div>

              <div className="flex-1 pt-1.5 pb-6">
                <div className="flex items-center gap-2 mb-1">
                  <h3 className={`font-semibold text-[14px] ${isError ? 'text-red-500' : isPast || isActive ? 'text-ink' : 'text-muted'}`}>
                    {agent.name}
                  </h3>
                  {durationMs != null && (
                    <span className="text-[11px] text-muted">({(durationMs / 1000).toFixed(1)}s)</span>
                  )}
                  {isError && (
                    <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-red-100 text-red-600">ERROR</span>
                  )}
                </div>
                <p className="text-[12px] text-muted mb-2">{agent.role}</p>

                <AnimatePresence>
                  {isError && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      className="p-4 bg-red-50 border border-red-200 rounded-[12px] text-[11px] font-mono text-red-600 flex flex-col gap-1.5"
                    >
                      <span className="font-semibold mb-1">Pipeline error</span>
                      <span>&gt; {errors[agent.wsName]}</span>
                    </motion.div>
                  )}
                  {!isError && isActive && (
                    <motion.div initial={{opacity:0, height: 0}} animate={{opacity: 1, height: 'auto'}} className="p-4 bg-bg border border-line rounded-[12px] text-[11px] font-mono text-muted flex flex-col gap-1.5 border-dashed">
                      <span className={`font-semibold mb-1 ${index % 2 === 0 ? 'text-accent' : 'text-[#d4a017]'}`}>
                        {index === 0 ? 'Analyzing...' : index === 1 ? 'Retrieving...' : index === 2 ? 'Auditing...' : 'Synthesizing...'}
                      </span>
                      {logLines.map((line, i) => (
                        <span key={i}>&gt; {line}</span>
                      ))}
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
