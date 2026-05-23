import type { LegalChunk } from '../../types/debug';

interface Props {
  chunk: LegalChunk;
}

export default function ChunkCard({ chunk }: Props) {
  return (
    <div className="bg-card border border-line rounded-lg p-3 text-[12px]">
      <div className="flex items-center justify-between mb-1">
        <span className="font-mono font-semibold text-accent">{chunk.node_id}</span>
        <span className="text-[10px] text-muted">score: {chunk.relevance_score.toFixed(2)}</span>
      </div>
      {chunk.article && (
        <div className="text-[11px] text-muted mb-1">{chunk.article}</div>
      )}
      <div className="text-ink whitespace-pre-wrap line-clamp-4 leading-snug">{chunk.text}</div>
    </div>
  );
}
