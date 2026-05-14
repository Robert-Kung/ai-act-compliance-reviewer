import React, { useState } from 'react';
import Header from './components/Header';
import UploadArea from './components/UploadArea';
import AgentTrail from './components/AgentTrail';
import SplitView from './components/SplitView';

export type AppState = 'upload' | 'processing' | 'results';

export interface GapReport {
  job_id: string;
  summary: { high_risk: number; medium_risk: number; low_risk: number; total_gaps: number };
  gaps: Array<{
    id: string;
    severity: string;
    title: string;
    description: string;
    suggestion: string;
    tags: string[];
    confidence: number;
    references: Array<{ node_id: string; text: string }>;
  }>;
}

export default function App() {
  const [appState, setAppState] = useState<AppState>('upload');
  const [jobId, setJobId] = useState<string | null>(null);
  const [report, setReport] = useState<GapReport | null>(null);
  
  const handleUploadComplete = (newJobId: string) => {
    setJobId(newJobId);
    setAppState('processing');
  };

  const handleProcessingComplete = () => {
    // Fetch the report
    if (jobId) {
      fetch(`/api/v1/reports/${jobId}`)
        .then(res => res.ok ? res.json() : null)
        .then(data => {
          if (data) setReport(data);
        })
        .catch(() => {});
    }
    setAppState('results');
  };

  const resetApp = () => {
    setAppState('upload');
    setJobId(null);
    setReport(null);
  };

  return (
    <div className="min-h-screen bg-bg flex flex-col font-sans h-screen text-ink text-[14px]">
      <Header onReset={resetApp} />
      
      <main className="flex-1 flex flex-col overflow-hidden relative">
        {appState === 'upload' && (
          <div className="flex-1 overflow-y-auto w-full max-w-7xl mx-auto p-6 md:p-12 h-full">
             <div className="max-w-3xl mx-auto space-y-8 mt-4 md:mt-12">
               <div className="text-center space-y-4">
                  <h1 className="text-3xl md:text-5xl font-serif text-ink mb-2">AI Act Compliance Reviewer</h1>
                  <p className="text-muted md:text-lg">Multi-Agent workflow for identifying system architecture gaps against EU AI Act requirements.</p>
               </div>
               <UploadArea onUpload={handleUploadComplete} />
             </div>
          </div>
        )}

        {appState === 'processing' && (
          <div className="flex-1 overflow-y-auto p-6 bg-bg flex items-center h-full">
            <AgentTrail jobId={jobId} onComplete={handleProcessingComplete} />
          </div>
        )}

        {appState === 'results' && (
          <SplitView report={report} />
        )}
      </main>
    </div>
  );
}
