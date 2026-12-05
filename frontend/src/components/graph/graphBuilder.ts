import type { Edge, Node } from "@xyflow/react";
import type { GraphFilters } from "../../stores/executionStore";
import type {
  AgentSpecItem,
  AuditExecutionEvent,
  AuditRun,
  DocumentItem,
  Finding,
  ModelTelemetryInfo,
} from "../../types/api";
import type { FlowNodeData } from "./CustomNodes";

export interface BuiltExecutionGraph {
  nodes: Node<FlowNodeData>[];
  edges: Edge[];
}

/**
 * Derive an interactive React Flow graph strictly from actual backend documents,
 * audit events (or historical agent_traces), models, and findings.
 */
export function buildExecutionFlowGraph(params: {
  documents: DocumentItem[];
  audit: AuditRun | null;
  events: AuditExecutionEvent[];
  models: ModelTelemetryInfo[];
  findings: Finding[];
  agentSpecs: AgentSpecItem[];
  filters: GraphFilters;
  highlightedDocumentId: string | null;
  collapsedGroups: Record<string, boolean>;
}): BuiltExecutionGraph {
  const {
    documents,
    audit,
    events,
    models,
    findings,
    agentSpecs,
    filters,
    highlightedDocumentId,
    collapsedGroups,
  } = params;

  const nodes: Node<FlowNodeData>[] = [];
  const edges: Edge[] = [];
  const nodeMap = new Map<string, Node<FlowNodeData>>();

  const addNode = (id: string, x: number, y: number, data: FlowNodeData) => {
    if (nodeMap.has(id)) {
      const existing = nodeMap.get(id)!;
      existing.data = { ...existing.data, ...data };
      return;
    }
    const n: Node<FlowNodeData> = {
      id,
      type: "infraNode",
      position: { x, y },
      data,
    };
    nodeMap.set(id, n);
    nodes.push(n);
  };

  const addEdge = (
    source: string,
    target: string,
    label: string,
    animated = false,
    meta?: Record<string, unknown>
  ) => {
    const id = `e:${source}->${target}:${label}`;
    if (edges.some((e) => e.id === id)) return;
    edges.push({
      id,
      source,
      target,
      label,
      animated,
      style: { stroke: animated ? "#2563eb" : "#94a3b8", strokeWidth: animated ? 2 : 1.3 },
      labelStyle: { fontSize: 10, fill: "#475569", fontFamily: "monospace" },
      data: meta,
    });
  };

  // Track latest status per entity from real monotonic events
  const docStatus = new Map<string, string>();
  const pipelineStatus = new Map<string, string>();
  const modelStatus = new Map<string, string>();
  const activeAgentEvents: AuditExecutionEvent[] = [];

  for (const ev of events) {
    if (ev.document_id && ev.current_status) {
      docStatus.set(ev.document_id, ev.current_status);
    }
    if (ev.pipeline_id && ev.current_status) {
      pipelineStatus.set(ev.pipeline_id, ev.current_status);
    }
    if (ev.model_id && ev.current_status) {
      modelStatus.set(ev.model_id, ev.current_status);
    }
    if (
      ev.agent_id &&
      (ev.event_type.startsWith("AGENT_") ||
        ev.event_type.startsWith("RETRIEVAL_") ||
        ev.event_type.startsWith("REFLECTION_") ||
        ev.event_type.startsWith("REANALYSIS_") ||
        ev.event_type.startsWith("CHIEF_AUDIT"))
    ) {
      activeAgentEvents.push(ev);
    }
  }

  // Filter documents matching highlighted or document filter
  const visibleDocs = documents.filter(
    (d) => filters.documentId === "ALL" || d.id === filters.documentId
  );

  // Column 0: Documents & Lineage
  visibleDocs.forEach((doc, idx) => {
    const st = docStatus.get(doc.id) ?? (doc.support_level === "UNSUPPORTED" ? "SKIPPED" : "COMPLETED");
    const isHl = highlightedDocumentId === doc.id;
    addNode(`doc:${doc.id}`, 20, idx * 120, {
      label: doc.original_filename,
      subtitle: `${doc.document_category} · ${doc.revision} · ${doc.page_count}p (${doc.support_level ?? "SUPPORTED"})`,
      kind: "document",
      status: st,
      highlighted: isHl,
      meta: { document_id: doc.id, sha256: doc.sha256_hash.slice(0, 12), category: doc.document_category },
    });
  });

  // Column 1: Orchestrator Planner
  const plannerSt = audit ? (audit.status === "QUEUED" ? "QUEUED" : "COMPLETED") : "PENDING";
  addNode("planner:T1", 310, 80, {
    label: "Master Orchestrator",
    subtitle: audit ? `${audit.audit_mode ?? "fast"} mode` : "Awaiting run",
    kind: "classification",
    status: plannerSt,
  });
  for (const doc of visibleDocs) {
    addEdge(`doc:${doc.id}`, "planner:T1", "ingest+classify", audit?.status === "RUNNING");
  }

  // Column 2: Executed & Requested Pipelines
  const execPipes = audit?.pipelines_executed ?? [];
  const reqPipes = audit?.pipelines_requested ?? [];
  const allPipes = Array.from(new Set([...reqPipes, ...execPipes])).filter(
    (p) => filters.pipelineId === "ALL" || p === filters.pipelineId
  );

  allPipes.forEach((pipe, idx) => {
    const isSkipped = audit?.pipelines_skipped?.includes(pipe);
    const st =
      pipelineStatus.get(pipe) ??
      (isSkipped ? "SKIPPED" : execPipes.includes(pipe) ? "COMPLETED" : "QUEUED");
    addNode(`pipe:${pipe}`, 600, idx * 115, {
      label: `Pipeline: ${pipe}`,
      subtitle: isSkipped ? "Not applicable / skipped" : "Deterministic + Specialist",
      kind: "pipeline",
      status: st,
      dimmed: Boolean(highlightedDocumentId && !visibleDocs.some((d) => d.id === highlightedDocumentId)),
    });
    addEdge("planner:T1", `pipe:${pipe}`, "route", st === "RUNNING");
  });

  // Column 3: Agent Executions (derived from real events OR fallback to audit.agent_traces)
  const traceRows =
    activeAgentEvents.length > 0
      ? activeAgentEvents.map((ev, idx) => ({
          key: ev.agent_execution_id || `${ev.agent_id}-${ev.sequence_number}-${idx}`,
          agentId: ev.agent_id || "agent",
          model: ev.model_id || "deterministic",
          pipeline: ev.pipeline_id || undefined,
          status: ev.current_status || "COMPLETED",
          iter: ev.reflection_iteration,
          eventType: ev.event_type,
        }))
      : (audit?.agent_traces ?? []).map((tr, idx) => ({
          key: `${tr.agent_id}-${idx}`,
          agentId: tr.agent_id,
          model: tr.model_name,
          pipeline: undefined,
          status: tr.status.toUpperCase(),
          iter: 0,
          eventType: tr.agent_name,
        }));

  // Optionally include inactive registered capabilities
  if (filters.showInactive && traceRows.length === 0) {
    for (const spec of agentSpecs.slice(0, 10)) {
      traceRows.push({
        key: `inactive-${spec.agent_id}`,
        agentId: spec.agent_id,
        model: spec.assigned_model,
        pipeline: undefined,
        status: "REGISTERED",
        iter: 0,
        eventType: spec.name,
      });
    }
  }

  const collapsedAgents = Boolean(collapsedGroups["agents"]);
  const shownAgents = collapsedAgents ? traceRows.slice(0, 2) : traceRows;
  const usedModels = new Set<string>();

  shownAgents.forEach((tr, idx) => {
    if (filters.agentId !== "ALL" && tr.agentId !== filters.agentId) return;
    if (filters.modelId !== "ALL" && tr.model !== filters.modelId) return;
    if (filters.search && !`${tr.agentId} ${tr.model} ${tr.eventType}`.toLowerCase().includes(filters.search.toLowerCase())) {
      return;
    }

    const kind: FlowNodeData["kind"] = tr.agentId.includes("chief")
      ? "chief"
      : tr.agentId.includes("critic") || tr.agentId.includes("revised")
      ? "reflection"
      : tr.agentId.includes("evaluator")
      ? "decision"
      : tr.agentId.includes("rag")
      ? "retrieval"
      : tr.agentId.includes("final")
      ? "gate"
      : "agent";

    const nodeId = `exec:${tr.key}`;
    addNode(nodeId, 900, idx * 100, {
      label: tr.agentId,
      subtitle: `${tr.model}${tr.iter > 0 ? ` · Cycle ${tr.iter}` : ""}`,
      kind,
      status: tr.status,
      meta: { execution_id: tr.key, model: tr.model, event_type: tr.eventType },
    });

    if (tr.pipeline && nodeMap.has(`pipe:${tr.pipeline}`)) {
      addEdge(`pipe:${tr.pipeline}`, nodeId, "dispatches", tr.status === "RUNNING");
    } else if (allPipes.length > 0 && idx === 0) {
      addEdge(`pipe:${allPipes[0]}`, nodeId, "flows");
    }

    if (tr.model && tr.model !== "deterministic") {
      usedModels.add(tr.model);
      addEdge(nodeId, `model:${tr.model}`, `uses:${tr.iter || 1}`, tr.status === "RUNNING");
    }
  });

  // Column 4: Underlying Local Models (showing 1 loaded model vs shared agent calls!)
  const ollamaModels = models.filter((m) => m.provider === "ollama" || usedModels.has(m.name));
  ollamaModels.forEach((m, idx) => {
    if (!filters.showInactive && !usedModels.has(m.name) && m.execution_status !== "LOADING_MODEL" && m.execution_status !== "RUNNING") {
      return;
    }
    if (filters.modelId !== "ALL" && m.name !== filters.modelId) return;
    const st = modelStatus.get(m.name) ?? m.execution_status ?? "IDLE";
    addNode(`model:${m.name}`, 1200, idx * 115, {
      label: m.name,
      subtitle: `${m.parameter_count ?? ""} · calls=${m.inference_calls ?? 0} · ${m.availability ?? "AVAILABLE"}`,
      kind: "model",
      status: st,
      meta: { digest: m.digest, assigned_agents: m.assigned_agents },
    });
  });

  // Column 5: Quality Gate, Findings & Human Review
  const gateId = "gate:final";
  addNode(gateId, 1480, 90, {
    label: "Final Evidence Gate",
    subtitle: audit
      ? `${findings.length} persisted · ${audit.rejected_findings_count ?? 0} rejected`
      : "Section 23 Verification",
    kind: "gate",
    status: audit ? (audit.status === "RUNNING" ? "VERIFYING" : "COMPLETED") : "PENDING",
  });

  if (findings.length > 0) {
    const revNeeded = findings.some((f) => f.human_review_status === "PENDING");
    addNode("review:officer", 1480, 230, {
      label: "Officer Review Queue",
      subtitle: `${findings.length} finding(s) · Replay ready`,
      kind: "review",
      status: revNeeded ? "HUMAN_REVIEW_REQUIRED" : "COMPLETED",
    });
    addEdge(gateId, "review:officer", "escalates");
  }

  // Link last agent or pipelines to final gate
  const lastExec = Array.from(nodeMap.keys()).filter((k) => k.startsWith("exec:")).pop();
  if (lastExec) {
    addEdge(lastExec, gateId, "verifies");
  } else if (allPipes.length > 0) {
    addEdge(`pipe:${allPipes[0]}`, gateId, "verifies");
  }

  return { nodes, edges };
}
