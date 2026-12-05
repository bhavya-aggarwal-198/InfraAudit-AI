import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { ModelAndReflectionMonitor } from "./components/audit/ModelAndReflectionLab";
import { AnalyticsDashboard } from "./components/charts/AnalyticsCharts";
import { EvidenceExplorer } from "./components/evidence/EvidenceExplorer";
import { AgentFlowGraph } from "./components/graph/AgentFlowGraph";
import { buildExecutionFlowGraph } from "./components/graph/graphBuilder";
import { useExecutionStore } from "./stores/executionStore";
import type {
  AgentSpecItem,
  AuditExecutionEvent,
  AuditRun,
  DocumentItem,
  Finding,
  ModelTelemetryInfo,
  SystemTelemetry,
} from "./types/api";

// JSdom DOM shims required for React Flow & Recharts ResponsiveContainer
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = ResizeObserverMock as unknown as typeof ResizeObserver;
}

const SAMPLE_DOCS: DocumentItem[] = [
  {
    id: "doc-dpr",
    project_id: "proj-a",
    original_filename: "highway_schedule.pdf",
    file_extension: ".pdf",
    file_size_bytes: 102400,
    sha256_hash: "a".repeat(64),
    document_category: "TECHNICAL_SCHEDULE",
    revision: "R0",
    page_count: 10,
    processing_status: "COMPLETED",
    support_level: "FULL_SUPPORT",
    created_at: "2026-12-05T10:00:00Z",
  },
  {
    id: "doc-tcs",
    project_id: "proj-a",
    original_filename: "tcs_drawings.pdf",
    file_extension: ".pdf",
    file_size_bytes: 204800,
    sha256_hash: "b".repeat(64),
    document_category: "TYPICAL_CROSS_SECTION",
    revision: "R0",
    page_count: 5,
    processing_status: "COMPLETED",
    support_level: "FULL_SUPPORT",
    created_at: "2026-12-05T10:01:00Z",
  },
];

const SAMPLE_MODELS: ModelTelemetryInfo[] = [
  {
    name: "qwen2.5:3b",
    provider: "ollama",
    parameter_count: "3B",
    role: "Semantic & Reasoning",
    availability: "AVAILABLE",
    available: true,
    execution_status: "LOADED",
    inference_calls: 4,
    successful_executions: 4,
    failed_executions: 0,
    retry_count: 0,
    total_inference_seconds: 12.4,
    mean_latency_seconds: 3.1,
    last_load_ms: 420,
    input_tokens: 1200,
    output_tokens: 340,
    tokens_per_second: 18.5,
    assigned_agents: ["DPR & Narrative Extractor", "Critique & Falsification Agent"],
  },
  {
    name: "gemma3:4b",
    provider: "ollama",
    parameter_count: "4B",
    role: "Vision Drawing",
    availability: "AVAILABLE",
    available: true,
    execution_status: "IDLE",
    inference_calls: 2,
    successful_executions: 2,
    failed_executions: 0,
    retry_count: 0,
    total_inference_seconds: 8.2,
    mean_latency_seconds: 4.1,
    last_load_ms: 510,
    assigned_agents: ["TCS & CAD Vision Agent"],
  },
  {
    name: "qwen3.5:9b",
    provider: "ollama",
    parameter_count: "9B",
    role: "Chief Auditor",
    availability: "AVAILABLE",
    available: true,
    execution_status: "IDLE",
    inference_calls: 1,
    successful_executions: 1,
    failed_executions: 0,
    retry_count: 0,
    total_inference_seconds: 5.5,
    mean_latency_seconds: 5.5,
    last_load_ms: 950,
    assigned_agents: ["Chief Audit Agent"],
  },
];

const SAMPLE_EVENTS: AuditExecutionEvent[] = [
  {
    id: "evt-1",
    audit_id: "audit-1",
    project_id: "proj-a",
    sequence_number: 1,
    event_type: "DOCUMENT_CLASSIFIED",
    document_id: "doc-dpr",
    pipeline_id: "schedule",
    current_status: "COMPLETED",
    reflection_iteration: 0,
    evidence_refs: [],
    metadata: { category: "TECHNICAL_SCHEDULE" },
    timestamp: "2026-12-05T10:02:00Z",
  },
  {
    id: "evt-2",
    audit_id: "audit-1",
    project_id: "proj-a",
    sequence_number: 2,
    event_type: "AGENT_STARTED",
    document_id: "doc-dpr",
    pipeline_id: "schedule",
    agent_id: "dpr_agent",
    agent_execution_id: "exec:1",
    model_id: "qwen2.5:3b",
    current_status: "RUNNING",
    reflection_iteration: 0,
    evidence_refs: [],
    metadata: { agent_name: "DPR & Narrative Extractor" },
    timestamp: "2026-12-05T10:02:02Z",
  },
  {
    id: "evt-3",
    audit_id: "audit-1",
    project_id: "proj-a",
    sequence_number: 3,
    event_type: "AGENT_STARTED",
    document_id: "doc-tcs",
    pipeline_id: "tcs",
    agent_id: "reflection_critic",
    agent_execution_id: "exec:2",
    model_id: "qwen2.5:3b",
    current_status: "RUNNING",
    reflection_iteration: 1,
    evidence_refs: [],
    metadata: { agent_name: "Critique & Falsification Agent" },
    timestamp: "2026-12-05T10:02:05Z",
  },
  {
    id: "evt-4",
    audit_id: "audit-1",
    project_id: "proj-a",
    sequence_number: 4,
    event_type: "AGENT_COMPLETED",
    pipeline_id: "cross_doc",
    agent_id: "chief_auditor",
    agent_execution_id: "exec:3",
    model_id: "qwen3.5:9b",
    current_status: "COMPLETED",
    reflection_iteration: 0,
    evidence_refs: [],
    metadata: { decision: "APPROVE_FINDING" },
    timestamp: "2026-12-05T10:02:09Z",
  },
];

const SAMPLE_FINDING: Finding = {
  id: "find-1",
  project_id: "proj-a",
  audit_id: "audit-1",
  pipeline_name: "cross_doc",
  engineering_entity_id: "ent-cw-1",
  title: "Carriageway width mismatch at TCS-1",
  description: "Schedule specifies 7.0 m while TCS drawing specifies 5.5 m.",
  severity: "Critical",
  rule_id: "R-GEOM-001",
  observed_value: "7.0",
  comparison_value: "5.5",
  units: "m",
  numerical_difference: "1.5",
  supporting_references: [
    {
      document_id: "doc-dpr",
      original_filename: "highway_schedule.pdf",
      page_number: 2,
      source_text: "TCS-1 Carriageway width = 7.0 m",
      extraction_method: "pdfplumber",
      bounding_box: {
        x0: 50,
        y0: 100,
        x1: 300,
        y1: 140,
        page_width: 595,
        page_height: 842,
        rotation: 0,
        coordinate_system: "pdf_points_top_left",
      },
    },
    {
      document_id: "doc-tcs",
      original_filename: "tcs_drawings.pdf",
      page_number: 1,
      source_text: "CARRIAGEWAY = 5500 mm",
      extraction_method: "paddleocr_ppstructure",
      bounding_box: {
        x0: 80,
        y0: 200,
        x1: 320,
        y1: 240,
        page_width: 842,
        page_height: 595,
        rotation: 90,
        coordinate_system: "pdf_points_top_left",
      },
    },
  ],
  suggested_corrective_action: "Align carriageway width to 7.0 m.",
  verification_checks: [{ check_name: "deterministic_tolerance", passed: true, detail: "diff 1.5m > 0.05m" }],
  reflection_outcome: "CONFIRMED",
  machine_status: "VERIFIED_BY_DETERMINISTIC_CHECK",
  verification_status: "VERIFIED",
  evidence_completeness: "COMPLETE",
  applicable_standard: "IRC:SP:73-2018",
  chief_decision: "APPROVE_FINDING",
  agent_execution_refs: ["exec:1", "exec:3"],
  revision_status: "NEW",
  human_review_status: "PENDING",
};

const SAMPLE_AUDIT: AuditRun = {
  id: "audit-1",
  project_id: "proj-a",
  status: "COMPLETED",
  audit_mode: "balanced",
  pipelines_requested: ["schedule", "tcs", "cross_doc"],
  pipelines_executed: ["schedule", "tcs", "cross_doc"],
  pipelines_skipped: [],
  documents_reviewed: 2,
  facts_compared: 14,
  findings_count: 1,
  rejected_findings_count: 1,
  agent_traces: [
    {
      agent_id: "dpr_agent",
      agent_name: "DPR & Narrative Extractor",
      tier: 2,
      model_name: "qwen2.5:3b",
      status: "completed",
      decision: "COMPLETE",
      input_summary: "1 doc",
      output_summary: "12 entities",
      duration_ms: 1450,
      timestamp: "2026-12-05T10:02:04Z",
    },
    {
      agent_id: "reflection_agent",
      agent_name: "Critique & Falsification Agent",
      tier: 3,
      model_name: "qwen2.5:3b",
      status: "completed",
      decision: "CONFIRMED",
      input_summary: "1 finding",
      output_summary: "Passed counter-evidence check",
      duration_ms: 1850,
      timestamp: "2026-12-05T10:02:07Z",
    },
    {
      agent_id: "chief_auditor",
      agent_name: "Chief Audit Agent",
      tier: 4,
      model_name: "qwen3.5:9b",
      status: "completed",
      decision: "APPROVE_FINDING",
      input_summary: "1 finding",
      output_summary: "Approved with IRC:SP:73-2018",
      duration_ms: 5500,
      timestamp: "2026-12-05T10:02:09Z",
    },
  ],
  reflection_history: [
    {
      cycle: 1,
      finding_title: "Carriageway width mismatch at TCS-1",
      hypothesis_summary: "7.0 m vs 5.5 m across schedule and drawing",
      independent_check: "Confirmed numeric units mm -> m",
      critic_objections: ["Check paved shoulder inclusion"],
      corrective_action: "Excluded shoulder; core CW differs by 1.5 m",
      revised_conclusion: "Verified discrepancy",
      evaluator_decision: "CONFIRMED",
      models_used: ["qwen2.5:3b"],
    },
  ],
  rejected_findings: [{ title: "Minor typo noise", reason: "rejected_by_chief_auditor" }],
  retrieval_traces: [{ query: "IRC:SP:73 carriageway", decision: "accepted", corrective_retry: true }],
  coverage_ledger: {
    pages_total: 15,
    pages_processed: 15,
    pages_failed: 0,
    applicable_checks: ["schedule_vs_tcs", "pavement_check"],
    completed_checks: ["schedule_vs_tcs", "pavement_check"],
    skipped_checks: [],
    unsupported_checks: [],
    unresolved_checks: [],
    entities_extracted: 14,
    entities_matched: 13,
    entities_unmatched: 1,
    coverage_status: "COMPLETE",
    extraction_methods_used: ["pdfplumber", "paddleocr_ppstructure"],
  },
  created_at: "2026-12-05T10:02:00Z",
};

const SAMPLE_TELEMETRY: SystemTelemetry = {
  timestamp: "2026-12-05T10:02:05Z",
  cpu_percent: 42.5,
  memory_used_mb: 7200,
  memory_available_mb: 8800,
  memory_total_mb: 16000,
  process_rss_mb: 480,
  ollama_rss_mb: 2400,
  loaded_models: ["qwen2.5:3b"],
  active_inference_calls: 1,
};

const SAMPLE_AGENTS: AgentSpecItem[] = [
  {
    agent_id: "dpr_agent",
    name: "DPR & Narrative Extractor",
    tier: 2,
    role: "Schedule Extraction",
    objective: "Extract parameters",
    prompt_version: "v4",
    assigned_model: "qwen2.5:3b",
    is_deterministic: false,
    tools: ["pdfplumber"],
    execution_policy: "on_schedule",
    modes: ["fast", "balanced", "deep"],
  },
];

describe("Section 22 Intelligence Command Centre", () => {
  beforeEach(() => {
    useExecutionStore.setState({
      selectedProjectId: "",
      selectedAuditId: "",
      sseStatus: "disconnected",
      eventsByAudit: {},
      telemetryHistory: [],
      selectedNodeId: null,
      selectedEdgeId: null,
      highlightedDocumentId: null,
      collapsedGroups: {},
      filters: {
        documentId: "ALL",
        modelId: "ALL",
        agentId: "ALL",
        pipelineId: "ALL",
        search: "",
        showInactive: false,
      },
      replayIndex: null,
      isPlayingReplay: false,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("deduplicates duplicate/out-of-order SSE events and bounds telemetry buffer", () => {
    const store = useExecutionStore.getState();
    act(() => {
      store.ingestEvents("audit-1", [SAMPLE_EVENTS[2], SAMPLE_EVENTS[0]]);
      store.ingestEvents("audit-1", [SAMPLE_EVENTS[0], SAMPLE_EVENTS[1]]);
    });
    const stored = useExecutionStore.getState().eventsByAudit["audit-1"];
    expect(stored).toHaveLength(3);
    expect(stored.map((e) => e.sequence_number)).toEqual([1, 2, 3]);

    // Push 50 telemetry samples -> capped at 40
    act(() => {
      for (let i = 0; i < 50; i += 1) {
        useExecutionStore.getState().pushTelemetry({ ...SAMPLE_TELEMETRY, cpu_percent: i });
      }
    });
    const hist = useExecutionStore.getState().telemetryHistory;
    expect(hist).toHaveLength(40);
    expect(hist[39].cpu_percent).toBe(49);
  });

  it("builds execution flow graph cleanly with same-model multi-agent edges, filtering, and empty state", () => {
    const built = buildExecutionFlowGraph({
      documents: SAMPLE_DOCS,
      audit: SAMPLE_AUDIT,
      events: SAMPLE_EVENTS,
      models: SAMPLE_MODELS,
      findings: [SAMPLE_FINDING],
      agentSpecs: SAMPLE_AGENTS,
      filters: { documentId: "ALL", modelId: "ALL", agentId: "ALL", pipelineId: "ALL", search: "", showInactive: false },
      highlightedDocumentId: "doc-dpr",
      collapsedGroups: {},
    });

    const nodeIds = built.nodes.map((n) => n.id);
    expect(nodeIds).toContain("doc:doc-dpr");
    expect(nodeIds).toContain("doc:doc-tcs");
    expect(nodeIds).toContain("model:qwen2.5:3b");
    expect(nodeIds).toContain("exec:exec:1");
    expect(nodeIds).toContain("exec:exec:2");
    expect(nodeIds).toContain("exec:exec:3");
    expect(built.nodes.find((n) => n.id === "exec:exec:3")?.data.kind).toBe("chief");

    // Same shared model node receives edges from two distinct agent executions
    const qwenEdges = built.edges.filter((e) => e.target === "model:qwen2.5:3b");
    expect(qwenEdges.length).toBeGreaterThanOrEqual(2);

    // Highlighted doc gets highlighted flag
    const dprNode = built.nodes.find((n) => n.id === "doc:doc-dpr");
    expect(dprNode?.data.highlighted).toBe(true);

    // Document filter excludes doc-tcs
    const filtered = buildExecutionFlowGraph({
      documents: SAMPLE_DOCS,
      audit: SAMPLE_AUDIT,
      events: SAMPLE_EVENTS,
      models: SAMPLE_MODELS,
      findings: [SAMPLE_FINDING],
      agentSpecs: SAMPLE_AGENTS,
      filters: { documentId: "doc-dpr", modelId: "ALL", agentId: "ALL", pipelineId: "ALL", search: "", showInactive: false },
      highlightedDocumentId: null,
      collapsedGroups: {},
    });
    expect(filtered.nodes.some((n) => n.id === "doc:doc-tcs")).toBe(false);

    // Collapsed group limits displayed execution nodes to 2
    const collapsed = buildExecutionFlowGraph({
      documents: SAMPLE_DOCS,
      audit: SAMPLE_AUDIT,
      events: SAMPLE_EVENTS,
      models: SAMPLE_MODELS,
      findings: [SAMPLE_FINDING],
      agentSpecs: SAMPLE_AGENTS,
      filters: { documentId: "ALL", modelId: "ALL", agentId: "ALL", pipelineId: "ALL", search: "", showInactive: false },
      highlightedDocumentId: null,
      collapsedGroups: { agents: true },
    });
    expect(collapsed.nodes.filter((n) => n.id.startsWith("exec:"))).toHaveLength(2);

    // Empty state does not crash and emits no doc nodes
    const empty = buildExecutionFlowGraph({
      documents: [],
      audit: null,
      events: [],
      models: [],
      findings: [],
      agentSpecs: [],
      filters: { documentId: "ALL", modelId: "ALL", agentId: "ALL", pipelineId: "ALL", search: "", showInactive: false },
      highlightedDocumentId: null,
      collapsedGroups: {},
    });
    expect(empty.nodes.filter((n) => n.id.startsWith("doc:"))).toHaveLength(0);
    expect(empty.edges).toHaveLength(0);
  });

  it("renders AgentFlowGraph with filters and historical replay controls", () => {
    render(
      <AgentFlowGraph
        documents={SAMPLE_DOCS}
        audit={SAMPLE_AUDIT}
        events={SAMPLE_EVENTS}
        models={SAMPLE_MODELS}
        findings={[SAMPLE_FINDING]}
        agentSpecs={SAMPLE_AGENTS}
      />
    );
    expect(screen.getByText(/Reset/i)).toBeInTheDocument();
    expect(screen.getByText(/Collapse Agents/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Search agent\/model/i)).toBeInTheDocument();
    expect(screen.getByText(/REPLAY/)).toBeInTheDocument();
    expect(screen.getByText(/Step 4 \/ 4 \(LIVE\)/i)).toBeInTheDocument();

    // Test historical replay step-back button
    fireEvent.click(screen.getByTitle("Step Back"));
    expect(screen.getByText(/Step 3 \/ 4/)).toBeInTheDocument();
  });

  it("enforces max 1 loaded model state and renders Same-Model Reuse, Chief Auditor, and Reflection Lab", () => {
    render(
      <ModelAndReflectionMonitor
        audit={SAMPLE_AUDIT}
        events={SAMPLE_EVENTS}
        models={SAMPLE_MODELS}
        findings={[SAMPLE_FINDING]}
        telemetry={SAMPLE_TELEMETRY}
      />
    );

    expect(screen.getByText(/Loaded Now: qwen2\.5:3b/i)).toBeInTheDocument();
    const loadedBadges = screen.getAllByText(/LOADED ·/i);
    expect(loadedBadges).toHaveLength(1);
    expect(screen.getByText(/Same-Model Multi-Agent Execution Breakdown/i)).toBeInTheDocument();
    expect(screen.getByText(/Chief Audit Agent Command Panel/i)).toBeInTheDocument();
    expect(screen.getByText(/Reflection Intelligence Laboratory/i)).toBeInTheDocument();
    expect(screen.getByText(/Check paved shoulder inclusion/i)).toBeInTheDocument();
  });

  it("renders Charts A-L accurately including zero-finding complete audit", () => {
    render(
      <AnalyticsDashboard
        documents={SAMPLE_DOCS}
        audit={{ ...SAMPLE_AUDIT, findings_count: 0 }}
        events={SAMPLE_EVENTS}
        models={SAMPLE_MODELS}
        findings={[]}
        telemetryHistory={[SAMPLE_TELEMETRY]}
        benchmarkData={{ variants: [{ id: "full_v4", label: "Full V4", precision: 1, recall: 1, fp_rate: 0 }] }}
      />
    );

    expect(screen.getByText(/Chart A · Document Processing Coverage/i)).toBeInTheDocument();
    expect(screen.getByText(/Chart C · Findings by Document & Severity/i)).toBeInTheDocument();
    expect(screen.getByText(/Zero findings recorded for current selection/i)).toBeInTheDocument();
    expect(screen.getByText(/Chart D · Model Execution Metric/i)).toBeInTheDocument();
    expect(screen.getByText(/Chart F · Live Workstation Resource Utilisation/i)).toBeInTheDocument();
    expect(screen.getByText(/Charts I & L · Audit Completeness & Hybrid RAG Decisions/i)).toBeInTheDocument();
    expect(screen.getByText(/Chart K · Measured Ablation Benchmark/i)).toBeInTheDocument();
    expect(screen.getByText(/Chart E · Agent Execution Timeline/i)).toBeInTheDocument();
  });

  it("renders EvidenceExplorer empty state and split-screen finding evidence", () => {
    const { rerender } = render(<EvidenceExplorer finding={null} />);
    expect(screen.getByText(/Select an engineering finding/i)).toBeInTheDocument();

    rerender(<EvidenceExplorer finding={SAMPLE_FINDING} />);
    expect(screen.getByText(/Carriageway width mismatch at TCS-1/i)).toBeInTheDocument();
    expect(screen.getByText("IRC:SP:73-2018")).toBeInTheDocument();
    expect(screen.getByText(/Source Document 1/i)).toBeInTheDocument();
    expect(screen.getByText(/Source Document 2/i)).toBeInTheDocument();
  });

  it("shows explicit backend failure banner and preserves project isolation across switches", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/health")) {
        return new Response(JSON.stringify({ status: "ok", database_ok: true }), { status: 200 });
      }
      if (url.includes("/api/v1/models/health")) {
        return new Response(
          JSON.stringify({
            ollama_reachable: false,
            endpoint: "http://127.0.0.1:11434",
            models: SAMPLE_MODELS,
            error: "Ollama offline",
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/system/telemetry")) {
        return new Response(JSON.stringify(SAMPLE_TELEMETRY), { status: 200 });
      }
      if (url.endsWith("/api/v1/standards")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.endsWith("/api/v1/agents")) {
        return new Response(JSON.stringify(SAMPLE_AGENTS), { status: 200 });
      }
      if (url.endsWith("/api/v1/projects")) {
        return new Response(
          JSON.stringify([
            { id: "proj-a", name: "Project A", created_at: "2026-12-05T09:00:00Z" },
            { id: "proj-b", name: "Project B", created_at: "2026-12-05T09:01:00Z" },
          ]),
          { status: 200 }
        );
      }
      if (url.includes("/projects/proj-b/documents")) {
        return new Response(JSON.stringify({ detail: "Backend DB failure for proj-b" }), { status: 500 });
      }
      if (url.includes("/documents") && url.includes("classification")) {
        return new Response(JSON.stringify({ ...SAMPLE_DOCS[0], document_category: "DPR_CHAPTER" }), {
          status: 200,
        });
      }
      if (url.includes("/documents")) {
        return new Response(JSON.stringify(SAMPLE_DOCS), { status: 200 });
      }
      if (url.includes("/audits")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes("/findings")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes("/graph")) {
        return new Response(JSON.stringify({ project_id: "proj-a", node_count: 0, edge_count: 0, nodes: [], edges: [] }), {
          status: 200,
        });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    );

    expect(await screen.findByText(/Project A/i)).toBeInTheDocument();

    // Switch to Project B via active project selector -> triggers HTTP 500 -> explicit error banner displayed
    const projectSelect = screen.getAllByRole("combobox")[0];
    fireEvent.change(projectSelect, { target: { value: "proj-b" } });
    await waitFor(() => {
      expect(screen.getByText(/Backend DB failure for proj-b/i)).toBeInTheDocument();
    });

    // Navigate to Models & Reflection, Document Monitor, and Analytics & Benchmarks tabs cleanly
    fireEvent.click(screen.getByRole("button", { name: /Models & Reflection Lab/i }));
    expect(await screen.findByText(/Model Execution Monitor/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Analytics & Benchmarks/i }));
    expect(await screen.findByText(/Chart A · Document Processing Coverage/i)).toBeInTheDocument();
  });
});
