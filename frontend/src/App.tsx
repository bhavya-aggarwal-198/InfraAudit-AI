import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MotionConfig } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Cpu,
  Eye,
  FileText,
  FolderKanban,
  GitBranch,
  History,
  Layers,
  MapPin,
  Moon,
  Play,
  ShieldCheck,
  Sparkles,
  Square,
  Sun,
  Trash2,
  Upload,
} from "lucide-react";
import { AgentOrchestrationView } from "./components/AgentOrchestrationView";
import { ModelAndReflectionMonitor } from "./components/audit/ModelAndReflectionLab";
import { useAuditEventStream, useSystemTelemetryPolling } from "./hooks/useAuditObservability";
import { api } from "./services/api";
import { useExecutionStore } from "./stores/executionStore";
import type {
  AgentSpecItem,
  AuditMode,
  AuditRun,
  DocumentItem,
  EvidenceGraphData,
  Finding,
  ModelHealth,
  Project,
  ReplayCheckResponse,
} from "./types/api";

// Lazy-load heavy visualization canvases to keep initial console load fast
const AgentFlowGraph = lazy(() =>
  import("./components/graph/AgentFlowGraph").then((m) => ({ default: m.AgentFlowGraph }))
);
const AnalyticsDashboard = lazy(() =>
  import("./components/charts/AnalyticsCharts").then((m) => ({ default: m.AnalyticsDashboard }))
);
const EvidenceExplorer = lazy(() =>
  import("./components/evidence/EvidenceExplorer").then((m) => ({ default: m.EvidenceExplorer }))
);

type Tab =
  | "overview"
  | "documents"
  | "findings"
  | "evidence"
  | "agents"
  | "models"
  | "analytics"
  | "chainage"
  | "graph"
  | "standards"
  | "history"
  | "system";

const SEVERITY_BADGE: Record<string, string> = {
  Critical: "bg-red-100 text-red-800 border-red-300",
  Major: "bg-amber-100 text-amber-800 border-amber-300",
  Minor: "bg-sky-100 text-sky-800 border-sky-300",
  Advisory: "bg-slate-100 text-slate-700 border-slate-300",
  Informational: "bg-indigo-100 text-indigo-800 border-indigo-300",
  Undetermined: "bg-slate-100 text-slate-700 border-slate-300",
};

const DOC_CATEGORIES = [
  "DPR_CHAPTER",
  "TECHNICAL_SCHEDULE",
  "TYPICAL_CROSS_SECTION",
  "DRAWING",
  "BOQ",
  "BRIDGE_GAD",
  "PAVEMENT_DESIGN",
  "DRAINAGE",
  "ALIGNMENT_DRAWING",
  "MATERIAL_SPEC",
  "CONTRACT_DOC",
  "INSPECTION_REPORT",
  "REVISION_ADDENDUM",
  "STANDARD",
  "UNCLASSIFIED",
];

export default function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [darkMode, setDarkMode] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const selectedProjectId = useExecutionStore((s) => s.selectedProjectId);
  const setSelectedProjectId = useExecutionStore((s) => s.setSelectedProjectId);
  const selectedAuditId = useExecutionStore((s) => s.selectedAuditId);
  const setSelectedAuditId = useExecutionStore((s) => s.setSelectedAuditId);
  const sseStatus = useExecutionStore((s) => s.sseStatus);
  const setFilter = useExecutionStore((s) => s.setFilter);
  const setHighlightedDocumentId = useExecutionStore((s) => s.setHighlightedDocumentId);

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [projectAudits, setProjectAudits] = useState<AuditRun[]>([]);
  const [audit, setAudit] = useState<AuditRun | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [selectedFinding, setSelectedFinding] = useState<Finding | null>(null);
  const [graphData, setGraphData] = useState<EvidenceGraphData | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [standards, setStandards] = useState<
    Array<{ clause_id: string; standard_code: string; version: string; title: string; text: string; applicability: string }>
  >([]);
  const [stdQuery, setStdQuery] = useState("");
  const [stdSearchResult, setStdSearchResult] = useState<string>("");
  const [health, setHealth] = useState<{ status: string; database_ok: boolean } | null>(null);
  const [modelHealth, setModelHealth] = useState<ModelHealth | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [newProjName, setNewProjName] = useState("");
  const [newProjCode, setNewProjCode] = useState("NH-44");
  const [uploadCat, setUploadCat] = useState("DPR_CHAPTER");
  const [uploadRev, setUploadRev] = useState("R0");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [reviewFilter, setReviewFilter] = useState("ALL");
  const [searchText, setSearchText] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewer, setReviewer] = useState("appraisal.officer@nhai.org");
  const [replayResult, setReplayResult] = useState<ReplayCheckResponse | null>(null);
  const [auditMode, setAuditMode] = useState<AuditMode>("fast");
  const [agentSpecs, setAgentSpecs] = useState<AgentSpecItem[]>([]);
  const [benchmarkData, setBenchmarkData] = useState<Record<string, unknown> | null>(null);
  const [pagePreview, setPagePreview] = useState<{ docId: string; doc: string; page: number; text: string } | null>(
    null
  );
  const projectRequestRef = useRef(0);

  const refreshProjectData = useCallback(
    async (pid: string) => {
      const requestId = ++projectRequestRef.current;
      try {
        const [docs, g, projFindings, projAudits] = await Promise.all([
          api.listDocuments(pid),
          api.getEvidenceGraph(pid),
          api.listProjectFindings(pid),
          api.listProjectAudits(pid).catch(() => []),
        ]);
        if (requestId !== projectRequestRef.current) return;
        setDocuments(docs);
        setGraphData(g);
        setFindings(projFindings);
        setProjectAudits(projAudits);
        const preferred =
          (selectedAuditId && projAudits.find((a) => a.id === selectedAuditId)) || projAudits[0] || null;
        setAudit(preferred);
        if (preferred) setSelectedAuditId(preferred.id);
        setSelectedFinding((prev) =>
          prev ? projFindings.find((f) => f.id === prev.id) ?? projFindings[0] ?? null : projFindings[0] ?? null
        );
      } catch (e) {
        if (requestId !== projectRequestRef.current) return;
        setDocuments([]);
        setGraphData(null);
        setFindings([]);
        setProjectAudits([]);
        setAudit(null);
        setSelectedAuditId("");
        setSelectedFinding(null);
        setError(e instanceof Error ? e.message : "Failed to load project data.");
      }
    },
    [selectedAuditId, setSelectedAuditId]
  );

  const handleAuditStatusUpdate = useCallback(
    (updated: AuditRun) => {
      setAudit(updated);
      setProjectAudits((prev) => [updated, ...prev.filter((a) => a.id !== updated.id)]);
      if (
        updated.status &&
        !["QUEUED", "RUNNING", "PROCESSING"].includes(updated.status) &&
        updated.project_id === selectedProjectId
      ) {
        void refreshProjectData(updated.project_id);
        void api.modelsHealth().then(setModelHealth).catch(() => undefined);
      }
    },
    [selectedProjectId, refreshProjectData]
  );

  const auditEvents = useAuditEventStream(audit, handleAuditStatusUpdate);
  const telemetryHistory = useSystemTelemetryPolling(
    tab === "analytics" ||
      tab === "models" ||
      tab === "system" ||
      ["QUEUED", "RUNNING", "PROCESSING"].includes(audit?.status ?? ""),
    4500
  );
  const latestTelemetry = telemetryHistory.length > 0 ? telemetryHistory[telemetryHistory.length - 1] : null;

  useEffect(() => {
    void loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadInitial() {
    try {
      const [projList, h, mh, stds, specs] = await Promise.all([
        api.listProjects(),
        api.health(),
        api.modelsHealth(),
        api.listStandards(),
        api.getAgentsRegistry().catch(() => []),
      ]);
      setProjects(projList);
      setHealth(h);
      setModelHealth(mh);
      setStandards(stds);
      setAgentSpecs(specs);
      if (projList.length > 0 && (!selectedProjectId || !projList.some((p) => p.id === selectedProjectId))) {
        setSelectedProjectId(projList[0].id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to connect to backend API.");
    }
  }

  useEffect(() => {
    if (!selectedProjectId) return;
    void refreshProjectData(selectedProjectId);
  }, [selectedProjectId, refreshProjectData]);

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    if (!newProjName.trim()) return;
    setError(null);
    try {
      const created = await api.createProject({ name: newProjName.trim(), highway_code: newProjCode });
      setProjects((prev) => [created, ...prev]);
      setSelectedProjectId(created.id);
      setNewProjName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Project creation failed.");
    }
  }

  async function handleLoadDemo() {
    setLoading(true);
    setError(null);
    try {
      const demo = await api.loadDemoProject();
      setProjects((prev) => [demo, ...prev]);
      setSelectedProjectId(demo.id);
      const run = await api.runAudit(demo.id, [
        "consistency",
        "geometry",
        "completeness",
        "compliance",
        "vision",
        "financial",
        "anomaly",
      ]);
      setAudit(run);
      setSelectedAuditId(run.id);
      const list = await api.listProjectFindings(demo.id);
      setFindings(list);
      setSelectedFinding(list[0] ?? null);
      await refreshProjectData(demo.id);
      setTab("findings");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo load failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !selectedProjectId) return;
    setLoading(true);
    setError(null);
    try {
      await api.uploadDocument(selectedProjectId, file, uploadCat, uploadRev);
      await refreshProjectData(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setLoading(false);
      e.target.value = "";
    }
  }

  async function handleRunAudit() {
    if (!selectedProjectId) return;
    setLoading(true);
    setError(null);
    const useAsync = auditMode === "balanced" || auditMode === "deep";
    try {
      const run = await api.runAudit(
        selectedProjectId,
        [
          "consistency",
          "financial",
          "geometry",
          "completeness",
          "compliance",
          "vision",
          "anomaly",
        ],
        auditMode,
        useAsync
      );
      setAudit(run);
      setSelectedAuditId(run.id);
      setReplayResult(null);
      if (useAsync) {
        setTab("agents");
      } else {
        await refreshProjectData(selectedProjectId);
        setTab("findings");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCancelAudit() {
    if (!audit) return;
    try {
      const cancelled = await api.cancelAudit(audit.id);
      setAudit(cancelled);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cancellation failed.");
    }
  }

  async function handleDeleteDocument(docId: string, filename: string) {
    if (!window.confirm(`Delete uploaded document "${filename}"? This cannot be undone.`)) return;
    setLoading(true);
    setError(null);
    try {
      await api.deleteDocument(docId);
      if (selectedProjectId) await refreshProjectData(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document deletion failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleOverrideCategory(docId: string, newCat: string) {
    try {
      await api.overrideDocumentClassification(docId, newCat);
      if (selectedProjectId) await refreshProjectData(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Classification override failed.");
    }
  }

  async function handleReview(status: "APPROVED" | "REJECTED" | "ESCALATED") {
    if (!selectedFinding) return;
    setError(null);
    try {
      const updated = await api.reviewFinding(selectedFinding.id, {
        human_review_status: status,
        human_review_notes: reviewNotes || undefined,
        reviewed_by: reviewer || "nhai.officer",
      });
      setFindings((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
      setSelectedFinding(updated);
      setReviewNotes("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review update failed.");
    }
  }

  async function handleReplayCheck() {
    if (!selectedFinding) return;
    setError(null);
    try {
      const res = await api.replayFinding(selectedFinding.id);
      setReplayResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay check failed.");
    }
  }

  async function handleOpenSourcePage(docId: string, filename: string, page: number) {
    try {
      const p = await api.getDocumentPage(docId, page);
      setPagePreview({ docId, doc: filename, page: p.page_number, text: p.raw_text });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load source page.");
    }
  }

  async function handleSearchStandards(e: React.FormEvent) {
    e.preventDefault();
    if (!stdQuery.trim()) return;
    try {
      const res = await api.searchStandards(stdQuery.trim());
      if (res.status === "NOT_EVALUATED") {
        setStdSearchResult(`NOT_EVALUATED: ${res.reason}`);
      } else {
        setStdSearchResult(
          res.results.map((r) => `${r.standard_code} (${r.title}): ${r.text}`).join("\n\n")
        );
      }
    } catch (err) {
      setStdSearchResult(err instanceof Error ? err.message : "Search failed.");
    }
  }

  const filteredFindings = useMemo(() => {
    return findings.filter((f) => {
      if (severityFilter !== "ALL" && f.severity !== severityFilter) return false;
      if (reviewFilter !== "ALL" && f.human_review_status !== reviewFilter) return false;
      if (
        searchText.trim() &&
        !`${f.title} ${f.description} ${f.engineering_entity_id}`
          .toLowerCase()
          .includes(searchText.toLowerCase())
      ) {
        return false;
      }
      return true;
    });
  }, [findings, severityFilter, reviewFilter, searchText]);

  const severityCounts = useMemo(() => {
    const counts = { Critical: 0, Major: 0, Minor: 0, Advisory: 0 };
    for (const f of findings) {
      if (f.severity in counts) counts[f.severity as keyof typeof counts] += 1;
    }
    return counts;
  }, [findings]);

  const isRunningAudit = audit?.status === "RUNNING" || audit?.status === "QUEUED" || audit?.status === "PROCESSING";

  return (
    <MotionConfig reducedMotion="user">
      <div className={`min-h-screen flex ${darkMode ? "bg-slate-950 text-slate-100" : "bg-slate-50 text-slate-900"}`}>
        {/* Sidebar Navigation (12 Command Centre Modules) */}
        <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800 shrink-0">
          <div className="p-4 border-b border-slate-800">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-base tracking-tight">
                <ShieldCheck className="w-5 h-5 text-teal-400" />
                <span>InfraAudit AI</span>
              </div>
              <button
                onClick={() => setDarkMode((d) => !d)}
                title="Toggle contrast mode"
                className="p-1 rounded hover:bg-slate-800 text-slate-400"
              >
                {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
              </button>
            </div>
            <p className="text-[11px] text-slate-400 mt-1">
              Engineering Intelligence Command Centre
            </p>
          </div>

          <nav className="flex-1 p-2.5 space-y-0.5 text-xs overflow-y-auto">
            {[
              { id: "overview", label: "Project Overview", icon: FolderKanban },
              { id: "agents", label: "Live Execution Graph", icon: Cpu },
              { id: "documents", label: "Document Monitor", icon: FileText },
              { id: "models", label: "Models & Reflection Lab", icon: Layers },
              { id: "findings", label: "Audit & Findings", icon: AlertTriangle },
              { id: "evidence", label: "Evidence Explorer", icon: Eye },
              { id: "analytics", label: "Analytics & Benchmarks", icon: BarChart3 },
              { id: "history", label: "Execution History", icon: History },
              { id: "chainage", label: "Chainage Explorer", icon: MapPin },
              { id: "graph", label: "Knowledge Graph", icon: GitBranch },
              { id: "standards", label: "Standards & RAG", icon: BookOpen },
              { id: "system", label: "System Telemetry", icon: Activity },
            ].map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                onClick={() => setTab(id as Tab)}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded text-left transition-colors ${
                  tab === id
                    ? "bg-slate-800 text-teal-300 font-medium"
                    : "text-slate-300 hover:bg-slate-800/60"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{label}</span>
              </button>
            ))}
          </nav>

          <div className="p-3 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
            <div className="font-mono">
              SSE: <span className={sseStatus === "connected" ? "text-emerald-400" : "text-slate-400"}>{sseStatus}</span>
            </div>
            <div>Decision-support only. Human appraisal officers retain final authority.</div>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="flex-1 flex flex-col min-w-0">
          <header className="bg-white text-slate-900 border-b border-slate-200 px-5 py-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <label className="text-xs font-medium text-slate-500 uppercase">Active Project</label>
              <select
                value={selectedProjectId}
                onChange={(e) => setSelectedProjectId(e.target.value)}
                className="border border-slate-300 rounded px-2.5 py-1.5 text-sm bg-white"
              >
                {projects.length === 0 && <option value="">No projects yet</option>}
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} {p.highway_code ? `(${p.highway_code})` : ""}
                  </option>
                ))}
              </select>
              {isRunningAudit && (
                <span className="font-mono text-xs px-2 py-0.5 rounded bg-blue-50 text-blue-800 border border-blue-200">
                  RUNNING ({auditEvents.length} events)
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Audit Mode"
                value={auditMode}
                onChange={(e) => setAuditMode(e.target.value as AuditMode)}
                className="border border-slate-300 rounded px-2.5 py-1.5 text-xs bg-white font-mono"
              >
                <option value="fast">Fast Audit (Deterministic)</option>
                <option value="balanced">Balanced Audit (RAG + Reflection · Live SSE)</option>
                <option value="deep">Deep Audit (Multi-Model + Chief 9B · Live SSE)</option>
              </select>
              <button
                onClick={handleLoadDemo}
                disabled={loading}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-300 bg-white text-slate-800 text-xs font-medium hover:bg-slate-100 disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5 text-teal-700" />
                <span>Load Demo Project</span>
              </button>
              {isRunningAudit ? (
                <button
                  onClick={handleCancelAudit}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-red-700 text-white text-xs font-medium hover:bg-red-800"
                >
                  <Square className="w-3.5 h-3.5" />
                  <span>Cancel Audit</span>
                </button>
              ) : (
                <button
                  onClick={handleRunAudit}
                  disabled={!selectedProjectId || documents.length === 0 || loading}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded bg-teal-700 text-white text-xs font-medium hover:bg-teal-800 disabled:opacity-50"
                >
                  <Play className="w-3.5 h-3.5" />
                  <span>{loading ? "Starting..." : "Run Multi-Pipeline Audit"}</span>
                </button>
              )}
            </div>
          </header>

          {error && (
            <div className="mx-5 mt-3 p-3 rounded bg-red-50 border border-red-200 text-red-800 text-xs flex justify-between">
              <span>{error}</span>
              <button onClick={() => setError(null)} className="underline">
                Dismiss
              </button>
            </div>
          )}

          <div className="p-5 flex-1 overflow-auto space-y-5 text-slate-900">
            {tab === "overview" && (
              <div className="space-y-5">
                <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                  <div className="bg-white p-4 rounded border border-slate-200">
                    <div className="text-[11px] text-slate-500 uppercase">Documents Ingested</div>
                    <div className="text-2xl font-semibold mt-1">{documents.length}</div>
                  </div>
                  <div className="bg-white p-4 rounded border border-slate-200">
                    <div className="text-[11px] text-slate-500 uppercase">Checks Compared</div>
                    <div className="text-2xl font-semibold mt-1">{audit?.facts_compared ?? 0}</div>
                  </div>
                  <div className="bg-white p-4 rounded border border-slate-200">
                    <div className="text-[11px] text-slate-500 uppercase">Persisted Findings</div>
                    <div className="text-2xl font-semibold mt-1">{findings.length}</div>
                  </div>
                  <div className="bg-white p-4 rounded border border-slate-200">
                    <div className="text-[11px] text-slate-500 uppercase">Execution Events</div>
                    <div className="text-2xl font-semibold mt-1 font-mono">{auditEvents.length}</div>
                  </div>
                  <div className="bg-white p-4 rounded border border-slate-200">
                    <div className="text-[11px] text-slate-500 uppercase">Audit Status</div>
                    <div className="text-xs font-mono font-semibold mt-2 text-teal-800">
                      {audit?.status ?? "NOT_RUN"}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                  <form onSubmit={handleCreateProject} className="bg-white p-5 rounded border border-slate-200 space-y-3">
                    <h2 className="font-semibold text-sm text-slate-800">Create New DPR Appraisal Project</h2>
                    <input
                      type="text"
                      placeholder="Project name (e.g., NH-44 Four-Laning)"
                      value={newProjName}
                      onChange={(e) => setNewProjName(e.target.value)}
                      className="w-full border border-slate-300 rounded px-3 py-2 text-sm"
                    />
                    <input
                      type="text"
                      placeholder="Highway code (e.g., NH-44)"
                      value={newProjCode}
                      onChange={(e) => setNewProjCode(e.target.value)}
                      className="w-full border border-slate-300 rounded px-3 py-2 text-sm"
                    />
                    <button
                      type="submit"
                      className="px-4 py-2 rounded bg-slate-900 text-white text-sm font-medium hover:bg-slate-800"
                    >
                      Create Project
                    </button>
                  </form>

                  <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
                    <h2 className="font-semibold text-sm text-slate-800">Findings Severity Distribution (Measured)</h2>
                    {findings.length === 0 ? (
                      <p className="text-sm text-slate-500">
                        Run an audit (or Load Demo Project) to view measured severity distribution.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {Object.entries(severityCounts).map(([sev, count]) => (
                          <div key={sev} className="flex items-center gap-3 text-sm">
                            <span className="w-20 text-slate-600">{sev}</span>
                            <div className="flex-1 bg-slate-100 h-4 rounded overflow-hidden">
                              <div
                                className="bg-teal-700 h-full"
                                style={{ width: `${(count / Math.max(findings.length, 1)) * 100}%` }}
                              />
                            </div>
                            <span className="w-8 text-right font-mono">{count}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {tab === "agents" && (
              <div className="space-y-5">
                <Suspense fallback={<div className="p-6 bg-white rounded border text-xs">Loading execution graph...</div>}>
                  <AgentFlowGraph
                    documents={documents}
                    audit={audit}
                    events={auditEvents}
                    models={modelHealth?.models ?? []}
                    findings={findings}
                    agentSpecs={agentSpecs}
                  />
                </Suspense>
                <AgentOrchestrationView audit={audit} agentSpecs={agentSpecs} />
              </div>
            )}

            {tab === "documents" && (
              <div className="space-y-5">
                <div className="bg-white p-5 rounded border border-slate-200 flex flex-wrap items-center gap-4">
                  <select
                    value={uploadCat}
                    onChange={(e) => setUploadCat(e.target.value)}
                    className="border border-slate-300 rounded px-3 py-2 text-sm"
                  >
                    {DOC_CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={uploadRev}
                    onChange={(e) => setUploadRev(e.target.value)}
                    placeholder="Revision (e.g., R0)"
                    className="border border-slate-300 rounded px-3 py-2 text-sm w-28"
                  />
                  <label className="inline-flex items-center gap-2 px-4 py-2 rounded bg-slate-900 text-white text-sm cursor-pointer hover:bg-slate-800">
                    <Upload className="w-4 h-4" />
                    <span>Upload PDF / CSV / XLSX / Image</span>
                    <input
                      type="file"
                      accept=".pdf,.csv,.xlsx,.png,.jpg,.jpeg,.tiff"
                      onChange={handleFileUpload}
                      className="hidden"
                    />
                  </label>
                </div>

                <div className="bg-white rounded border border-slate-200 overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-100 text-slate-600 uppercase">
                      <tr>
                        <th className="px-4 py-3">Filename</th>
                        <th className="px-4 py-3">Category (Manual Override)</th>
                        <th className="px-4 py-3">Rev</th>
                        <th className="px-4 py-3">Pages</th>
                        <th className="px-4 py-3">Support</th>
                        <th className="px-4 py-3">Lineage &amp; Page</th>
                        <th className="px-4 py-3"></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {documents.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                            No documents uploaded for this project yet.
                          </td>
                        </tr>
                      ) : (
                        documents.map((d) => (
                          <tr key={d.id}>
                            <td className="px-4 py-3 font-medium">{d.original_filename}</td>
                            <td className="px-4 py-3">
                              <select
                                aria-label={`Category for ${d.original_filename}`}
                                value={d.document_category}
                                onChange={(e) => handleOverrideCategory(d.id, e.target.value)}
                                className="border border-slate-300 rounded px-2 py-1 text-xs bg-white font-mono"
                              >
                                {DOC_CATEGORIES.map((c) => (
                                  <option key={c} value={c}>
                                    {c}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td className="px-4 py-3 font-mono">{d.revision}</td>
                            <td className="px-4 py-3">{d.page_count}</td>
                            <td className="px-4 py-3 font-mono">{d.support_level ?? d.processing_status}</td>
                            <td className="px-4 py-3 space-x-3">
                              <button
                                onClick={() => {
                                  setHighlightedDocumentId(d.id);
                                  setFilter("documentId", d.id);
                                  setTab("agents");
                                }}
                                className="text-indigo-700 hover:underline font-medium"
                              >
                                Trace Lineage
                              </button>
                              <button
                                onClick={() => handleOpenSourcePage(d.id, d.original_filename, 1)}
                                className="text-teal-700 hover:underline font-medium"
                              >
                                Page 1
                              </button>
                            </td>
                            <td className="px-4 py-3 text-right">
                              <button
                                onClick={() => handleDeleteDocument(d.id, d.original_filename)}
                                className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-red-50 text-red-600 hover:bg-red-100 transition-colors"
                                title="Delete document"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === "models" && (
              <ModelAndReflectionMonitor
                audit={audit}
                events={auditEvents}
                models={modelHealth?.models ?? []}
                findings={findings}
                telemetry={latestTelemetry}
              />
            )}

            {tab === "findings" && (
              <div className="space-y-4">
                {audit && (
                  <div className="bg-white p-4 rounded border border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs">
                    <div className="space-x-4">
                      <span>
                        <strong>Run ID:</strong> <span className="font-mono">{audit.id.slice(0, 8)}</span>
                      </span>
                      <span>
                        <strong>Status:</strong> <span className="font-mono">{audit.status}</span>
                      </span>
                      <span>
                        <strong>Checks Compared:</strong> {audit.facts_compared}
                      </span>
                      <span>
                        <strong>Executed:</strong> {audit.pipelines_executed.join(", ") || "none"}
                      </span>
                      {audit.pipelines_skipped.length > 0 && (
                        <span className="text-amber-700">
                          <strong>Not Evaluated:</strong> {audit.pipelines_skipped.join(", ")}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-slate-500">Export:</span>
                      {(["json", "csv", "pdf", "xlsx"] as const).map((fmt) => (
                        <a
                          key={fmt}
                          href={api.exportUrl(audit.id, fmt)}
                          className="px-2.5 py-1 rounded border border-slate-300 hover:bg-slate-100 uppercase font-medium"
                        >
                          {fmt}
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-3 bg-white p-4 rounded border border-slate-200">
                  <input
                    type="text"
                    placeholder="Search findings..."
                    value={searchText}
                    onChange={(e) => setSearchText(e.target.value)}
                    className="flex-1 min-w-[200px] border border-slate-300 rounded px-3 py-1.5 text-sm"
                  />
                  <select
                    value={severityFilter}
                    onChange={(e) => setSeverityFilter(e.target.value)}
                    className="border border-slate-300 rounded px-3 py-1.5 text-sm"
                  >
                    <option value="ALL">All Severities</option>
                    <option value="Critical">Critical</option>
                    <option value="Major">Major</option>
                    <option value="Minor">Minor</option>
                    <option value="Advisory">Advisory</option>
                  </select>
                  <select
                    aria-label="Filter Review Queue"
                    value={reviewFilter}
                    onChange={(e) => setReviewFilter(e.target.value)}
                    className="border border-slate-300 rounded px-3 py-1.5 text-sm"
                  >
                    <option value="ALL">All Review States</option>
                    <option value="PENDING">Pending Officer Review</option>
                    <option value="APPROVED">Approved</option>
                    <option value="REJECTED">Rejected</option>
                    <option value="ESCALATED">Escalated</option>
                  </select>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                  <div className="bg-white rounded border border-slate-200 divide-y divide-slate-200 max-h-[700px] overflow-auto">
                    {filteredFindings.length === 0 ? (
                      <div className="p-6 text-sm text-slate-500 text-center">
                        No findings match the current filter.
                      </div>
                    ) : (
                      filteredFindings.map((f) => (
                        <button
                          key={f.id}
                          onClick={() => {
                            setSelectedFinding(f);
                            setReplayResult(null);
                          }}
                          className={`w-full text-left p-4 hover:bg-slate-50 transition-colors ${
                            selectedFinding?.id === f.id ? "bg-teal-50/50 border-l-4 border-teal-700" : ""
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-1.5">
                              <span className={`text-xs px-2 py-0.5 rounded border ${SEVERITY_BADGE[f.severity]}`}>
                                {f.severity}
                              </span>
                              <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                                {f.revision_status}
                              </span>
                            </div>
                            <span className="text-xs font-mono text-slate-500">
                              {f.pipeline_name} · {f.machine_status} · {f.human_review_status}
                            </span>
                          </div>
                          <div className="font-medium text-sm mt-1.5">{f.title}</div>
                          <div className="text-xs text-slate-500 mt-1">
                            Observed: {f.observed_value} {f.comparison_value ? `vs ${f.comparison_value}` : ""}
                          </div>
                        </button>
                      ))
                    )}
                  </div>

                  {selectedFinding && (
                    <div className="bg-white rounded border border-slate-200 p-5 space-y-4">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h3 className="font-semibold text-base">{selectedFinding.title}</h3>
                          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs font-mono text-slate-600">
                            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200">
                              Status: {selectedFinding.verification_status ?? selectedFinding.machine_status}
                            </span>
                            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200">
                              Revision: {selectedFinding.revision_status}
                            </span>
                            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200">
                              Officer: {selectedFinding.human_review_status}
                            </span>
                            {selectedFinding.chief_decision && (
                              <span className="px-2 py-0.5 rounded bg-purple-50 border border-purple-200 text-purple-800">
                                Chief: {selectedFinding.chief_decision}
                              </span>
                            )}
                            {selectedFinding.applicable_standard && (
                              <span className="px-2 py-0.5 rounded bg-sky-50 border border-sky-200 text-sky-900">
                                Std: {selectedFinding.applicable_standard}
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            onClick={() => setTab("evidence")}
                            className="px-2.5 py-1.5 rounded border border-slate-300 text-xs font-medium hover:bg-slate-100"
                          >
                            Split PDF View
                          </button>
                          <button
                            onClick={handleReplayCheck}
                            className="px-3 py-1.5 rounded bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
                          >
                            Replay Check
                          </button>
                        </div>
                      </div>

                      {replayResult && replayResult.finding_id === selectedFinding.id && (
                        <div
                          className={`p-3 rounded border text-xs ${
                            replayResult.replay_status === "VERIFIED"
                              ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                              : "bg-amber-50 border-amber-200 text-amber-900"
                          }`}
                        >
                          <div className="font-semibold">
                            Deterministic Replay: {replayResult.replay_status}
                          </div>
                          <div className="mt-0.5">{replayResult.detail}</div>
                        </div>
                      )}

                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                          <div className="font-semibold text-slate-700">1. DETECTED</div>
                          <div className="text-slate-600 mt-0.5">
                            {selectedFinding.pipeline_name} ({selectedFinding.rule_id})
                          </div>
                        </div>
                        <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                          <div className="font-semibold text-slate-700">2. CHALLENGED</div>
                          <div className="text-slate-600 mt-0.5">
                            {selectedFinding.reflection_outcome ?? "Critic checked entity & units"}
                          </div>
                        </div>
                        <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                          <div className="font-semibold text-slate-700">3. VERIFIED</div>
                          <div className="text-slate-600 mt-0.5">
                            {selectedFinding.machine_status} ({selectedFinding.verification_checks.length} checks)
                          </div>
                        </div>
                        <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
                          <div className="font-semibold text-slate-700">4. EXPLAINED</div>
                          <div className="text-slate-600 mt-0.5">
                            Diff: {selectedFinding.numerical_difference ?? "N/A"} {selectedFinding.units ?? ""}
                          </div>
                        </div>
                      </div>

                      <p className="text-sm text-slate-700">{selectedFinding.description}</p>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {selectedFinding.supporting_references.map((ref, idx) => (
                          <div key={idx} className="p-3 rounded border border-slate-200 bg-slate-50 text-xs space-y-1.5">
                            <div className="font-semibold text-slate-800">{ref.original_filename}</div>
                            <div className="text-slate-500">
                              Page {ref.page_number} · {ref.extraction_method}
                            </div>
                            <p className="text-slate-700 bg-white p-2 rounded border border-slate-200 max-h-24 overflow-auto">
                              {ref.source_text}
                            </p>
                            <button
                              onClick={() =>
                                handleOpenSourcePage(ref.document_id, ref.original_filename, ref.page_number)
                              }
                              className="text-teal-700 hover:underline font-medium"
                            >
                              Open Source Page &amp; Image
                            </button>
                          </div>
                        ))}
                      </div>

                      <div className="border-t border-slate-200 pt-4 space-y-2">
                        <h4 className="text-xs font-semibold uppercase text-slate-500">Human Expert Review</h4>
                        <input
                          type="text"
                          value={reviewer}
                          onChange={(e) => setReviewer(e.target.value)}
                          placeholder="Reviewer ID"
                          className="w-full border border-slate-300 rounded px-3 py-1.5 text-sm"
                        />
                        <textarea
                          value={reviewNotes}
                          onChange={(e) => setReviewNotes(e.target.value)}
                          placeholder="Engineering appraisal notes..."
                          className="w-full border border-slate-300 rounded px-3 py-1.5 text-sm"
                          rows={2}
                        />
                        <div className="flex gap-2">
                          <button
                            onClick={() => handleReview("APPROVED")}
                            className="px-3 py-1.5 rounded bg-emerald-700 text-white text-xs font-medium hover:bg-emerald-800"
                          >
                            Approve
                          </button>
                          <button
                            onClick={() => handleReview("REJECTED")}
                            className="px-3 py-1.5 rounded bg-red-700 text-white text-xs font-medium hover:bg-red-800"
                          >
                            Reject
                          </button>
                          <button
                            onClick={() => handleReview("ESCALATED")}
                            className="px-3 py-1.5 rounded bg-amber-600 text-white text-xs font-medium hover:bg-amber-700"
                          >
                            Escalate
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}

            {tab === "evidence" && (
              <Suspense fallback={<div className="p-6 bg-white rounded border text-xs">Loading PDF.js Evidence Explorer...</div>}>
                <EvidenceExplorer finding={selectedFinding} />
              </Suspense>
            )}

            {tab === "analytics" && (
              <div className="space-y-5">
                <div className="bg-white p-4 rounded border border-slate-200 flex items-center justify-between">
                  <div>
                    <h2 className="font-semibold text-sm">Analytics &amp; Benchmark Laboratory</h2>
                    <p className="text-xs text-slate-500">
                      Every chart reads directly from persisted backend records, live psutil/Ollama telemetry, and controlled benchmarks.
                    </p>
                  </div>
                  <button
                    onClick={async () => {
                      setLoading(true);
                      try {
                        const res = await api.runBenchmarks();
                        setBenchmarkData(res);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Benchmark run failed.");
                      } finally {
                        setLoading(false);
                      }
                    }}
                    className="px-3 py-1.5 rounded bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
                  >
                    Run Benchmark Suite
                  </button>
                </div>

                <Suspense fallback={<div className="p-6 bg-white rounded border text-xs">Loading Recharts analytics...</div>}>
                  <AnalyticsDashboard
                    documents={documents}
                    audit={audit}
                    events={auditEvents}
                    models={modelHealth?.models ?? []}
                    findings={findings}
                    telemetryHistory={telemetryHistory}
                    benchmarkData={benchmarkData}
                    onSelectDocument={(id) => {
                      setFilter("documentId", id);
                      setTab("documents");
                    }}
                  />
                </Suspense>
              </div>
            )}

            {tab === "history" && (
              <div className="space-y-5">
                <div className="bg-white p-4 rounded border border-slate-200 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="font-semibold text-sm">Historical Audit Runs &amp; Event Ledger</h2>
                    <p className="text-xs text-slate-500">
                      Select any previous audit run to load its monotonic event trace and replay it in Live Execution Graph.
                    </p>
                  </div>
                  <select
                    aria-label="Historical Audit Run"
                    value={audit?.id ?? ""}
                    onChange={(e) => {
                      const chosen = projectAudits.find((a) => a.id === e.target.value) ?? null;
                      setAudit(chosen);
                      if (chosen) setSelectedAuditId(chosen.id);
                    }}
                    className="border border-slate-300 rounded px-3 py-1.5 text-xs font-mono bg-white"
                  >
                    {projectAudits.length === 0 && <option value="">No audit runs yet</option>}
                    {projectAudits.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.id.slice(0, 8)} · {a.audit_mode ?? "fast"} · {a.status} · {a.findings_count} findings
                      </option>
                    ))}
                  </select>
                </div>

                <div className="bg-white rounded border border-slate-200 overflow-auto max-h-[540px]">
                  <table className="w-full text-xs text-left font-mono">
                    <thead className="bg-slate-100 text-slate-600 uppercase sticky top-0">
                      <tr>
                        <th className="px-3 py-2">#</th>
                        <th className="px-3 py-2">Event Type</th>
                        <th className="px-3 py-2">Pipeline</th>
                        <th className="px-3 py-2">Agent</th>
                        <th className="px-3 py-2">Model</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2">Iter</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {auditEvents.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="px-4 py-6 text-center text-slate-500 font-sans">
                            No monotonic events recorded for this audit run yet.
                          </td>
                        </tr>
                      ) : (
                        auditEvents.map((ev) => (
                          <tr key={ev.id}>
                            <td className="px-3 py-1.5">{ev.sequence_number}</td>
                            <td className="px-3 py-1.5 font-semibold">{ev.event_type}</td>
                            <td className="px-3 py-1.5">{ev.pipeline_id ?? "-"}</td>
                            <td className="px-3 py-1.5">{ev.agent_id ?? "-"}</td>
                            <td className="px-3 py-1.5">{ev.model_id ?? "-"}</td>
                            <td className="px-3 py-1.5">{ev.current_status ?? "-"}</td>
                            <td className="px-3 py-1.5">{ev.reflection_iteration}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === "chainage" && (
              <div className="bg-white p-5 rounded border border-slate-200 space-y-4">
                <h2 className="font-semibold text-sm">Linear Highway Chainage Explorer (Findings &amp; Segments)</h2>
                {findings.length === 0 ? (
                  <p className="text-sm text-slate-500">Run an audit to view findings along the highway chainage axis.</p>
                ) : (
                  <div className="space-y-2">
                    {findings.map((f) => (
                      <div key={f.id} className="flex items-center gap-4 p-3 rounded border border-slate-200 bg-slate-50 text-xs">
                        <span className={`px-2 py-0.5 rounded border ${SEVERITY_BADGE[f.severity]}`}>{f.severity}</span>
                        <span className="font-mono text-slate-600 w-44 truncate">{f.engineering_entity_id}</span>
                        <span className="flex-1 font-medium">{f.title}</span>
                        <button
                          onClick={() => {
                            setSelectedFinding(f);
                            setTab("findings");
                          }}
                          className="text-teal-700 hover:underline font-medium"
                        >
                          Inspect
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {tab === "graph" && (
              <div className="bg-white p-5 rounded border border-slate-200 space-y-4">
                <h2 className="font-semibold text-sm">
                  Engineering Evidence Graph ({graphData?.node_count ?? 0} nodes, {graphData?.edge_count ?? 0} edges)
                </h2>
                {!graphData || graphData.nodes.length === 0 ? (
                  <p className="text-sm text-slate-500">Ingest documents and run an audit to populate the evidence graph.</p>
                ) : (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <div className="space-y-1.5 max-h-96 overflow-auto border border-slate-200 rounded p-3">
                      {graphData.nodes.map((n) => (
                        <button
                          key={n.id}
                          onClick={() => setSelectedNodeId(n.id)}
                          className={`w-full text-left px-3 py-2 rounded text-xs flex justify-between ${
                            selectedNodeId === n.id ? "bg-teal-50 border border-teal-300" : "hover:bg-slate-50"
                          }`}
                        >
                          <span className="font-medium truncate mr-2">{n.label}</span>
                          <span className="text-slate-500 font-mono">{n.node_type}</span>
                        </button>
                      ))}
                    </div>
                    <div className="border border-slate-200 rounded p-4 text-xs space-y-2">
                      <h3 className="font-semibold text-slate-700">Connected Relationships</h3>
                      {!selectedNodeId ? (
                        <p className="text-slate-500">Click a graph node to inspect its evidence links.</p>
                      ) : (
                        graphData.edges
                          .filter((e) => e.source === selectedNodeId || e.target === selectedNodeId)
                          .map((e, idx) => (
                            <div key={idx} className="p-2 bg-slate-50 rounded border border-slate-200 font-mono">
                              {e.source} --[{e.relation}]--&gt; {e.target}
                            </div>
                          ))
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            {tab === "standards" && (
              <div className="space-y-4">
                <form onSubmit={handleSearchStandards} className="bg-white p-4 rounded border border-slate-200 flex gap-3">
                  <input
                    type="text"
                    value={stdQuery}
                    onChange={(e) => setStdQuery(e.target.value)}
                    placeholder="Query local IRC / MoRTH standards..."
                    className="flex-1 border border-slate-300 rounded px-3 py-1.5 text-sm"
                  />
                  <button
                    type="submit"
                    className="px-4 py-1.5 rounded bg-slate-900 text-white text-sm font-medium"
                  >
                    Search Standards
                  </button>
                </form>
                {stdSearchResult && (
                  <pre className="bg-white p-4 rounded border border-slate-200 text-xs whitespace-pre-wrap">
                    {stdSearchResult}
                  </pre>
                )}
                <div className="bg-white rounded border border-slate-200 divide-y divide-slate-200">
                  {standards.map((s) => (
                    <div key={s.clause_id} className="p-4 text-sm">
                      <div className="font-semibold text-slate-800">
                        {s.standard_code} — {s.title}
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5">Applicability: {s.applicability}</div>
                      <p className="text-slate-700 mt-1.5 text-xs">{s.text}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {tab === "system" && (
              <div className="space-y-5">
                <div className="bg-white p-5 rounded border border-slate-200 space-y-2">
                  <h2 className="font-semibold text-sm">Backend &amp; Live Hardware Telemetry</h2>
                  <div className="flex flex-wrap items-center gap-4 text-xs font-mono">
                    <span className="inline-flex items-center gap-1.5">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      API Status: {health?.status ?? "unknown"} (DB OK: {String(health?.database_ok ?? false)})
                    </span>
                    {latestTelemetry && (
                      <>
                        <span>CPU: {latestTelemetry.cpu_percent}%</span>
                        <span>
                          RAM: {(latestTelemetry.memory_used_mb / 1024).toFixed(1)} /{" "}
                          {(latestTelemetry.memory_total_mb / 1024).toFixed(1)} GB
                        </span>
                        <span>Loaded Models: {latestTelemetry.loaded_models.join(", ") || "None"}</span>
                      </>
                    )}
                  </div>
                </div>

                <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
                  <h2 className="font-semibold text-sm">
                    Central Model Registry ({modelHealth?.endpoint}) · Degraded: {modelHealth?.degraded_count ?? 0} · Unavailable: {modelHealth?.unavailable_count ?? 0}
                  </h2>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-100 text-slate-600 uppercase">
                        <tr>
                          <th className="px-3 py-2">Model</th>
                          <th className="px-3 py-2">Modality</th>
                          <th className="px-3 py-2">Role</th>
                          <th className="px-3 py-2">Status</th>
                          <th className="px-3 py-2">Fallback</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200">
                        {modelHealth?.models.map((m) => (
                          <tr key={m.name}>
                            <td className="px-3 py-2 font-mono font-medium">{m.name}</td>
                            <td className="px-3 py-2">{m.modality ?? "text"}</td>
                            <td className="px-3 py-2">{m.role ?? ""}</td>
                            <td className="px-3 py-2 font-mono">{m.availability ?? (m.available ? "AVAILABLE" : "UNAVAILABLE")}</td>
                            <td className="px-3 py-2 text-slate-500">{m.fallback ?? "-"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Quick Source Page Modal */}
          {pagePreview && (
            <div className="fixed inset-0 bg-slate-900/60 flex items-center justify-center p-4 z-50">
              <div className="bg-white text-slate-900 rounded border border-slate-300 max-w-4xl w-full p-5 space-y-3 max-h-[90vh] overflow-auto">
                <div className="flex justify-between items-center">
                  <h3 className="font-semibold text-sm">
                    {pagePreview.doc} — Page {pagePreview.page}
                  </h3>
                  <button onClick={() => setPagePreview(null)} className="text-xs underline">
                    Close
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="border border-slate-200 rounded p-2 bg-slate-100 flex items-center justify-center">
                    <img
                      src={api.pageImageUrl(pagePreview.docId, pagePreview.page)}
                      alt={`${pagePreview.doc} p.${pagePreview.page}`}
                      className="max-h-96 object-contain"
                    />
                  </div>
                  <pre className="bg-slate-50 p-3 rounded border border-slate-200 text-xs max-h-96 overflow-auto whitespace-pre-wrap">
                    {pagePreview.text}
                  </pre>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </MotionConfig>
  );
}
