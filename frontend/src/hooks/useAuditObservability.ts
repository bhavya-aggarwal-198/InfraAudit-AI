import { useEffect, useMemo } from "react";
import { api } from "../services/api";
import { subscribeToAuditStream } from "../services/executionEvents";
import { useExecutionStore } from "../stores/executionStore";
import type { AuditExecutionEvent, AuditRun } from "../types/api";

const ACTIVE_AUDIT_STATUSES = new Set(["QUEUED", "RUNNING", "PROCESSING"]);

export function useAuditEventStream(
  audit: AuditRun | null,
  onAuditUpdated: (updated: AuditRun) => void
) {
  const ingestEvents = useExecutionStore((s) => s.ingestEvents);
  const setSseStatus = useExecutionStore((s) => s.setSseStatus);
  const eventsByAudit = useExecutionStore((s) => s.eventsByAudit);

  const auditId = audit?.id ?? "";
  const auditStatus = audit?.status ?? "";
  const events: AuditExecutionEvent[] = useMemo(
    () => (auditId ? eventsByAudit[auditId] ?? [] : []),
    [auditId, eventsByAudit]
  );

  // Recover persisted history cleanly on mount / refresh or audit change
  useEffect(() => {
    if (!auditId) return;
    let cancelled = false;
    api
      .getAuditEventsHistory(auditId, 0, audit?.project_id)
      .then((hist) => {
        if (!cancelled && Array.isArray(hist)) {
          ingestEvents(auditId, hist);
        }
      })
      .catch(() => {
        // ignore if audit has no events endpoint / offline
      });
    return () => {
      cancelled = true;
    };
  }, [auditId, audit?.project_id, ingestEvents]);

  // Subscribe to SSE stream while audit is active
  useEffect(() => {
    if (!auditId || !ACTIVE_AUDIT_STATUSES.has(auditStatus)) {
      return;
    }
    const maxSeq = events.length > 0 ? events[events.length - 1].sequence_number : 0;
    const unsub = subscribeToAuditStream(auditId, maxSeq, {
      onEvent: (ev) => ingestEvents(auditId, [ev]),
      onStatusSnapshot: (snap) => onAuditUpdated(snap),
      onConnectionChange: (st) => setSseStatus(st),
    });
    return () => {
      unsub();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auditId, auditStatus]);

  return events;
}

export function useSystemTelemetryPolling(enabled: boolean, intervalMs = 4000) {
  const pushTelemetry = useExecutionStore((s) => s.pushTelemetry);
  const telemetryHistory = useExecutionStore((s) => s.telemetryHistory);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    const sample = () => {
      api
        .getSystemTelemetry()
        .then((res) => {
          if (!cancelled && res && typeof res.cpu_percent === "number") {
            pushTelemetry(res);
          }
        })
        .catch(() => {
          // ignore transient disconnects cleanly
        });
    };
    sample();
    const id = setInterval(sample, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [enabled, intervalMs, pushTelemetry]);

  return telemetryHistory;
}

export function useReplayPlayback(totalEvents: number) {
  const replayIndex = useExecutionStore((s) => s.replayIndex);
  const isPlayingReplay = useExecutionStore((s) => s.isPlayingReplay);
  const setReplayIndex = useExecutionStore((s) => s.setReplayIndex);
  const setIsPlayingReplay = useExecutionStore((s) => s.setIsPlayingReplay);

  useEffect(() => {
    if (!isPlayingReplay || totalEvents === 0) return;
    const timer = setInterval(() => {
      const cur = useExecutionStore.getState().replayIndex ?? 0;
      if (cur >= totalEvents) {
        setIsPlayingReplay(false);
        setReplayIndex(null);
      } else {
        setReplayIndex(cur + 1);
      }
    }, 650);
    return () => clearInterval(timer);
  }, [isPlayingReplay, totalEvents, setReplayIndex, setIsPlayingReplay]);

  return { replayIndex, isPlayingReplay, setReplayIndex, setIsPlayingReplay };
}
