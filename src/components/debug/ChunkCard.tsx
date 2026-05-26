import type { LegalChunk, SelectionReason } from '../../types/debug';

interface Props {
  chunk: LegalChunk;
}

// Tailwind colour palette per selection_reason. Mirrors the Lane C contract
// in app/services/orchestrator.py::SelectionReason. Keep order in sync with
// the Literal there so designers / future contributors can grep one place.
const REASON_STYLE: Record<SelectionReason, { label: string; cls: string }> = {
  rule: { label: 'rule', cls: 'bg-blue-100 text-blue-700 border-blue-200' },
  graph_concept: { label: 'graph: concept', cls: 'bg-purple-100 text-purple-700 border-purple-200' },
  graph_actor: { label: 'graph: actor', cls: 'bg-teal-100 text-teal-700 border-teal-200' },
  graph_reference: { label: 'graph: ref', cls: 'bg-indigo-100 text-indigo-700 border-indigo-200' },
  vector_rerank: { label: 'vector', cls: 'bg-gray-100 text-gray-700 border-gray-200' },
  vector_fallback: { label: 'vector fallback', cls: 'bg-amber-100 text-amber-800 border-amber-200' },
};

export default function ChunkCard({ chunk }: Props) {
  const reason = chunk.selection_reason;
  const style = reason ? REASON_STYLE[reason] : undefined;
  return (
    <div className="bg-card border border-line rounded-lg p-3 text-[12px]">
      <div className="flex items-center justify-between mb-1 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="font-mono font-semibold text-accent truncate">{chunk.node_id}</span>
          {style && (
            <span
              data-testid="chunk-selection-reason"
              data-reason={reason}
              title={`Selected by: ${reason}`}
              className={`shrink-0 inline-flex items-center px-1.5 py-px text-[10px] rounded border ${style.cls}`}
            >
              {style.label}
            </span>
          )}
        </div>
        <span className="text-[10px] text-muted shrink-0">score: {chunk.relevance_score.toFixed(2)}</span>
      </div>
      {chunk.article && (
        <div className="text-[11px] text-muted mb-1">{chunk.article}</div>
      )}
      <div className="text-ink whitespace-pre-wrap line-clamp-4 leading-snug">{chunk.text}</div>
    </div>
  );
}
