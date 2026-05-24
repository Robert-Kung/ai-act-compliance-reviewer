import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import PdfExportButton from '../../src/components/PdfExportButton';

describe('PdfExportButton', () => {
  it('renders an accessible button with the export label', () => {
    render(<PdfExportButton />);
    const btn = screen.getByTestId('pdf-export-button');
    expect(btn).toBeInTheDocument();
    expect(btn).toHaveAttribute('aria-label', 'Export report as PDF');
  });

  it('invokes window.print on click', () => {
    const printSpy = vi.spyOn(window, 'print').mockImplementation(() => undefined);
    render(<PdfExportButton />);
    fireEvent.click(screen.getByTestId('pdf-export-button'));
    expect(printSpy).toHaveBeenCalledTimes(1);
    printSpy.mockRestore();
  });

  it('has no-print class so it disappears in print view', () => {
    render(<PdfExportButton />);
    expect(screen.getByTestId('pdf-export-button').className).toContain('no-print');
  });
});
