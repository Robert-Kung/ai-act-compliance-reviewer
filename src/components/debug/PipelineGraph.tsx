import { ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import AgentNodeCard from './AgentNodeCard';
import { PIPELINE_AGENTS } from '../../types/debug';
import type { AgentMessage } from '../../types/debug';

interface Props {
  messages: AgentMessage[];
  contextRetryCount: number;
}

export default function PipelineGraph({ messages, contextRetryCount }: Props) {
  const { t } = useTranslation();
  return (
    <div data-testid="pipeline-graph" className="bg-bg border border-line rounded-xl p-6">
      <div className="flex items-center gap-2 mb-4">
        <h3 className="text-[11px] font-semibold tracking-[1.5px] uppercase text-muted">{t('debug.langgraphPipeline')}</h3>
        {contextRetryCount > 0 && (
          <span
            data-testid="retriever-retry-edge"
            className="text-[10px] font-mono text-red-600 bg-red-50 border border-red-200 rounded px-2 py-0.5"
          >
            Auditor → Retriever retry × {contextRetryCount}
          </span>
        )}
      </div>
      <div className="flex items-stretch gap-2 overflow-x-auto pb-2">
        {PIPELINE_AGENTS.map((agent, idx) => (
          <div key={agent.id} className="flex items-center gap-2 shrink-0">
            <AgentNodeCard
              label={agent.label}
              wsName={agent.wsName}
              messages={messages}
            />
            {idx < PIPELINE_AGENTS.length - 1 && (
              <ChevronRight className="w-5 h-5 text-muted shrink-0" aria-hidden="true" />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
