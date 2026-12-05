export interface Project {
  id: string;
  name: string;
  highway_code?: string | null;
  state_region?: string | null;
  description?: string | null;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  project_id: string;
  original_filename: string;
  file_extension: string;
  file_size_bytes: number;
  sha256_hash: string;
  document_category: string;
  revision: string;
  page_count: number;
  processing_status: string;
  support_level?: string;
  understanding_report_json?: string;
  error_message?: string | null;
  created_at: string;
}

export interface BoundingBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  page_width: number;
  page_height: number;
  rotation: number;
  coordinate_system: string;
}

export interface SourceReference {
  document_id: string;
  original_filename: string;
  page_number: number;
  printed_page_label?: string | null;
  section?: string | null;
  table_or_drawing_id?: string | null;
  bounding_box?: BoundingBox | null;
  source_text: string;
  extraction_method: string;
}

export interface VerificationCheck {
  check_name: string;
  passed: boolean;
  detail: string;
}

export interface Finding {
  id: string;
  project_id: string;
  audit_id: string;
  pipeline_name: string;
  engineering_entity_id: string;
  title: string;
  description: string;
  severity: "Critical" | "Major" | "Minor" | "Advisory";
  rule_id: string;
  observed_value: string;
  comparison_value?: string | null;
  units?: string | null;
  numerical_difference?: string | null;
  supporting_references: SourceReference[];
  suggested_corrective_action: string;
  verification_checks: VerificationCheck[];
  reflection_outcome?: string | null;
  machine_status: string;
  verification_status?: string;
  evidence_completeness?: string;
  applicable_standard?: string | null;
  chief_decision?: string | null;
  agent_execution_refs?: string[];
  revision_status: "NEW" | "PERSISTENT" | "RESOLVED" | "CANNOT_REASSESS";
  proof?: Record<string, unknown>;
  human_review_status: "PENDING" | "APPROVED" | "REJECTED" | "CORRECTED" | "ESCALATED";
  human_review_notes?: string | null;
  reviewed_by?: string | null;
}

export type AuditMode = "fast" | "balanced" | "deep";

export interface AgentTraceEvent {
  agent_id: string;
  agent_name: string;
  tier: number;
  model_name: string;
  status: "pending" | "active" | "completed" | "failed" | "skipped";
  decision?: string | null;
  input_summary: string;
  output_summary: string;
  duration_ms: number;
  memory_mb?: number | null;
  cache_hit?: boolean;
  error?: string | null;
  timestamp: string;
}

export interface ReflectionStepRecord {
  cycle: number;
  finding_title: string;
  hypothesis_summary: string;
  independent_check: string;
  critic_objections: string[];
  corrective_action?: string | null;
  revised_conclusion?: string | null;
  evaluator_decision: string;
  models_used: string[];
}

export interface AuditCoverageLedger {
  pages_total: number;
  pages_processed: number;
  pages_failed: number;
  applicable_checks: string[];
  completed_checks: string[];
  skipped_checks: string[];
  unsupported_checks: string[];
  unresolved_checks: string[];
  entities_extracted: number;
  entities_matched: number;
  entities_unmatched: number;
  coverage_status: string;
  extraction_methods_used: string[];
}

export interface AgentSpecItem {
  agent_id: string;
  name: string;
  tier: number;
  role: string;
  objective: string;
  prompt_version: string;
  assigned_model: string;
  is_deterministic: boolean;
  tools: string[];
  execution_policy: string;
  modes: string[];
}

export interface ReplayCheckResponse {
  finding_id: string;
  replay_status: "VERIFIED" | "INVALIDATED_HASH_CHANGED" | "MISSING_SOURCE";
  recomputed_difference?: string | null;
  stored_proof: Record<string, unknown>;
  detail: string;
}

export interface AuditRun {
  id: string;
  project_id: string;
  status: string;
  audit_mode?: AuditMode;
  pipelines_requested: string[];
  pipelines_executed: string[];
  pipelines_skipped: string[];
  documents_reviewed: number;
  facts_compared: number;
  findings_count: number;
  unresolved_findings_count?: number;
  rejected_findings_count?: number;
  config_version?: string;
  code_commit?: string | null;
  coverage_ledger?: AuditCoverageLedger;
  agent_traces?: AgentTraceEvent[];
  reflection_history?: ReflectionStepRecord[];
  retrieval_traces?: Array<Record<string, unknown>>;
  unresolved_findings?: Array<Record<string, unknown>>;
  rejected_findings?: Array<Record<string, unknown>>;
  peak_ram_mb?: number;
  model_calls?: number;
  created_at?: string;
}

export interface EvidenceGraphData {
  project_id: string;
  node_count: number;
  edge_count: number;
  nodes: Array<{ id: string; label: string; node_type: string; [key: string]: unknown }>;
  edges: Array<{ source: string; target: string; relation: string }>;
}

export type ExecutionStatusState =
  | "REGISTERED"
  | "PENDING"
  | "QUEUED"
  | "LOADING_MODEL"
  | "RUNNING"
  | "WAITING_FOR_EVIDENCE"
  | "RETRIEVING"
  | "REFLECTING"
  | "REANALYSING"
  | "VERIFYING"
  | "COMPLETED"
  | "SKIPPED"
  | "FAILED"
  | "CANCELLED"
  | "HUMAN_REVIEW_REQUIRED";

export interface AuditExecutionEvent {
  id: string;
  audit_id: string;
  project_id: string;
  sequence_number: number;
  event_type: string;
  document_id?: string | null;
  pipeline_id?: string | null;
  agent_id?: string | null;
  agent_execution_id?: string | null;
  parent_execution_id?: string | null;
  model_id?: string | null;
  finding_id?: string | null;
  previous_status?: string | null;
  current_status?: string | null;
  reflection_iteration: number;
  evidence_refs: Array<Record<string, unknown>>;
  metadata: Record<string, unknown>;
  error_detail?: string | null;
  timestamp: string;
}

export interface SystemTelemetry {
  cpu_percent: number;
  memory_used_mb: number;
  memory_available_mb: number;
  memory_total_mb: number;
  process_rss_mb: number;
  ollama_rss_mb?: number | null;
  loaded_models: string[];
  active_inference_calls: number;
  timestamp: string;
}

export interface ModelTelemetryInfo {
  name: string;
  provider?: string;
  role?: string;
  modality?: string;
  availability?: string;
  latency_seconds?: number | null;
  failure_reason?: string | null;
  fallback?: string | null;
  size_bytes?: number;
  digest?: string | null;
  recommended_num_ctx?: number;
  available: boolean;
  parameter_count?: string | null;
  execution_status?: string;
  assigned_agents?: string[];
  active_agent_id?: string | null;
  active_document?: string | null;
  active_pipeline?: string | null;
  active_task?: string | null;
  inference_calls?: number;
  successful_executions?: number;
  failed_executions?: number;
  retry_count?: number;
  total_inference_seconds?: number;
  mean_latency_seconds?: number | null;
  last_load_ms?: number | null;
  input_tokens?: number;
  output_tokens?: number;
  tokens_per_second?: number | null;
}

export interface ModelHealth {
  ollama_reachable: boolean;
  endpoint: string;
  degraded_count?: number;
  unavailable_count?: number;
  models: ModelTelemetryInfo[];
  error?: string | null;
}
