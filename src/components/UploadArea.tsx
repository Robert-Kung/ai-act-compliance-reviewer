import React, { useState } from 'react';
import { UploadCloud, FileText, AlertCircle } from 'lucide-react';

export default function UploadArea({ onUpload }: { onUpload: (jobId: string) => void }) {
  const [isHovered, setIsHovered] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsHovered(false);
    setError(null);
    if (e.dataTransfer.files?.[0]) {
      setFile(e.dataTransfer.files[0]);
    }
  };

  const handleAnalyze = async () => {
    if (!file) return;
    setIsUploading(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await fetch('/api/v1/documents/analyze', {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`Upload failed: ${response.statusText}`);
      }

      const data = await response.json();
      onUpload(data.job_id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Upload failed';
      setError(msg);
      setIsUploading(false);
    }
  };

  return (
    <div className="bg-card p-6 md:p-8 rounded-[24px] shadow-[0_4px_20px_rgba(0,0,0,0.03)] flex-grow border border-line">
      <div 
        className={`border-2 border-dashed rounded-xl p-10 flex flex-col items-center justify-center transition-colors text-center cursor-pointer relative overflow-hidden ${isHovered ? 'border-accent bg-[rgba(90,90,64,0.05)]' : 'border-line hover:border-accent bg-bg'}`}
        onDragOver={(e) => { e.preventDefault(); setIsHovered(true); }}
        onDragLeave={() => setIsHovered(false)}
        onDrop={handleDrop}
      >
        <div className="bg-card p-4 rounded-full shadow-sm mb-4 border border-line">
          <UploadCloud className="w-8 h-8 text-accent" />
        </div>
        <h3 className="text-lg font-medium text-ink mb-1">Upload System Architecture</h3>
        <p className="text-muted text-sm max-w-sm mb-6">Drop your PDF, Word, or Markdown document here, or click to browse files.</p>
        
        <input 
          type="file" 
          accept=".pdf,.md,.txt,.docx"
          className="absolute inset-0 w-full h-full opacity-0 cursor-pointer" 
          onChange={(e) => { e.target.files?.[0] && setFile(e.target.files[0]); setError(null); }}
        />

        <button className="px-5 py-2.5 bg-card text-ink font-semibold text-sm rounded-[100px] border border-line shadow-sm hover:bg-bg transition-colors pointer-events-none z-10 uppercase tracking-wider text-[12px]">
          Select Document
        </button>
      </div>

      {file && (
        <div className="mt-6 flex flex-col items-center">
             <div className="flex items-center gap-3 w-full bg-bg p-4 rounded-[12px] border border-line mb-6 relative">
                <div className="bg-card p-2 rounded text-accent shadow-sm border border-line"><FileText className="w-5 h-5"/></div>
                <div className="flex-1 truncate">
                    <p className="text-sm font-semibold text-ink truncate">{file.name}</p>
                    <p className="text-xs text-muted">{(file.size/1024/1024).toFixed(2)} MB</p>
                </div>
             </div>

             {error && (
               <div className="w-full flex items-center gap-2 p-3 mb-4 bg-[#fce8e8] text-[#a82a2a] rounded-lg text-sm">
                 <AlertCircle className="w-4 h-4 shrink-0" />
                 <span>{error}</span>
               </div>
             )}
             
             <button 
                onClick={handleAnalyze}
                disabled={isUploading}
                className="w-full md:w-auto px-[20px] py-[10px] bg-accent text-white rounded-[100px] font-semibold text-[12px] shadow-sm transition-all focus:ring-4 focus:ring-accent/20 flex items-center justify-center gap-2 uppercase tracking-wider hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isUploading ? 'Uploading...' : 'Analyze with AI Act Agents'}
              </button>
        </div>
      )}
    </div>
  );
}
