import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Cpu,
  FileText,
  FolderKanban,
  GitBranch,
  MapPin,
  Play,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { AgentOrchestrationView } from "./components/AgentOrchestrationView";
import { api } from "./services/api";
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

type Tab = "overview" | "documents" | "findings" | "agents" | "chainage" | "graph" | "standards" | "system";

const SEVERITY_BADGE: Record<string, string> = {
  Critical: "bg-red-100 text-red-800 border-red-300",
  Major: "bg-amber-100 text-amber-800 border-amber-300",
  Minor: "bg-sky-100 text-sky-800 border-sky-300",
  Advisory: "bg-slate-100 text-slate-700 border-slate-300",
};

export default function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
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

  useEffect(() => {
    void loadInitial();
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
      if (projList.length > 0 && !selectedProjectId) {
        setSelectedProjectId(projList[0].id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to connect to backend API.");
    }
  }

  useEffect(() => {
    if (!selectedProjectId) return;
    void refreshProjectData(selectedProjectId);
  }, [selectedProjectId]);

  async function refreshProjectData(pid: string) {
    try {
      const [docs, g, projFindings, projAudits] = await Promise.all([
        api.listDocuments(pid),
        api.getEvidenceGraph(pid),
        api.listProjectFindings(pid),
        api.listProjectAudits(pid).catch(() => []),
      ]);
      setDocuments(docs);
      setGraphData(g);
      setFindings(projFindings);
      if (projAudits.length > 0) {
        setAudit(projAudits[0]);
      }
      setSelectedFinding((prev) =>
        prev ? projFindings.find((f) => f.id === prev.id) ?? projFindings[0] ?? null : projFindings[0] ?? null
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load project data.");
    }
  }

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
        "vision",
        "financial",
        "anomaly",
      ]);
      setAudit(run);
      const list = await api.listFindings(run.id);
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
        auditMode
      );
      setAudit(run);
      setReplayResult(null);
      const list = await api.listProjectFindings(selectedProjectId);
      setFindings(list);
      setSelectedFinding(list[0] ?? null);
      await refreshProjectData(selectedProjectId);
      setTab("findings");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit failed.");
    } finally {
      setLoading(false);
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
  }, [findings, severityFilter, searchText]);

  const severityCounts = useMemo(() => {
    const counts = { Critical: 0, Major: 0, Minor: 0, Advisory: 0 };
    for (const f of findings) {
      if (f.severity in counts) counts[f.severity as keyof typeof counts] += 1;
    }
    return counts;
  }, [findings]);

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800">
        <div className="p-5 border-b border-slate-800">
          <div className="flex items-center gap-2 font-semibold text-base tracking-tight">
            <ShieldCheck className="w-5 h-5 text-teal-400" />
            <span>InfraAudit AI</span>
          </div>
          <p className="text-xs text-slate-400 mt-1">Detect. Challenge. Verify. Explain.</p>
        </div>

        <nav className="flex-1 p-3 space-y-1 text-sm">
          {[
            { id: "overview", label: "Project Overview", icon: FolderKanban },
            { id: "documents", label: "Document Workspace", icon: FileText },
            { id: "findings", label: "Audit & Findings", icon: AlertTriangle },
            { id: "agents", label: "Agent Workflow", icon: Cpu },
            { id: "chainage", label: "Chainage Explorer", icon: MapPin },
            { id: "graph", label: "Evidence Graph", icon: GitBranch },
            { id: "standards", label: "Standards Library", icon: BookOpen },
            { id: "system", label: "System & Benchmarks", icon: Activity },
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
              <Icon className="w-4 h-4" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800 text-xs text-slate-400">
          Decision-support only. Human appraisal officers retain final engineering authority.
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-6 py-3 flex flex-wrap items-center justify-between gap-3">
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
          </div>

          <div className="flex items-center gap-2">
            <select
              aria-label="Audit Mode"
              value={auditMode}
              onChange={(e) => setAuditMode(e.target.value as AuditMode)}
              className="border border-slate-300 rounded px-2.5 py-1.5 text-sm bg-white"
            >
              <option value="fast">Fast Audit</option>
              <option value="balanced">Balanced Audit (RAG + Reflection)</option>
              <option value="deep">Deep Audit (Multi-Model + Chief 9B)</option>
            </select>
            <button
              onClick={handleLoadDemo}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-300 bg-white text-slate-800 text-sm font-medium hover:bg-slate-100 disabled:opacity-50"
            >
              <Sparkles className="w-4 h-4 text-teal-700" />
              <span>Load Demo Project</span>
            </button>
            <button
              onClick={handleRunAudit}
              disabled={!selectedProjectId || documents.length === 0 || loading}
              className="inline-flex items-center gap-2 px-4 py-1.5 rounded bg-teal-700 text-white text-sm font-medium hover:bg-teal-800 disabled:opacity-50"
            >
              <Play className="w-4 h-4" />
              <span>{loading ? "Running..." : "Run Multi-Pipeline Audit"}</span>
            </button>
          </div>
        </header>

        {error && (
          <div className="mx-6 mt-4 p-3 rounded bg-red-50 border border-red-200 text-red-800 text-sm flex justify-between">
            <span>{error}</span>
            <button onClick={() => setError(null)} className="underline text-xs">
              Dismiss
            </button>
          </div>
        )}

        <div className="p-6 flex-1 overflow-auto space-y-6">
          {tab === "overview" && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase">Documents Ingested</div>
                  <div className="text-2xl font-semibold mt-1">{documents.length}</div>
                </div>
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase">Checks Compared</div>
                  <div className="text-2xl font-semibold mt-1">{audit?.facts_compared ?? 0}</div>
                </div>
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase">Verified Findings</div>
                  <div className="text-2xl font-semibold mt-1">{findings.length}</div>
                </div>
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase">Audit Status</div>
                  <div className="text-sm font-semibold font-mono mt-2">{audit?.status ?? "NOT_RUN"}</div>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <form onSubmit={handleCreateProject} className="bg-white p-5 rounded border border-slate-200 space-y-3">
                  <h2 className="font-semibold text-sm text-slate-800">Create Highway Project</h2>
                  <input
                    type="text"
                    placeholder="Project Name (e.g., NH-44 Four-Laning)"
                    value={newProjName}
                    onChange={(e) => setNewProjName(e.target.value)}
                    className="w-full border border-slate-300 rounded px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    placeholder="Highway Code (e.g., NH-44)"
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
                    <p className="text-sm text-slate-500">Run an audit (or Load Demo Project) to view measured severity distribution.</p>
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

          {tab === "documents" && (
            <div className="space-y-5">
              <div className="bg-white p-5 rounded border border-slate-200 flex flex-wrap items-center gap-4">
                <select
                  value={uploadCat}
                  onChange={(e) => setUploadCat(e.target.value)}
                  className="border border-slate-300 rounded px-3 py-2 text-sm"
                >
                  <option value="DPR_CHAPTER">DPR Chapter</option>
                  <option value="TECHNICAL_SCHEDULE">Technical Schedule</option>
                  <option value="BOQ">BOQ</option>
                  <option value="DRAWING">Engineering Drawing</option>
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
                  <span>Upload PDF / CSV / XLSX</span>
                  <input type="file" accept=".pdf,.csv,.xlsx" onChange={handleFileUpload} className="hidden" />
                </label>
              </div>

              <div className="bg-white rounded border border-slate-200 overflow-hidden">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-100 text-slate-600 text-xs uppercase">
                    <tr>
                      <th className="px-4 py-3">Filename</th>
                      <th className="px-4 py-3">Category</th>
                      <th className="px-4 py-3">Rev</th>
                      <th className="px-4 py-3">Pages</th>
                      <th className="px-4 py-3">Support</th>
                      <th className="px-4 py-3">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {documents.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                          No documents uploaded for this project yet.
                        </td>
                      </tr>
                    ) : (
                      documents.map((d) => (
                        <tr key={d.id}>
                          <td className="px-4 py-3 font-medium">{d.original_filename}</td>
                          <td className="px-4 py-3">{d.document_category}</td>
                          <td className="px-4 py-3 font-mono">{d.revision}</td>
                          <td className="px-4 py-3">{d.page_count}</td>
                          <td className="px-4 py-3 font-mono text-xs">{d.support_level ?? d.processing_status}</td>
                          <td className="px-4 py-3">
                            <button
                              onClick={() => handleOpenSourcePage(d.id, d.original_filename, 1)}
                              className="text-teal-700 hover:underline text-xs font-medium"
                            >
                              Inspect Page 1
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
                      <strong>Config:</strong> <span className="font-mono">v{audit.config_version ?? "2.0.0"}</span>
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
                  className="border border-slate-300 rounded px-3 py-1.5 text-sm w-64"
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
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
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
                    <div className="flex items-start justify-between gap-3">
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
                            <span className="px-2 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800">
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
                      <button
                        onClick={handleReplayCheck}
                        className="px-3 py-1.5 rounded bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 shrink-0"
                      >
                        Replay Check
                      </button>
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

                    {/* Detect. Challenge. Verify. Explain. */}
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

                    <div className="space-y-2">
                      <h4 className="text-xs font-semibold uppercase text-slate-500">
                        Side-by-Side Source Evidence ({selectedFinding.supporting_references.length})
                      </h4>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {selectedFinding.supporting_references.map((ref, idx) => (
                          <div key={idx} className="p-3 rounded border border-slate-200 bg-slate-50 text-xs space-y-1.5">
                            <div className="font-semibold text-slate-800">{ref.original_filename}</div>
                            <div className="text-slate-500">
                              Page {ref.page_number} · {ref.extraction_method}
                            </div>
                            {ref.bounding_box && (
                              <div className="font-mono text-[11px] text-slate-500">
                                BBox: [{ref.bounding_box.x0}, {ref.bounding_box.y0}, {ref.bounding_box.x1}, {ref.bounding_box.y1}]
                              </div>
                            )}
                            <p className="text-slate-700 bg-white p-2 rounded border border-slate-200 max-h-24 overflow-auto">
                              {ref.source_text}
                            </p>
                            <button
                              onClick={() =>
                                handleOpenSourcePage(ref.document_id, ref.original_filename, ref.page_number)
                              }
                              className="text-teal-700 hover:underline font-medium"
                            >
                              Open Source Page & Image
                            </button>
                          </div>
                        ))}
                      </div>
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

          {tab === "agents" && (
            <AgentOrchestrationView audit={audit} agentSpecs={agentSpecs} />
          )}

          {tab === "chainage" && (
            <div className="bg-white p-5 rounded border border-slate-200 space-y-4">
              <h2 className="font-semibold text-sm">Linear Highway Chainage Explorer (Findings & Segments)</h2>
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
            <div className="space-y-6">
              <div className="bg-white p-5 rounded border border-slate-200 space-y-2">
                <h2 className="font-semibold text-sm">Backend Health</h2>
                <div className="flex items-center gap-2 text-sm">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>API Status: {health?.status ?? "unknown"}</span>
                </div>
                <div className="text-xs text-slate-500">Database OK: {String(health?.database_ok ?? false)}</div>
              </div>

              <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-sm">Reproducible Ablation Benchmarks</h2>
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
                {benchmarkData && (
                  <pre className="bg-slate-50 p-3 rounded border border-slate-200 text-xs max-h-80 overflow-auto">
                    {JSON.stringify(benchmarkData, null, 2)}
                  </pre>
                )}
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

        {/* Source Page & Rendered Image Modal */}
        {pagePreview && (
          <div className="fixed inset-0 bg-slate-900/60 flex items-center justify-center p-4 z-50">
            <div className="bg-white rounded border border-slate-300 max-w-4xl w-full p-5 space-y-3 max-h-[90vh] overflow-auto">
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
  );
}
