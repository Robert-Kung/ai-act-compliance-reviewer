import { CheckCircle2, Loader2, XCircle, Clock } from 'lucide-react';
import type { AgentMessage, AgentName } from '../../types/debug';

interface Props {
  label: string;
  wsName: AgentName;
  messages: AgentMessage[];
}

export function deriveAgentState(messages: AgentMessage[]) {
  const errored = messages.find(m => m.status === 'ERROR');
  const done = messages.filter(m => m.status === 'DONE').slice(-1)[0];
  const working = messages.filter(m => m.status === 'WORKING').slice(-1)[0];
  if (errored) return { status: 'ERROR' as const, message: errored, duration_ms: errored.duration_ms ?? null };
  if (done) return { status: 'DONE' as const, message: done, duration_ms: done.duration_ms ?? null };
  if (working) return { status: 'WORKING' as const, message: working, duration_ms: null };
  return { status: 'PENDING' as const, message: null, duration_ms: null };
}

export default function AgentNodeCard({ label, wsName, messages }: Props) {
  const own = messages.filter(m => m.agent === wsName);
  const { status, message, duration_ms } = deriveAgentState(own);
  const retries = own.filter(m => m.status === 'WORKING').length;
  const retryCount = Math.max(0, retries - 1);

  const Icon =
    status === 'ERROR' ? XCircle :
    status === 'DONE' ? CheckCircle2 :
    status === 'WORKING' ? Loader2 :
    Clock;

  const iconClass =
    status === 'ERROR' ? 'text-red-500' :
    status === 'DONE' ? 'text-accent' :
    status === 'WORKING' ? 'text-[#d4a017] animate-spin' :
    'text-muted';

  const chipClass =
    status === 'ERROR' ? 'bg-red-100 text-red-700' :
    status === 'DONE' ? 'bg-accent/10 text-accent' :
    status === 'WORKING' ? 'bg-amber-50 text-amber-700' :
    'bg-bg text-muted';

  return (
    <div
      data-testid={`agent-card-${wsName}`}
      data-status={status}
      className="flex flex-col gap-2 bg-card border border-line rounded-xl p-4 shadow-sm min-w-[200px]"
    >
      <div className="flex items-center gap-2">
        <Icon className={`w-5 h-5 ${iconClass}`} />
        <div className="font-semibold text-[13px] text-ink">{label}</div>
      </div>
      <div className="flex items-center gap-2 flex-wrap">
        <span className={`px-2 py-0.5 text-[10px] font-semibold rounded-full uppercase ${chipClass}`}>
          {status}
        </span>
        {duration_ms != null && (
          <span className="text-[11px] text-muted">{(duration_ms / 1000).toFixed(1)}s</span>
        )}
        {retryCount > 0 && (
          <span data-testid={`retry-badge-${wsName}`} className="text-[10px] font-mono text-red-600">
            retry × {retryCount}
          </span>
        )}
      </div>
      {message && (
        <div className="text-[11px] text-muted font-mono leading-snug line-clamp-3">
          {message.message}
        </div>
      )}
      {status === 'ERROR' && message?.detail && (
        <div className="text-[11px] text-red-600 font-mono bg-red-50 border border-red-200 rounded p-2">
          {message.detail}
        </div>
      )}
    </div>
  );
}
