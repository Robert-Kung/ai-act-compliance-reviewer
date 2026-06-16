import { Routes, Route } from 'react-router-dom';
import HomeRoute from './routes/HomeRoute';
import JobDebugRoute from './routes/JobDebugRoute';
import JobListRoute from './routes/JobListRoute';

export type AppState = 'upload' | 'processing' | 'results';

export type Locale = 'en' | 'zh-Hant';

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
  generated_at?: string | null;
  language?: Locale;
  machine_translated?: boolean;
  source_language?: string | null;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomeRoute />} />
      <Route path="/jobs" element={<JobListRoute />} />
      <Route path="/jobs/:job_id" element={<JobDebugRoute />} />
    </Routes>
  );
}
