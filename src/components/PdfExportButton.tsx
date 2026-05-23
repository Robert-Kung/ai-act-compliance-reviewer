import { Printer } from 'lucide-react';

interface PdfExportButtonProps {
  className?: string;
}

export default function PdfExportButton({ className = '' }: PdfExportButtonProps) {
  const handleClick = () => {
    window.print();
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      aria-label="Export report as PDF"
      data-testid="pdf-export-button"
      className={`no-print inline-flex items-center gap-2 px-4 py-2 bg-accent text-white text-[12px] font-semibold rounded-[100px] shadow-sm hover:opacity-90 transition-opacity uppercase tracking-wider ${className}`}
    >
      <Printer className="w-4 h-4" />
      Export PDF
    </button>
  );
}
