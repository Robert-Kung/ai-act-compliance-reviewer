import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import RetrievalView from '../../src/components/debug/RetrievalView';

const sampleResults = {
  'LLM Chat Engine': [
    { node_id: 'art-13', text: 'Transparency obligations...', relevance_score: 0.78, article: 'Article 13' },
    { node_id: 'art-50', text: 'Providers shall ensure...', relevance_score: 0.65, article: 'Article 50' },
  ],
  'Sentiment Analysis': [
    { node_id: 'annex-iii-1a', text: 'High-risk emotion...', relevance_score: 0.81, article: 'Annex III' },
  ],
};

describe('RetrievalView', () => {
  it('renders empty state when results is null', () => {
    render(<RetrievalView results={null} />);
    expect(screen.getByTestId('retrieval-empty')).toBeInTheDocument();
  });

  it('renders empty state when results is undefined', () => {
    render(<RetrievalView results={undefined} />);
    expect(screen.getByTestId('retrieval-empty')).toBeInTheDocument();
  });

  it('renders empty state when results is an empty object', () => {
    render(<RetrievalView results={{}} />);
    expect(screen.getByTestId('retrieval-empty')).toBeInTheDocument();
  });

  it('groups chunks by feature name', () => {
    render(<RetrievalView results={sampleResults} />);
    expect(screen.getByText('LLM Chat Engine')).toBeInTheDocument();
    expect(screen.getByText('Sentiment Analysis')).toBeInTheDocument();
    expect(screen.getByText('art-13')).toBeInTheDocument();
    expect(screen.getByText('art-50')).toBeInTheDocument();
    expect(screen.getByText('annex-iii-1a')).toBeInTheDocument();
  });

  it('shows chunk count per feature', () => {
    render(<RetrievalView results={sampleResults} />);
    expect(screen.getByText('2 chunks')).toBeInTheDocument();
    expect(screen.getByText('1 chunks')).toBeInTheDocument();
  });

  it('collapses a feature when its toggle is clicked', () => {
    render(<RetrievalView results={sampleResults} />);
    const toggle = screen.getByTestId('retrieval-feature-toggle-LLM Chat Engine');
    expect(screen.getByText('art-13')).toBeInTheDocument();
    fireEvent.click(toggle);
    expect(screen.queryByText('art-13')).not.toBeInTheDocument();
    // Sibling feature stays expanded.
    expect(screen.getByText('annex-iii-1a')).toBeInTheDocument();
  });
});
