import type { AuditExecutionEvent, AuditRun } from "../types/api";

const API_BASE = "/api/v1";

export interface StreamCallbacks {
  onEvent: (event: AuditExecutionEvent) => void;
  onStatusSnapshot: (audit: AuditRun) => void;
  onConnectionChange: (status: "connected" | "reconnecting" | "disconnected") => void;
}

const KNOWN_EVENT_TYPES = [
  "AUDIT_STARTED",
  "DOCUMENT_REGISTERED",
  "DOCUMENT_CLASSIFIED",
  "EXTRACTION_STARTED",
  "EXTRACTION_COMPLETED",
  "PIPELINE_STARTED",
  "AGENT_QUEUED",
  "MODEL_LOADING",
  "MODEL_LOADED",
  "AGENT_STARTED",
  "AGENT_COMPLETED",
  "AGENT_FAILED",
  "RETRIEVAL_STARTED",
  "RETRIEVAL_COMPLETED",
  "FINDING_CREATED",
  "DISAGREEMENT_DETECTED",
  "REFLECTION_STARTED",
  "CORRECTION_REQUESTED",
  "REANALYSIS_STARTED",
  "REFLECTION_COMPLETED",
  "DETERMINISTIC_CHECK_COMPLETED",
  "CHIEF_AUDIT_STARTED",
  "CHIEF_AUDIT_COMPLETED",
  "FINDING_VERIFIED",
  "FINDING_REJECTED",
  "HUMAN_REVIEW_REQUIRED",
  "AUDIT_COMPLETED",
  "AUDIT_FAILED",
  "AUDIT_CANCELLED",
];

const TERMINAL = new Set([
  "AUDITED",
  "UNSUPPORTED",
  "COMPLETED",
  "COMPLETED_WITH_FINDINGS",
  "COMPLETED_WITH_LIMITATIONS",
  "INCONCLUSIVE",
  "PARTIAL",
  "FAILED",
  "CANCELLED",
]);

/**
 * Subscribe to monotonic SSE audit execution events with exponential-backoff recovery
 * using after_seq to eliminate duplicates on reconnect.
 */
export function subscribeToAuditStream(
  auditId: string,
  initialAfterSeq: number,
  callbacks: StreamCallbacks
): () => void {
  let closed = false;
  let lastSeq = initialAfterSeq;
  let retryDelay = 1000;
  let source: EventSource | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;

  function connect() {
    if (closed || typeof EventSource === "undefined") return;
    const url = `${API_BASE}/audits/${encodeURIComponent(auditId)}/events?after_seq=${lastSeq}`;
    source = new EventSource(url);

    source.onopen = () => {
      retryDelay = 1000;
      callbacks.onConnectionChange("connected");
    };

    source.addEventListener("audit_status", (e: MessageEvent) => {
      try {
        const audit = JSON.parse(e.data) as AuditRun;
        callbacks.onStatusSnapshot(audit);
        if (TERMINAL.has(audit.status)) {
          closed = true;
          source?.close();
          callbacks.onConnectionChange("disconnected");
        }
      } catch {
        // ignore malformed frame
      }
    });

    const handleTyped = (e: MessageEvent) => {
      try {
        const ev = JSON.parse(e.data) as AuditExecutionEvent;
        if (ev.sequence_number > lastSeq) {
          lastSeq = ev.sequence_number;
        }
        callbacks.onEvent(ev);
      } catch {
        // ignore malformed frame
      }
    };

    for (const t of KNOWN_EVENT_TYPES) {
      source.addEventListener(t, handleTyped);
    }

    source.onerror = () => {
      source?.close();
      if (closed) return;
      callbacks.onConnectionChange("reconnecting");
      retryTimer = setTimeout(() => {
        retryDelay = Math.min(retryDelay * 1.5, 8000);
        connect();
      }, retryDelay);
    };
  }

  connect();

  return () => {
    closed = true;
    if (retryTimer) clearTimeout(retryTimer);
    source?.close();
    callbacks.onConnectionChange("disconnected");
  };
}
