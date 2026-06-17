import { useTranslation } from 'react-i18next';
import type { AgentMessage } from '../../types/debug';

interface Props {
  messages: AgentMessage[];
}

const STATUS_COLOR: Record<string, string> = {
  WORKING: 'text-[#d4a017]',
  DONE: 'text-accent',
  ERROR: 'text-red-600',
  PENDING: 'text-muted',
};

// Normalise ISO timestamps (naive or tz-aware) to UTC "HH:MM:SS.mmm".
// Falls back to the raw string if the timestamp is unparseable.
function formatTime(ts: string): string {
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return ts;
  return d.toISOString().slice(11, 23);
}

export default function MessageLog({ messages }: Props) {
  const { t } = useTranslation();
  if (messages.length === 0) {
    return (
      <div className="bg-bg border border-dashed border-line rounded-xl p-6 text-center text-muted text-[12px]">
        {t('debug.noMessages')}
      </div>
    );
  }
  // Sort ascending by timestamp.
  const sorted = [...messages].sort((a, b) =>
    a.timestamp < b.timestamp ? -1 : a.timestamp > b.timestamp ? 1 : 0,
  );
  return (
    <div data-testid="message-log" className="bg-bg border border-line rounded-xl divide-y divide-line max-h-[500px] overflow-auto">
      {sorted.map((m, i) => (
        <div key={`${m.timestamp}-${i}`} className="px-4 py-2 text-[11px] font-mono leading-snug">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-muted shrink-0">{formatTime(m.timestamp)}</span>
            <span className="font-semibold text-ink shrink-0">{m.agent}</span>
            <span className={`uppercase text-[10px] font-semibold shrink-0 ${STATUS_COLOR[m.status] ?? 'text-muted'}`}>
              {m.status}
            </span>
            {m.duration_ms != null && (
              <span className="text-muted shrink-0">{(m.duration_ms / 1000).toFixed(2)}s</span>
            )}
          </div>
          <div className="text-ink mt-0.5">{m.message}</div>
          {m.detail && (
            <div className="text-red-600 mt-1">{m.detail}</div>
          )}
        </div>
      ))}
    </div>
  );
}
