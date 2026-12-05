import { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Cpu,
  FileText,
  GitBranch,
  Layers,
  RefreshCw,
  Scale,
  ShieldCheck,
  UserCheck,
  XCircle,
} from "lucide-react";

export interface FlowNodeData extends Record<string, unknown> {
  label: string;
  subtitle?: string;
  kind:
    | "document"
    | "classification"
    | "extraction"
    | "pipeline"
    | "model"
    | "agent"
    | "retrieval"
    | "deterministic"
    | "reflection"
    | "decision"
    | "evidence"
    | "chief"
    | "gate"
    | "review"
    | "report";
  status: string;
  meta?: Record<string, unknown>;
  dimmed?: boolean;
  highlighted?: boolean;
}

function statusClasses(status: string, kind: FlowNodeData["kind"]): string {
  const s = status.toUpperCase();
  if (s === "FAILED") return "border-red-500 bg-red-50 text-red-950";
  if (kind === "chief" && (s === "RUNNING" || s === "COMPLETED")) {
    return "border-purple-500 bg-purple-50 text-purple-950";
  }
  if (s === "RUNNING" || s === "LOADING_MODEL" || s === "RETRIEVING") {
    return "border-blue-600 bg-blue-50 text-blue-950";
  }
  if (s === "REFLECTING" || s === "REANALYSING" || s === "HUMAN_REVIEW_REQUIRED" || s === "WAITING_FOR_EVIDENCE") {
    return "border-amber-500 bg-amber-50 text-amber-950";
  }
  if (s === "COMPLETED" || s === "LOADED" || s === "VERIFIED") {
    return "border-emerald-600 bg-emerald-50 text-emerald-950";
  }
  if (s === "QUEUED" || s === "REGISTERED") {
    return "border-slate-400 border-dashed bg-white text-slate-700";
  }
  return "border-slate-300 border-dashed bg-slate-50 text-slate-600";
}

function kindIcon(kind: FlowNodeData["kind"], status: string) {
  const s = status.toUpperCase();
  if (s === "FAILED") return <XCircle className="w-3.5 h-3.5 text-red-600 shrink-0" />;
  switch (kind) {
    case "document":
    case "classification":
    case "extraction":
      return <FileText className="w-3.5 h-3.5 text-slate-700 shrink-0" />;
    case "pipeline":
      return <Layers className="w-3.5 h-3.5 text-indigo-700 shrink-0" />;
    case "model":
      return <Cpu className="w-3.5 h-3.5 text-blue-700 shrink-0" />;
    case "retrieval":
      return <BookOpen className="w-3.5 h-3.5 text-sky-700 shrink-0" />;
    case "reflection":
      return <RefreshCw className="w-3.5 h-3.5 text-amber-700 shrink-0" />;
    case "decision":
      return <GitBranch className="w-3.5 h-3.5 text-amber-700 shrink-0" />;
    case "chief":
      return <Scale className="w-3.5 h-3.5 text-purple-700 shrink-0" />;
    case "gate":
      return <ShieldCheck className="w-3.5 h-3.5 text-emerald-700 shrink-0" />;
    case "review":
      return <UserCheck className="w-3.5 h-3.5 text-amber-700 shrink-0" />;
    case "evidence":
      return <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />;
    default:
      return s === "COMPLETED" ? (
        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
      ) : (
        <Cpu className="w-3.5 h-3.5 text-slate-500 shrink-0" />
      );
  }
}

export const InfraFlowNode = memo(({ data, selected }: NodeProps) => {
  const d = data as FlowNodeData;
  const cls = statusClasses(d.status, d.kind);
  return (
    <div
      className={`px-3 py-2 rounded border text-xs w-56 shadow-sm transition-opacity ${cls} ${
        selected || d.highlighted ? "ring-2 ring-indigo-600" : ""
      } ${d.dimmed ? "opacity-35" : "opacity-100"}`}
    >
      <Handle type="target" position={Position.Left} className="!w-2 !h-2 !bg-slate-400" />
      <div className="flex items-center justify-between gap-1.5">
        <div className="flex items-center gap-1.5 min-w-0">
          {kindIcon(d.kind, d.status)}
          <span className="font-semibold truncate">{d.label}</span>
        </div>
        <span className="font-mono text-[10px] uppercase px-1 py-0.5 rounded bg-white/70 border border-black/10 shrink-0">
          {d.status}
        </span>
      </div>
      {d.subtitle && (
        <div className="mt-1 font-mono text-[10px] opacity-80 truncate">{d.subtitle}</div>
      )}
      <Handle type="source" position={Position.Right} className="!w-2 !h-2 !bg-slate-400" />
    </div>
  );
});
InfraFlowNode.displayName = "InfraFlowNode";
