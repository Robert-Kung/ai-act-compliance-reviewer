import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import ChunkCard from '../../src/components/debug/ChunkCard';
import type { LegalChunk } from '../../src/types/debug';

const baseChunk: LegalChunk = {
  node_id: 'art-13-para-2',
  article: 'Article 13',
  text: 'Providers shall ensure that high-risk AI systems are designed...',
  relevance_score: 0.78,
};

describe('ChunkCard selection_reason chip', () => {
  it('renders a chip for chunks with selection_reason="rule"', () => {
    render(<ChunkCard chunk={{ ...baseChunk, selection_reason: 'rule' }} />);
    const chip = screen.getByTestId('chunk-selection-reason');
    expect(chip).toBeInTheDocument();
    expect(chip).toHaveAttribute('data-reason', 'rule');
    expect(chip).toHaveTextContent('rule');
  });

  it('renders the graph_concept variant when set', () => {
    render(<ChunkCard chunk={{ ...baseChunk, selection_reason: 'graph_concept' }} />);
    const chip = screen.getByTestId('chunk-selection-reason');
    expect(chip).toHaveAttribute('data-reason', 'graph_concept');
    expect(chip).toHaveTextContent(/concept/i);
  });

  it('omits the chip when selection_reason is undefined (backward compat)', () => {
    render(<ChunkCard chunk={baseChunk} />);
    expect(screen.queryByTestId('chunk-selection-reason')).not.toBeInTheDocument();
  });
});
