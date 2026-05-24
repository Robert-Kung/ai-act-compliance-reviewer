import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import PipelineGraph from '../../src/components/debug/PipelineGraph';
import type { AgentMessage } from '../../src/types/debug';

function msg(agent: string, status: string, message = '', duration_ms: number | null = null, detail?: string): AgentMessage {
  return { agent, status, message, timestamp: '2026-05-23T12:00:00Z', duration_ms, detail };
}

describe('PipelineGraph', () => {
  it('renders all four agent cards even with no messages', () => {
    render(<PipelineGraph messages={[]} contextRetryCount={0} />);
    expect(screen.getByTestId('agent-card-System_Analyzer')).toHaveAttribute('data-status', 'PENDING');
    expect(screen.getByTestId('agent-card-Legal_Retriever')).toHaveAttribute('data-status', 'PENDING');
    expect(screen.getByTestId('agent-card-Compliance_Auditor')).toHaveAttribute('data-status', 'PENDING');
    expect(screen.getByTestId('agent-card-Report_Synthesizer')).toHaveAttribute('data-status', 'PENDING');
  });

  it('marks an agent DONE when a DONE message arrives', () => {
    const messages = [msg('System_Analyzer', 'DONE', 'Extracted 5 features', 4200)];
    render(<PipelineGraph messages={messages} contextRetryCount={0} />);
    const card = screen.getByTestId('agent-card-System_Analyzer');
    expect(card).toHaveAttribute('data-status', 'DONE');
    expect(card.textContent).toContain('4.2s');
  });

  it('marks an agent ERROR when an ERROR message arrives', () => {
    const messages = [msg('Legal_Retriever', 'ERROR', 'fail', null, 'connection refused')];
    render(<PipelineGraph messages={messages} contextRetryCount={0} />);
    expect(screen.getByTestId('agent-card-Legal_Retriever')).toHaveAttribute('data-status', 'ERROR');
    expect(screen.getByText('connection refused')).toBeInTheDocument();
  });

  it('shows the Auditor → Retriever retry edge when contextRetryCount > 0', () => {
    render(<PipelineGraph messages={[]} contextRetryCount={1} />);
    const edge = screen.getByTestId('retriever-retry-edge');
    expect(edge).toBeInTheDocument();
    expect(edge.textContent).toContain('retry × 1');
  });

  it('hides retry edge at contextRetryCount === 0', () => {
    render(<PipelineGraph messages={[]} contextRetryCount={0} />);
    expect(screen.queryByTestId('retriever-retry-edge')).not.toBeInTheDocument();
  });
});
