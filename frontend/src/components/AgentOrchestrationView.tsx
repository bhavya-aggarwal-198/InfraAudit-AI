import type { AgentSpecItem, AuditRun } from "../types/api";

interface Props {
  audit: AuditRun | null;
  agentSpecs: AgentSpecItem[];
}

const TIER_LABELS: Record<number, string> = {
  1: "Tier 1 · Planning & Document Intelligence",
  2: "Tier 2 · Specialist Engineering & RAG",
  3: "Tier 3 · Recursive Reflection & Criticism",
  4: "Tier 4 · Chief Audit Adjudication & Gate",
};

const STATUS_STYLE: Record<string, string> = {
  completed: "bg-emerald-50 border-emerald-200 text-emerald-900",
  active: "bg-teal-50 border-teal-300 text-teal-900",
  failed: "bg-red-50 border-red-200 text-red-900",
  skipped: "bg-slate-100 border-slate-200 text-slate-500",
  pending: "bg-white border-slate-200 text-slate-600",
};

export function AgentOrchestrationView({ audit, agentSpecs }: Props) {
  const traces = audit?.agent_traces ?? [];
  const reflection = audit?.reflection_history ?? [];
  const ledger = audit?.coverage_ledger;
  const totalTraceMs = traces.reduce((sum, tr) => sum + (tr.duration_ms ?? 0), 0);
  const slowestTrace = traces.reduce<(typeof traces)[number] | null>(
    (slowest, tr) => (!slowest || tr.duration_ms > slowest.duration_ms ? tr : slowest),
    null
  );
  const cacheHitCount = traces.filter((tr) => tr.cache_hit).length;

  return (
    <div className="space-y-6">
      {/* Measured Telemetry & Coverage Ledger */}
      <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
        <div className="bg-white p-4 rounded border border-slate-200">
          <div className="text-[11px] uppercase text-slate-500">Audit Mode</div>
          <div className="text-lg font-semibold mt-0.5 font-mono uppercase">
            {audit?.audit_mode ?? "none"}
          </div>
        </div>
        <div className="bg-white p-4 rounded border border-slate-200">
          <div className="text-[11px] uppercase text-slate-500">Pages Coverage</div>
          <div className="text-lg font-semibold mt-0.5 font-mono">
            {ledger ? `${ledger.pages_processed}/${ledger.pages_total}` : "0/0"}
          </div>
        </div>
        <div className="bg-white p-4 rounded border border-slate-200">
          <div className="text-[11px] uppercase text-slate-500">Entities Matched</div>
          <div className="text-lg font-semibold mt-0.5 font-mono">
            {ledger ? `${ledger.entities_matched}/${ledger.entities_extracted}` : "0/0"}
          </div>
        </div>
        <div className="bg-white p-4 rounded border border-slate-200">
          <div className="text-[11px] uppercase text-slate-500">Model Calls / Peak RAM</div>
          <div className="text-lg font-semibold mt-0.5 font-mono">
            {audit ? `${audit.model_calls ?? 0} · ${(audit.peak_ram_mb ?? 0).toFixed(0)} MB` : "0"}
          </div>
        </div>
        <div className="bg-white p-4 rounded border border-slate-200">
          <div className="text-[11px] uppercase text-slate-500">Coverage Status</div>
          <div className="text-xs font-semibold mt-1.5 font-mono text-teal-800">
            {ledger?.coverage_status ?? "NOT_RUN"}
          </div>
        </div>
      </div>

      {/* Live / Executed 4-Tier LangGraph Orchestration Trace */}
      <div className="bg-white p-5 rounded border border-slate-200 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-sm">
            4-Tier Agent Execution Graph ({traces.length} executed steps recorded)
          </h2>
          {audit && (
            <span className="text-xs font-mono text-slate-500">
              Rejected hypotheses: {audit.rejected_findings_count ?? 0} · Unresolved:{" "}
              {audit.unresolved_findings_count ?? 0}
            </span>
          )}
        </div>

        {traces.length === 0 ? (
          <p className="text-sm text-slate-500">
            Run an audit (Fast, Balanced, or Deep) to inspect real LangGraph node execution traces, model selection, and timing.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((tier) => {
              const tierTraces = traces.filter((t) => t.tier === tier);
              return (
                <div key={tier} className="space-y-2 bg-slate-50 p-3 rounded border border-slate-200">
                  <div className="text-xs font-semibold text-slate-700 border-b border-slate-200 pb-1.5">
                    {TIER_LABELS[tier]}
                  </div>
                  {tierTraces.length === 0 ? (
                    <div className="text-xs text-slate-400 italic py-2">No nodes executed in this tier</div>
                  ) : (
                    tierTraces.map((tr, i) => (
                      <div
                        key={`${tr.agent_id}-${i}`}
                        className={`p-2.5 rounded border text-xs space-y-1 ${STATUS_STYLE[tr.status] ?? STATUS_STYLE.pending}`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-semibold truncate">{tr.agent_name}</span>
                          <span className="font-mono text-[10px] uppercase">{tr.status}</span>
                        </div>
                        <div className="font-mono text-[11px] opacity-80">
                          {tr.model_name} · {tr.duration_ms.toFixed(1)} ms
                          {tr.cache_hit ? " · CACHE" : ""}
                        </div>
                        {tr.decision && (
                          <div className="font-mono text-[11px] font-medium">Decision: {tr.decision}</div>
                        )}
                        <div className="text-[11px] opacity-90">{tr.output_summary}</div>
                      </div>
                    ))
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* Trace Summaries & Bottlenecks */}
        <div className="border-t border-slate-200 pt-4">
          <div className="text-xs font-semibold text-slate-700 uppercase mb-2">
            Measured Trace Summaries
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-slate-50 p-3 rounded border border-slate-200 text-center">
              <div className="text-sm font-medium text-slate-700">{traces.length}</div>
              <div className="text-xs text-slate-500">Total Steps Recorded</div>
            </div>
            <div className="bg-slate-50 p-3 rounded border border-slate-200 text-center">
              <div className="text-sm font-medium text-slate-700">
                {totalTraceMs.toFixed(1)} ms
              </div>
              <div className="text-xs text-slate-500">Cumulative Duration</div>
            </div>
            <div className="bg-slate-50 p-3 rounded border border-slate-200 text-center">
              <div className="text-sm font-medium text-slate-700">
                {slowestTrace ? `${slowestTrace.agent_name} (${slowestTrace.duration_ms.toFixed(1)} ms)` : "N/A"}
              </div>
              <div className="text-xs text-slate-500">Slowest Step</div>
            </div>
            <div className="bg-slate-50 p-3 rounded border border-slate-200 text-center">
              <div className="text-sm font-medium text-slate-700">
                {cacheHitCount} ({((cacheHitCount / traces.length) * 100).toFixed(0)}%)
              </div>
              <div className="text-xs text-slate-500">Cache Hits</div>
            </div>
          </div>
        </div>
      </div>

      {/* Reflection History & Standards Retrieval Decisions */}
      {reflection.length > 0 && (
        <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
          <h2 className="font-semibold text-sm">Bounded Reflection Cycles (Stages A–G)</h2>
          <div className="space-y-2">
            {reflection.map((r, idx) => (
              <div key={idx} className="p-3 rounded border border-slate-200 bg-slate-50 text-xs space-y-1">
                <div className="flex justify-between font-semibold">
                  <span>
                    Cycle {r.cycle} · {r.finding_title}
                  </span>
                  <span className="font-mono text-teal-800">{r.evaluator_decision}</span>
                </div>
                <div className="text-slate-600">
                  Hypothesis: {r.hypothesis_summary} · Independent check: {r.independent_check}
                </div>
                {r.critic_objections.length > 0 && (
                  <div className="text-amber-800">Objections: {r.critic_objections.join("; ")}</div>
                )}
                {r.revised_conclusion && <div className="text-slate-700">{r.revised_conclusion}</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Logical 33-Agent Specification Registry */}
      <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
        <h2 className="font-semibold text-sm">
          Registered Hierarchical Agent Architecture ({agentSpecs.length} Logical Agents)
        </h2>
        <div className="max-h-72 overflow-auto border border-slate-200 rounded">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-100 text-slate-600 uppercase sticky top-0">
              <tr>
                <th className="px-3 py-2">Tier</th>
                <th className="px-3 py-2">Agent Name</th>
                <th className="px-3 py-2">Model / Engine</th>
                <th className="px-3 py-2">Role</th>
                <th className="px-3 py-2">Modes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {agentSpecs.map((a) => (
                <tr key={a.agent_id}>
                  <td className="px-3 py-1.5 font-mono">T{a.tier}</td>
                  <td className="px-3 py-1.5 font-medium">{a.name}</td>
                  <td className="px-3 py-1.5 font-mono text-slate-600">{a.assigned_model}</td>
                  <td className="px-3 py-1.5 text-slate-600">{a.role}</td>
                  <td className="px-3 py-1.5 font-mono text-[11px]">{a.modes.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
