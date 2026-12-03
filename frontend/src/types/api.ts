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
  revision_status: "NEW" | "PERSISTENT" | "RESOLVED" | "CANNOT_REASSESS";
  proof?: Record<string, unknown>;
  human_review_status: "PENDING" | "APPROVED" | "REJECTED" | "CORRECTED" | "ESCALATED";
  human_review_notes?: string | null;
  reviewed_by?: string | null;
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
  pipelines_requested: string[];
  pipelines_executed: string[];
  pipelines_skipped: string[];
  documents_reviewed: number;
  facts_compared: number;
  findings_count: number;
  config_version?: string;
  code_commit?: string | null;
  created_at?: string;
}

export interface EvidenceGraphData {
  project_id: string;
  node_count: number;
  edge_count: number;
  nodes: Array<{ id: string; label: string; node_type: string; [key: string]: unknown }>;
  edges: Array<{ source: string; target: string; relation: string }>;
}

export interface ModelHealth {
  ollama_reachable: boolean;
  endpoint: string;
  degraded_count?: number;
  unavailable_count?: number;
  models: Array<{
    name: string;
    provider?: string;
    role?: string;
    modality?: string;
    availability?: string;
    latency_seconds?: number | null;
    failure_reason?: string | null;
    fallback?: string | null;
    size_bytes?: number;
    available: boolean;
  }>;
  error?: string | null;
}
