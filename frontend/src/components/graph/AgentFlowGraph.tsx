import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import ELK from "elkjs/lib/elk.bundled.js";
import { Maximize2, Minimize2, Pause, Play, RotateCcw, SkipBack, SkipForward } from "lucide-react";
import { useReplayPlayback } from "../../hooks/useAuditObservability";
import { useExecutionStore } from "../../stores/executionStore";
import type {
  AgentSpecItem,
  AuditExecutionEvent,
  AuditRun,
  DocumentItem,
  Finding,
  ModelTelemetryInfo,
} from "../../types/api";
import { InfraFlowNode, type FlowNodeData } from "./CustomNodes";
import { buildExecutionFlowGraph } from "./graphBuilder";

const NODE_TYPES = { infraNode: InfraFlowNode };
const elk = new ELK();

interface Props {
  documents: DocumentItem[];
  audit: AuditRun | null;
  events: AuditExecutionEvent[];
  models: ModelTelemetryInfo[];
  findings: Finding[];
  agentSpecs: AgentSpecItem[];
}

function FlowCanvasInner({ documents, audit, events, models, findings, agentSpecs }: Props) {
  const { fitView } = useReactFlow();
  const [fullscreen, setFullscreen] = useState(false);

  const filters = useExecutionStore((s) => s.filters);
  const setFilter = useExecutionStore((s) => s.setFilter);
  const resetGraphFilters = useExecutionStore((s) => s.resetGraphFilters);
  const selectedNodeId = useExecutionStore((s) => s.selectedNodeId);
  const setSelectedNodeId = useExecutionStore((s) => s.setSelectedNodeId);
  const selectedEdgeId = useExecutionStore((s) => s.selectedEdgeId);
  const setSelectedEdgeId = useExecutionStore((s) => s.setSelectedEdgeId);
  const highlightedDocumentId = useExecutionStore((s) => s.highlightedDocumentId);
  const collapsedGroups = useExecutionStore((s) => s.collapsedGroups);
  const toggleGroupCollapsed = useExecutionStore((s) => s.toggleGroupCollapsed);

  const { replayIndex, isPlayingReplay, setReplayIndex, setIsPlayingReplay } = useReplayPlayback(events.length);

  const slicedEvents = useMemo(() => {
    if (replayIndex === null) return events;
    return events.slice(0, replayIndex);
  }, [events, replayIndex]);

  const built = useMemo(
    () =>
      buildExecutionFlowGraph({
        documents,
        audit,
        events: slicedEvents,
        models,
        findings,
        agentSpecs,
        filters,
        highlightedDocumentId,
        collapsedGroups,
      }),
    [documents, audit, slicedEvents, models, findings, agentSpecs, filters, highlightedDocumentId, collapsedGroups]
  );

  const [layoutedNodes, setLayoutedNodes] = useState<Node<FlowNodeData>[]>(built.nodes);

  useEffect(() => {
    let cancelled = false;
    setLayoutedNodes(built.nodes);
    if (built.nodes.length === 0) return;

    const elkGraph = {
      id: "root",
      layoutOptions: {
        "elk.algorithm": "layered",
        "elk.direction": "RIGHT",
        "elk.spacing.nodeNode": "36",
        "elk.layered.spacing.nodeNodeBetweenLayers": "72",
      },
      children: built.nodes.map((n) => ({ id: n.id, width: 224, height: 64 })),
      edges: built.edges.map((e) => ({ id: e.id, sources: [e.source], targets: [e.target] })),
    };

    elk
      .layout(elkGraph)
      .then((res) => {
        if (cancelled || !res.children) return;
        const pos = new Map(res.children.map((c) => [c.id, { x: c.x ?? 0, y: c.y ?? 0 }]));
        setLayoutedNodes(
          built.nodes.map((n) => ({
            ...n,
            position: pos.get(n.id) ?? n.position,
          }))
        );
      })
      .catch(() => {
        // Keep deterministic grid coordinates if ELK throws in constrained DOM
      });

    return () => {
      cancelled = true;
    };
  }, [built.nodes, built.edges]);

  const selectedNode = useMemo(
    () => layoutedNodes.find((n) => n.id === selectedNodeId) ?? null,
    [layoutedNodes, selectedNodeId]
  );
  const selectedEdge = useMemo(
    () => built.edges.find((e) => e.id === selectedEdgeId) ?? null,
    [built.edges, selectedEdgeId]
  );

  const handleResetView = useCallback(() => {
    resetGraphFilters();
    setReplayIndex(null);
    setIsPlayingReplay(false);
    setTimeout(() => fitView({ padding: 0.15 }), 40);
  }, [fitView, resetGraphFilters, setIsPlayingReplay, setReplayIndex]);

  return (
    <div
      className={`bg-white border border-slate-200 rounded flex flex-col ${
        fullscreen ? "fixed inset-4 z-50 shadow-2xl" : "min-h-[620px]"
      }`}
    >
      {/* Controls & Filtering Bar */}
      <div className="p-3 border-b border-slate-200 bg-slate-50 flex flex-wrap items-center gap-2 text-xs">
        <input
          type="text"
          value={filters.search}
          onChange={(e) => setFilter("search", e.target.value)}
          placeholder="Search agent/model..."
          className="border border-slate-300 rounded px-2.5 py-1 bg-white w-44"
        />
        <select
          aria-label="Filter Document"
          value={filters.documentId}
          onChange={(e) => setFilter("documentId", e.target.value)}
          className="border border-slate-300 rounded px-2 py-1 bg-white"
        >
          <option value="ALL">All Documents</option>
          {documents.map((d) => (
            <option key={d.id} value={d.id}>
              {d.original_filename}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter Pipeline"
          value={filters.pipelineId}
          onChange={(e) => setFilter("pipelineId", e.target.value)}
          className="border border-slate-300 rounded px-2 py-1 bg-white"
        >
          <option value="ALL">All Pipelines</option>
          {["consistency", "geometry", "financial", "compliance", "completeness", "vision", "anomaly"].map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter Model"
          value={filters.modelId}
          onChange={(e) => setFilter("modelId", e.target.value)}
          className="border border-slate-300 rounded px-2 py-1 bg-white"
        >
          <option value="ALL">All Models</option>
          {models.map((m) => (
            <option key={m.name} value={m.name}>
              {m.name}
            </option>
          ))}
        </select>
        <label className="inline-flex items-center gap-1 text-slate-600 cursor-pointer ml-1">
          <input
            type="checkbox"
            checked={filters.showInactive}
            onChange={(e) => setFilter("showInactive", e.target.checked)}
          />
          <span>Show inactive</span>
        </label>
        <button
          onClick={() => toggleGroupCollapsed("agents")}
          className="px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100"
        >
          {collapsedGroups["agents"] ? "Expand Agents" : "Collapse Agents"}
        </button>
        <button
          onClick={handleResetView}
          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Reset</span>
        </button>
        <button
          onClick={() => setFullscreen((v) => !v)}
          className="ml-auto inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100"
        >
          {fullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          <span>{fullscreen ? "Exit" : "Fullscreen"}</span>
        </button>
      </div>

      {/* Execution Replay Timeline Scrubber */}
      {events.length > 0 && (
        <div className="px-3 py-2 border-b border-slate-200 bg-slate-100/70 flex flex-wrap items-center gap-2 text-xs">
          <span className="font-mono font-semibold text-slate-700">REPLAY</span>
          <button
            onClick={() => {
              setIsPlayingReplay(false);
              setReplayIndex(Math.max(1, (replayIndex ?? events.length) - 1));
            }}
            className="p-1 rounded border border-slate-300 bg-white hover:bg-slate-100"
            title="Step Back"
          >
            <SkipBack className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => {
              if (replayIndex === null) setReplayIndex(1);
              setIsPlayingReplay(!isPlayingReplay);
            }}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-900 text-white hover:bg-slate-800"
          >
            {isPlayingReplay ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            <span>{isPlayingReplay ? "Pause" : "Replay"}</span>
          </button>
          <button
            onClick={() => {
              setIsPlayingReplay(false);
              const next = Math.min(events.length, (replayIndex ?? events.length) + 1);
              setReplayIndex(next >= events.length ? null : next);
            }}
            className="p-1 rounded border border-slate-300 bg-white hover:bg-slate-100"
            title="Step Forward"
          >
            <SkipForward className="w-3.5 h-3.5" />
          </button>
          <input
            type="range"
            min={1}
            max={events.length}
            value={replayIndex ?? events.length}
            onChange={(e) => {
              setIsPlayingReplay(false);
              const val = Number(e.target.value);
              setReplayIndex(val >= events.length ? null : val);
            }}
            className="flex-1 min-w-[140px]"
          />
          <span className="font-mono text-slate-600">
            Step {replayIndex ?? events.length} / {events.length}
            {replayIndex === null ? " (LIVE)" : ""}
          </span>
        </div>
      )}

      {/* Main Flow Canvas + Selection Inspector */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-4 min-h-[480px]">
        <div className="lg:col-span-3 h-[480px] border-r border-slate-200">
          <ReactFlow
            nodes={layoutedNodes}
            edges={built.edges}
            nodeTypes={NODE_TYPES}
            fitView
            onNodeClick={(_, n) => setSelectedNodeId(n.id)}
            onEdgeClick={(_, e) => setSelectedEdgeId(e.id)}
          >
            <Background gap={18} size={1} color="#e2e8f0" />
            <Controls />
            <MiniMap pannable zoomable />
          </ReactFlow>
        </div>

        <div className="p-4 bg-slate-50 text-xs space-y-3 overflow-auto max-h-[480px]">
          <h3 className="font-semibold text-slate-800 uppercase tracking-wide">
            Node / Edge Inspector
          </h3>
          {selectedNode ? (
            <div className="space-y-2">
              <div className="font-semibold text-sm text-slate-900">{selectedNode.data.label}</div>
              <div className="font-mono text-slate-600">
                Type: {selectedNode.data.kind} · Status: {selectedNode.data.status}
              </div>
              {selectedNode.data.subtitle && (
                <div className="p-2 rounded bg-white border border-slate-200">{selectedNode.data.subtitle}</div>
              )}
              {selectedNode.data.meta && (
                <pre className="p-2 rounded bg-white border border-slate-200 font-mono text-[11px] overflow-auto">
                  {JSON.stringify(selectedNode.data.meta, null, 2)}
                </pre>
              )}
            </div>
          ) : selectedEdge ? (
            <div className="space-y-2">
              <div className="font-semibold text-sm">Edge: {String(selectedEdge.label || "")}</div>
              <div className="font-mono text-slate-600">
                {selectedEdge.source} -&gt; {selectedEdge.target}
              </div>
              <div className="text-slate-600">Animated flow: {String(Boolean(selectedEdge.animated))}</div>
            </div>
          ) : (
            <p className="text-slate-500">
              Click any document, pipeline, agent call, model, or gate node to inspect real execution metadata.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

export function AgentFlowGraph(props: Props) {
  return (
    <ReactFlowProvider>
      <FlowCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
