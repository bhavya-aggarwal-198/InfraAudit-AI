import type {
  AgentSpecItem,
  AuditExecutionEvent,
  AuditMode,
  AuditRun,
  DocumentItem,
  EvidenceGraphData,
  Finding,
  ModelHealth,
  Project,
  ReplayCheckResponse,
  SystemTelemetry,
} from "../types/api";

const API_BASE = "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.message || err.detail || msg;
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; app_name: string; version: string; database_ok: boolean }>("/health"),
  modelsHealth: () => request<ModelHealth>("/models/health"),
  listProjects: () => request<Project[]>("/projects"),
  createProject: (body: { name: string; highway_code?: string; state_region?: string }) =>
    request<Project>("/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  loadDemoProject: () =>
    request<Project>("/projects/demo", {
      method: "POST",
    }),
  pageImageUrl: (docId: string, page: number) =>
    `${API_BASE}/documents/${docId}/pages/${page}/image`,
  documentFileUrl: (docId: string) => `${API_BASE}/documents/${docId}/file`,
  overrideDocumentClassification: (docId: string, document_category: string) =>
    request<DocumentItem>(`/documents/${docId}/classification`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_category }),
    }),
  listDocuments: (projectId: string) => request<DocumentItem[]>(`/projects/${projectId}/documents`),
  deleteDocument: (documentId: string) =>
    fetch(`${API_BASE}/documents/${documentId}`, { method: "DELETE" }).then(async (res) => {
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try {
          const err = await res.json();
          msg = err.message || err.detail || msg;
        } catch {
          // ignore parse failure
        }
        throw new Error(msg);
      }
    }),
  uploadDocument: (projectId: string, file: File, category: string, revision: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("document_category", category);
    form.append("revision", revision);
    return request<DocumentItem>(`/projects/${projectId}/documents`, {
      method: "POST",
      body: form,
    });
  },
  getDocumentPage: (docId: string, page: number) =>
    request<{ page_number: number; raw_text: string; page_type: string; extraction_method: string }>(
      `/documents/${docId}/pages/${page}`
    ),
  runAudit: (
    projectId: string,
    pipelines: string[],
    auditMode: AuditMode = "fast",
    asyncExecution: boolean = false
  ) =>
    request<AuditRun>(`/projects/${projectId}/audits`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pipelines,
        audit_mode: auditMode,
        allow_concurrent: true,
        async_execution: asyncExecution,
      }),
    }),
  getAudit: (auditId: string) => request<AuditRun>(`/audits/${auditId}`),
  cancelAudit: (auditId: string) =>
    request<AuditRun>(`/audits/${auditId}/cancel`, { method: "POST" }),
  getAuditEventsHistory: (auditId: string, afterSeq = 0, projectId?: string) =>
    request<AuditExecutionEvent[]>(
      `/audits/${auditId}/events/history?after_seq=${afterSeq}${projectId ? `&project_id=${encodeURIComponent(projectId)}` : ""}`
    ),
  getSystemTelemetry: () => request<SystemTelemetry>("/system/telemetry"),
  listProjectAudits: (projectId: string) => request<AuditRun[]>(`/projects/${projectId}/audits`),
  getAgentsRegistry: () => request<AgentSpecItem[]>("/agents/registry"),
  runBenchmarks: () => request<Record<string, unknown>>("/benchmarks/summary"),
  listFindings: (auditId: string) => request<Finding[]>(`/audits/${auditId}/findings`),
  listProjectFindings: (projectId: string) => request<Finding[]>(`/projects/${projectId}/findings`),
  replayFinding: (findingId: string) =>
    request<ReplayCheckResponse>(`/findings/${findingId}/replay`, {
      method: "POST",
    }),
  reviewFinding: (
    findingId: string,
    payload: { human_review_status: string; human_review_notes?: string; reviewed_by: string }
  ) =>
    request<Finding>(`/findings/${findingId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getEvidenceGraph: (projectId: string) =>
    request<EvidenceGraphData>(`/projects/${projectId}/evidence-graph`),
  listStandards: () =>
    request<
      Array<{
        clause_id: string;
        standard_code: string;
        version: string;
        title: string;
        text: string;
        applicability: string;
      }>
    >("/standards"),
  searchStandards: (q: string) =>
    request<{ status: string; reason?: string; results: Array<{ clause_id: string; standard_code: string; title: string; text: string; rrf_score: number }> }>(
      `/standards/search?q=${encodeURIComponent(q)}`
    ),
  exportUrl: (auditId: string, fmt: "json" | "csv" | "pdf" | "xlsx") =>
    `${API_BASE}/audits/${auditId}/export?format=${fmt}`,
};
