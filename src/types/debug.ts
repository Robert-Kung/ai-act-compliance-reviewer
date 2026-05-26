// TypeScript shapes for /api/v1/jobs/:id/debug (mirror of backend JobDebugSnapshot).

export type JobStatus = 'QUEUED' | 'PROCESSING' | 'DONE' | 'FAILED';

export type AgentStatus = 'PENDING' | 'WORKING' | 'DONE' | 'ERROR';

export type AgentName =
  | 'Router'
  | 'System_Analyzer'
  | 'Legal_Retriever'
  | 'Compliance_Auditor'
  | 'Report_Synthesizer';

export interface AgentMessage {
  agent: AgentName | string;
  status: AgentStatus | string;
  message: string;
  timestamp: string;
  duration_ms?: number | null;
  tokens_used?: number | null;
  detail?: string | null;
  metadata?: Record<string, unknown> | null;
  type?: string;
}

export interface SystemFeature {
  name: string;
  description?: string;
  risk_domain?: string;
  capabilities?: string[];
  annex_iii_ref?: string;
  article_50_applies?: boolean;
  source_section?: string;
  header_path?: string;
  raw_text_hash?: string;
  risk_indicators?: string[];
}

export type SelectionReason =
  | 'rule'
  | 'graph_concept'
  | 'graph_actor'
  | 'graph_reference'
  | 'vector_rerank'
  | 'vector_fallback';

export interface LegalChunk {
  node_id: string;
  article?: string;
  text: string;
  relevance_score: number;
  related_nodes?: string[];
  selection_reason?: SelectionReason;
}

export interface LegalReference {
  node_id: string;
  text: string;
  article?: string;
  annex?: string;
  verified?: boolean;
}

export interface ComplianceGap {
  id: string;
  severity: 'high' | 'medium' | 'low';
  title: string;
  description: string;
  suggestion: string;
  tags?: string[];
  confidence?: number;
  references?: LegalReference[];
  needs_more_context?: boolean;
  confidence_tier?: 'confirmed' | 'potential' | 'noise';
  verified_references?: boolean;
  emergent_risk?: boolean;
}

export interface ReportSummary {
  high_risk: number;
  medium_risk: number;
  low_risk: number;
  total_gaps: number;
}

export interface FinalReport {
  job_id: string;
  summary: ReportSummary;
  gaps?: ComplianceGap[];
  emergent_risks?: ComplianceGap[];
  domain_breakdown?: Record<string, number>;
  system_features?: SystemFeature[];
  executive_summary?: string | null;
  disclaimer?: string;
  generated_at?: string | null;
}

export interface JobDebugSnapshot {
  job_id: string;
  filename: string;
  status: JobStatus;
  created_at: string;
  completed_at?: string | null;
  error?: string | null;

  system_features?: SystemFeature[] | null;
  intended_purpose?: string | null;
  retrieval_results?: Record<string, LegalChunk[]> | null;
  compliance_gaps?: ComplianceGap[] | null;
  final_report?: FinalReport | null;
  current_step?: string | null;
  iteration_count: number;
  context_retry_count: number;

  messages: AgentMessage[];
}

export const PIPELINE_AGENTS: Array<{ id: string; wsName: AgentName; label: string }> = [
  { id: 'analyzer', wsName: 'System_Analyzer', label: 'System Analyzer' },
  { id: 'retriever', wsName: 'Legal_Retriever', label: 'Legal Retriever' },
  { id: 'auditor', wsName: 'Compliance_Auditor', label: 'Compliance Auditor' },
  { id: 'synthesizer', wsName: 'Report_Synthesizer', label: 'Report Synthesizer' },
];

export type LoadState =
  | { kind: 'loading' }
  | { kind: 'notFound' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; snapshot: JobDebugSnapshot; isLive: boolean };
