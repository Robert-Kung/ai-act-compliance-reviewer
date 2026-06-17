import { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import ChunkCard from './ChunkCard';
import type { LegalChunk } from '../../types/debug';

interface Props {
  results: Record<string, LegalChunk[]> | null | undefined;
}

export default function RetrievalView({ results }: Props) {
  const { t } = useTranslation();
  const features = results ? Object.keys(results) : [];
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  if (!results || features.length === 0) {
    return (
      <div
        data-testid="retrieval-empty"
        className="bg-bg border border-dashed border-line rounded-xl p-6 text-center text-muted text-[12px]"
      >
        {t('debug.noRetrieval')}
      </div>
    );
  }

  const toggle = (key: string) => setCollapsed(prev => ({ ...prev, [key]: !prev[key] }));

  return (
    <div data-testid="retrieval-view" className="space-y-3">
      {features.map(featureName => {
        const chunks = results[featureName] ?? [];
        const isCollapsed = !!collapsed[featureName];
        return (
          <div key={featureName} className="bg-bg border border-line rounded-xl p-4">
            <button
              type="button"
              className="flex items-center gap-2 w-full text-left"
              onClick={() => toggle(featureName)}
              aria-expanded={!isCollapsed}
              data-testid={`retrieval-feature-toggle-${featureName}`}
            >
              {isCollapsed
                ? <ChevronRight className="w-4 h-4 text-muted" />
                : <ChevronDown className="w-4 h-4 text-muted" />}
              <span className="font-semibold text-[13px] text-ink flex-1">{featureName}</span>
              <span className="text-[11px] text-muted">{t('debug.chunks', { count: chunks.length })}</span>
            </button>
            {!isCollapsed && (
              <div className="mt-3 grid gap-2 md:grid-cols-2">
                {chunks.length === 0
                  ? <div className="text-[11px] text-muted col-span-full">{t('debug.noChunks')}</div>
                  : chunks.map(chunk => <ChunkCard key={chunk.node_id} chunk={chunk} />)}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
