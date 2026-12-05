import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  AuditExecutionEvent,
  AuditRun,
  DocumentItem,
  Finding,
  ModelTelemetryInfo,
  SystemTelemetry,
} from "../../types/api";

interface ChartsProps {
  documents: DocumentItem[];
  audit: AuditRun | null;
  events: AuditExecutionEvent[];
  models: ModelTelemetryInfo[];
  findings: Finding[];
  telemetryHistory: SystemTelemetry[];
  benchmarkData: Record<string, unknown> | null;
  onSelectDocument?: (docId: string) => void;
}

export function AnalyticsDashboard({
  documents,
  audit,
  events,
  models,
  findings,
  telemetryHistory,
  benchmarkData,
  onSelectDocument,
}: ChartsProps) {
  const [modelMetric, setModelMetric] = useState<
    "total_inference_seconds" | "mean_latency_seconds" | "last_load_ms" | "inference_calls"
  >("total_inference_seconds");

  // Chart A: Document coverage (pages processed / pending / failed / skipped)
  const docCoverageData = useMemo(
    () =>
      documents.map((d) => {
        const failed = d.processing_status === "FAILED" ? d.page_count : 0;
        const skipped = d.support_level === "UNSUPPORTED" ? d.page_count : 0;
        const pending = d.processing_status === "PENDING" ? d.page_count : 0;
        const processed = Math.max(0, d.page_count - failed - skipped - pending);
        return {
          id: d.id,
          name: d.original_filename.slice(0, 22),
          processed,
          pending,
          failed,
          skipped,
        };
      }),
    [documents]
  );

  // Chart B: Pipeline status counts
  const pipelineStatusData = useMemo(() => {
    const req = new Set([
      ...(audit?.pipelines_requested ?? []),
      ...(audit?.pipelines_executed ?? []),
      ...(audit?.pipelines_skipped ?? []),
    ]);
    return Array.from(req).map((p) => {
      const done = audit?.pipelines_executed?.includes(p) ? 1 : 0;
      const failedEv = events.filter((e) => e.pipeline_id === p && e.event_type === "AGENT_FAILED").length;
      const runningEv =
        events.some((e) => e.pipeline_id === p && e.current_status === "RUNNING") && !done ? 1 : 0;
      const unresolved = findings.filter(
        (f) => f.pipeline_name === p && f.machine_status !== "VERIFIED_CANDIDATE"
      ).length;
      const skipped = audit?.pipelines_skipped?.includes(p) ? 1 : 0;
      return {
        name: p,
        completed: done,
        running: runningEv,
        queued: skipped,
        failed: failedEv,
        unresolved,
      };
    });
  }, [audit, events, findings]);

  // Chart C: Findings by Document and Severity
  const findingsSeverityData = useMemo(() => {
    const byDoc = new Map<string, Record<string, number | string>>();
    for (const f of findings) {
      const refName = f.supporting_references[0]?.original_filename || "Unknown";
      const cur = byDoc.get(refName) ?? {
        name: refName.slice(0, 22),
        Critical: 0,
        Major: 0,
        Minor: 0,
        Advisory: 0,
        Unresolved: 0,
      };
      const sev = f.severity in cur ? f.severity : "Advisory";
      cur[sev] = Number(cur[sev] || 0) + 1;
      if (f.machine_status !== "VERIFIED_CANDIDATE") {
        cur.Unresolved = Number(cur.Unresolved || 0) + 1;
      }
      byDoc.set(refName, cur);
    }
    return Array.from(byDoc.values());
  }, [findings]);

  // Chart D: Model Duration / Calls (single selectable metric)
  const modelChartData = useMemo(
    () =>
      models
        .filter((m) => m.provider === "ollama" || (m.inference_calls ?? 0) > 0)
        .map((m) => ({
          name: m.name,
          value: Number(m[modelMetric] ?? 0),
        })),
    [models, modelMetric]
  );

  // Chart E: Agent execution timeline rows
  const timelineRows = useMemo(() => {
    const traces = audit?.agent_traces ?? [];
    return traces.map((tr, idx) => ({
      idx: idx + 1,
      agent: tr.agent_name,
      model: tr.model_name,
      duration_ms: tr.duration_ms,
      status: tr.status,
      decision: tr.decision ?? "-",
    }));
  }, [audit]);

  // Chart F: Live RAM & CPU Telemetry series
  const telemetryData = useMemo(
    () =>
      telemetryHistory.map((t, i) => ({
        t: `#${i + 1}`,
        used_ram_gb: Number((t.memory_used_mb / 1024).toFixed(2)),
        avail_ram_gb: Number((t.memory_available_mb / 1024).toFixed(2)),
        cpu_pct: t.cpu_percent,
        ollama_ram_gb: t.ollama_rss_mb ? Number((t.ollama_rss_mb / 1024).toFixed(2)) : 0,
      })),
    [telemetryHistory]
  );

  // Chart G: Reflection effectiveness counts
  const reflectionSummaryData = useMemo(() => {
    const refl = audit?.reflection_history ?? [];
    const revisedCount = refl.filter((r) => Boolean(r.revised_conclusion)).length;
    const disagreements = refl.reduce((acc, r) => acc + r.critic_objections.length, 0);
    const resolvedDisagreements = refl.filter(
      (r) => r.critic_objections.length > 0 && r.evaluator_decision === "ACCEPT"
    ).length;
    return [
      { stage: "Candidates", count: findings.length + (audit?.rejected_findings_count ?? 0) },
      { stage: "Revised Steps", count: revisedCount },
      { stage: "Rejected", count: audit?.rejected_findings_count ?? 0 },
      { stage: "Critic Objections", count: disagreements },
      { stage: "Resolved", count: resolvedDisagreements },
      { stage: "Unresolved", count: audit?.unresolved_findings_count ?? 0 },
    ];
  }, [audit, findings]);

  // Chart I: RAG retrieval analytics
  const ragStats = useMemo(() => {
    const rts = audit?.retrieval_traces ?? [];
    let accepted = 0;
    let rejected = 0;
    let corrective = 0;
    for (const r of rts) {
      if (r.decision === "AUTHENTICATED") accepted += 1;
      else rejected += 1;
      if (r.corrective_retry) corrective += 1;
    }
    return { total: rts.length, accepted, rejected, corrective };
  }, [audit]);

  // Chart J: Unique findings flow summary
  const flowCounts = useMemo(() => {
    const confirmed = findings.filter((f) => f.machine_status === "VERIFIED_CANDIDATE").length;
    const review = findings.filter((f) => f.machine_status !== "VERIFIED_CANDIDATE").length;
    const rejected = audit?.rejected_findings_count ?? 0;
    return [
      { stage: "1. Candidates", count: confirmed + review + rejected },
      { stage: "2. Confirmed", count: confirmed },
      { stage: "3. Human Review", count: review },
      { stage: "4. Rejected", count: rejected },
    ];
  }, [audit, findings]);

  // Chart K: Measured ablation benchmark comparison
  const benchmarkChartRows = useMemo(() => {
    const list = (benchmarkData?.ablation_configs_a_to_k ?? []) as Array<Record<string, unknown>>;
    return list
      .filter((r) => r.status === "MEASURED")
      .map((r) => ({
        id: String(r.config_id),
        precision: Number(r.precision ?? 0),
        recall: Number(r.recall ?? 0),
        fp_rate: Number(r.fp_rate ?? 0),
        latency_s: Number((Number(r.processing_time_ms ?? 0) / 1000).toFixed(2)),
      }));
  }, [benchmarkData]);

  // Chart L: Audit completeness & abstention check
  const completenessData = useMemo(() => {
    const led = audit?.coverage_ledger;
    return [
      { label: "Applicable", count: led?.applicable_checks?.length ?? 0 },
      { label: "Completed", count: led?.completed_checks?.length ?? 0 },
      { label: "Skipped", count: led?.skipped_checks?.length ?? 0 },
      { label: "Unsupported", count: led?.unsupported_checks?.length ?? 0 },
      { label: "Unresolved", count: led?.unresolved_checks?.length ?? 0 },
    ];
  }, [audit]);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Chart A */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Chart A · Document Processing Coverage (Pages)
          </h3>
          {docCoverageData.length === 0 ? (
            <p className="text-xs text-slate-500">No documents ingested yet.</p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={docCoverageData} layout="vertical" onClick={(e) => {
                  const id = (e as { activePayload?: Array<{ payload?: { id?: string } }> })?.activePayload?.[0]?.payload?.id;
                  if (id && onSelectDocument) onSelectDocument(id);
                }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="processed" stackId="a" fill="#0f766e" />
                  <Bar dataKey="pending" stackId="a" fill="#94a3b8" />
                  <Bar dataKey="skipped" stackId="a" fill="#f59e0b" />
                  <Bar dataKey="failed" stackId="a" fill="#dc2626" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Chart B */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Chart B · Pipeline Execution Status
          </h3>
          {pipelineStatusData.length === 0 ? (
            <p className="text-xs text-slate-500">Run an audit to view pipeline execution metrics.</p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={pipelineStatusData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="completed" stackId="b" fill="#10b981" />
                  <Bar dataKey="running" stackId="b" fill="#2563eb" />
                  <Bar dataKey="queued" stackId="b" fill="#94a3b8" />
                  <Bar dataKey="unresolved" stackId="b" fill="#f59e0b" />
                  <Bar dataKey="failed" stackId="b" fill="#ef4444" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Chart C */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Chart C · Findings by Document & Severity
          </h3>
          {findingsSeverityData.length === 0 ? (
            <p className="text-xs text-slate-500">Zero findings recorded for current selection.</p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={findingsSeverityData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="Critical" stackId="c" fill="#b91c1c" />
                  <Bar dataKey="Major" stackId="c" fill="#d97706" />
                  <Bar dataKey="Minor" stackId="c" fill="#0284c7" />
                  <Bar dataKey="Advisory" stackId="c" fill="#64748b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Chart D */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-semibold uppercase text-slate-700">
              Chart D · Model Execution Metric
            </h3>
            <select
              aria-label="Model Metric"
              value={modelMetric}
              onChange={(e) => setModelMetric(e.target.value as typeof modelMetric)}
              className="border border-slate-300 rounded px-2 py-0.5 text-xs"
            >
              <option value="total_inference_seconds">Total Inference (s)</option>
              <option value="mean_latency_seconds">Mean Latency (s)</option>
              <option value="last_load_ms">Last Load Time (ms)</option>
              <option value="inference_calls">Inference Calls</option>
            </select>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={modelChartData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={125} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#334155" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart F: Live Telemetry */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Chart F · Live Workstation Resource Utilisation (psutil + Ollama)
          </h3>
          {telemetryData.length === 0 ? (
            <p className="text-xs text-slate-500">Sampling local RAM & CPU telemetry...</p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={telemetryData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="t" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="used_ram_gb" stroke="#0f766e" name="Used RAM (GB)" dot={false} />
                  <Line type="monotone" dataKey="avail_ram_gb" stroke="#2563eb" name="Avail RAM (GB)" dot={false} />
                  <Line type="monotone" dataKey="cpu_pct" stroke="#d97706" name="CPU %" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Chart G & J: Reflection & Flow */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-3">
            Charts G &amp; J · Reflection Effectiveness &amp; Unique Finding Flow
          </h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[...flowCounts, ...reflectionSummaryData.slice(1)]}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="stage" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart L & I: Audit Completeness & RAG Analytics */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-2">
            Charts I &amp; L · Audit Completeness &amp; Hybrid RAG Decisions
          </h3>
          <div className="text-[11px] font-mono text-slate-600 mb-2">
            RAG Queries: {ragStats.total} · Accepted: {ragStats.accepted} · Rejected/Insufficient: {ragStats.rejected} · Corrective Retries: {ragStats.corrective}
          </div>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={completenessData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0d9488" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart K: Ablation Benchmark Comparison */}
        <div className="bg-white p-4 rounded border border-slate-200">
          <h3 className="text-xs font-semibold uppercase text-slate-700 mb-2">
            Chart K · Measured Ablation Benchmark (Precision vs FP Rate)
          </h3>
          {benchmarkChartRows.length === 0 ? (
            <p className="text-xs text-slate-500">Click "Run Benchmark Suite" in System &amp; Benchmarks to populate measured comparison.</p>
          ) : (
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={benchmarkChartRows}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="id" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="precision" fill="#059669" />
                  <Bar dataKey="recall" fill="#2563eb" />
                  <Bar dataKey="fp_rate" fill="#dc2626" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Chart E: Chronological Agent Timeline */}
      <div className="bg-white p-4 rounded border border-slate-200 space-y-2">
        <h3 className="text-xs font-semibold uppercase text-slate-700">
          Chart E · Agent Execution Timeline ({timelineRows.length} recorded steps)
        </h3>
        {timelineRows.length === 0 ? (
          <p className="text-xs text-slate-500">No agent execution spans recorded yet.</p>
        ) : (
          <div className="space-y-1.5 max-h-64 overflow-auto">
            {timelineRows.map((row) => {
              const barPct = Math.min(100, Math.max(4, (row.duration_ms / 65000) * 100));
              return (
                <div key={row.idx} className="grid grid-cols-12 items-center gap-2 text-xs font-mono">
                  <span className="col-span-3 truncate text-slate-700">{row.agent}</span>
                  <span className="col-span-2 truncate text-slate-500">{row.model}</span>
                  <div className="col-span-5 bg-slate-100 h-3 rounded overflow-hidden">
                    <div
                      className={`h-full ${row.status === "failed" ? "bg-red-500" : "bg-indigo-600"}`}
                      style={{ width: `${barPct}%` }}
                    />
                  </div>
                  <span className="col-span-2 text-right text-slate-600">
                    {row.duration_ms.toFixed(1)} ms
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
