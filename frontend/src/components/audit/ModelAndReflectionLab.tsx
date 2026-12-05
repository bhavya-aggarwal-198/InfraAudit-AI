import type {
  AuditExecutionEvent,
  AuditRun,
  Finding,
  ModelTelemetryInfo,
  SystemTelemetry,
} from "../../types/api";

interface Props {
  audit: AuditRun | null;
  events: AuditExecutionEvent[];
  models: ModelTelemetryInfo[];
  findings: Finding[];
  telemetry: SystemTelemetry | null;
}

export function ModelAndReflectionMonitor({ audit, events, models, findings, telemetry }: Props) {
  const ollamaModels = models.filter((m) => m.provider === "ollama");
  const loadedSet = new Set(telemetry?.loaded_models ?? []);
  const reflection = audit?.reflection_history ?? [];

  // Same-model multi-agent reuse table derived directly from real agent_traces & events
  const agentCallsByModel = new Map<string, Array<{ agent: string; status: string; duration_ms: number; decision: string }>>();
  for (const tr of audit?.agent_traces ?? []) {
    if (!tr.model_name || tr.model_name === "deterministic") continue;
    const arr = agentCallsByModel.get(tr.model_name) ?? [];
    arr.push({
      agent: tr.agent_name,
      status: tr.status,
      duration_ms: tr.duration_ms,
      decision: tr.decision ?? "-",
    });
    agentCallsByModel.set(tr.model_name, arr);
  }

  // Chief Auditor (Qwen 3.5 9B) metrics
  const chiefTraces = (audit?.agent_traces ?? []).filter((t) => t.agent_id.includes("chief"));
  const chiefAccepted = findings.filter((f) => f.chief_decision === "APPROVE_FINDING").length;
  const chiefRejected = (audit?.rejected_findings ?? []).filter(
    (r) => r.reason === "rejected_by_chief_auditor"
  ).length;
  const chiefHumanReview = findings.filter((f) => f.chief_decision === "REQUIRE_HUMAN_REVIEW").length;

  return (
    <div className="space-y-6">
      {/* Section 22.6: Live Model Execution Cards (Max 1 Loaded Model Enforced) */}
      <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold text-sm">
            Model Execution Monitor (16 GB CPU Sequential · Loaded Now: {telemetry?.loaded_models?.join(", ") || "None"})
          </h2>
          <span className="font-mono text-xs text-slate-500">
            Active Inference Calls: {telemetry?.active_inference_calls ?? 0} · Ollama RSS:{" "}
            {telemetry?.ollama_rss_mb ? `${telemetry.ollama_rss_mb} MB` : "Idle"}
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {ollamaModels.map((m) => {
            const isLoaded = loadedSet.has(m.name);
            const execSt = isLoaded ? "LOADED" : m.execution_status ?? "IDLE";
            return (
              <div key={m.name} className="p-4 rounded border border-slate-200 bg-slate-50 text-xs space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-sm text-slate-900">{m.name}</span>
                  <span
                    className={`px-2 py-0.5 rounded font-mono text-[10px] border ${
                      execSt === "RUNNING" || execSt === "LOADING_MODEL"
                        ? "bg-blue-100 border-blue-300 text-blue-900"
                        : isLoaded
                        ? "bg-emerald-100 border-emerald-300 text-emerald-900"
                        : "bg-white border-slate-300 text-slate-600"
                    }`}
                  >
                    {execSt} · {m.availability ?? "UNKNOWN"}
                  </span>
                </div>
                <div className="text-slate-600">{m.role}</div>
                <div className="grid grid-cols-2 gap-1 font-mono text-[11px] bg-white p-2 rounded border border-slate-200">
                  <span>Params: {m.parameter_count ?? "N/A"}</span>
                  <span>Calls: {m.inference_calls ?? 0}</span>
                  <span>OK/Fail: {m.successful_executions ?? 0}/{m.failed_executions ?? 0}</span>
                  <span>Retries: {m.retry_count ?? 0}</span>
                  <span>Mean Lat: {m.mean_latency_seconds ?? "-"}s</span>
                  <span>Load: {m.last_load_ms ?? "-"} ms</span>
                  <span>In/Out Tok: {m.input_tokens ?? 0}/{m.output_tokens ?? 0}</span>
                  <span>Tok/s: {m.tokens_per_second ?? "-"}</span>
                </div>
                <div className="text-[11px] text-slate-600">
                  <strong>Assigned Agents:</strong> {(m.assigned_agents ?? []).join(", ") || "-"}
                </div>
                {m.digest && (
                  <div className="font-mono text-[10px] text-slate-400 truncate">
                    Digest: {m.digest.slice(0, 19)}...
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Section 22.7: Same-Model Multi-Agent Reuse Matrix */}
      <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
        <h2 className="font-semibold text-sm">Same-Model Multi-Agent Execution Breakdown</h2>
        {agentCallsByModel.size === 0 ? (
          <p className="text-xs text-slate-500">
            Run a Balanced or Deep audit to observe multiple logical agents executing sequentially on shared local weights.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Array.from(agentCallsByModel.entries()).map(([modelName, calls]) => (
              <div key={modelName} className="border border-slate-200 rounded p-3 bg-slate-50 text-xs space-y-2">
                <div className="font-mono font-semibold text-slate-800">
                  {modelName} ({calls.length} distinct agent calls)
                </div>
                {calls.map((c, idx) => (
                  <div key={idx} className="flex justify-between bg-white px-2.5 py-1.5 rounded border border-slate-200">
                    <span className="font-medium">{c.agent}</span>
                    <span className="font-mono text-slate-600">
                      {c.decision} · {c.duration_ms.toFixed(0)} ms
                    </span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Section 22.13: Heavyweight Chief Audit Agent (Qwen 3.5 9B) Command Panel */}
      <div className="bg-white p-5 rounded border border-purple-200 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-sm text-purple-950">
            Chief Audit Agent Command Panel (qwen3.5:9b -&gt; Final Deterministic Gate)
          </h2>
          <span className="font-mono text-xs px-2 py-0.5 rounded bg-purple-50 border border-purple-200 text-purple-900">
            {chiefTraces.length > 0 ? chiefTraces[0].model_name : "Standby (Deep Mode)"}
          </span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs font-mono">
          <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
            Packets Reviewed: {chiefTraces.length}
          </div>
          <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200">
            Approved: {chiefAccepted}
          </div>
          <div className="p-2.5 rounded bg-red-50 border border-red-200">
            Rejected: {chiefRejected}
          </div>
          <div className="p-2.5 rounded bg-amber-50 border border-amber-200">
            Human Review: {chiefHumanReview}
          </div>
          <div className="p-2.5 rounded bg-slate-50 border border-slate-200">
            Duration: {chiefTraces.reduce((s, t) => s + t.duration_ms, 0).toFixed(0)} ms
          </div>
        </div>
      </div>

      {/* Section 22.9 & Chart H: Reflection Intelligence Lab & Disagreement Matrix */}
      <div className="bg-white p-5 rounded border border-slate-200 space-y-3">
        <h2 className="font-semibold text-sm">
          Reflection Intelligence Laboratory (Stages A–G · {reflection.length} cycle records)
        </h2>
        {reflection.length === 0 ? (
          <p className="text-xs text-slate-500">No reflection cycles executed yet.</p>
        ) : (
          <div className="space-y-3">
            {reflection.map((r, i) => (
              <div key={i} className="border border-slate-200 rounded p-3 bg-slate-50 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
                  <span>
                    Iteration {r.cycle} · {r.finding_title}
                  </span>
                  <span className="font-mono px-2 py-0.5 rounded bg-white border border-slate-300">
                    Eval: {r.evaluator_decision} · Models: {r.models_used.join(", ")}
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div className="p-2.5 rounded bg-white border border-slate-200">
                    <div className="text-[11px] font-semibold uppercase text-slate-500">Original Hypothesis / Challenge</div>
                    <div className="mt-1 font-mono">{r.hypothesis_summary}</div>
                    <div className="mt-1 text-slate-600">Independent check: {r.independent_check}</div>
                    {r.critic_objections.length > 0 && (
                      <div className="mt-1 text-amber-800">Weakness flagged: {r.critic_objections.join("; ")}</div>
                    )}
                  </div>
                  <div className="p-2.5 rounded bg-white border border-slate-200">
                    <div className="text-[11px] font-semibold uppercase text-slate-500">Revised Conclusion &amp; Action</div>
                    <div className="mt-1 text-slate-800">{r.revised_conclusion ?? "No revision emitted"}</div>
                    <div className="mt-1 font-mono text-slate-500">
                      Corrective Action: {r.corrective_action ?? "NONE"}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
        <div className="text-[11px] text-slate-500">
          Events observed in ledger: {events.length} (Persisted SQLite monotonic log). Agreement across models is never treated as standalone accuracy proof without Python Decimal verification.
        </div>
      </div>
    </div>
  );
}
