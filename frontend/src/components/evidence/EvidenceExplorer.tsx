import { useEffect, useRef, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ChevronLeft, ChevronRight, RotateCw, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../../services/api";
import type { BoundingBox, Finding, SourceReference } from "../../types/api";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface PdfPaneProps {
  sourceRef: SourceReference;
  titleLabel: string;
}

function PdfPageCanvas({ sourceRef, titleLabel }: PdfPaneProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pageNum, setPageNum] = useState(sourceRef.page_number);
  const [totalPages, setTotalPages] = useState<number>(sourceRef.page_number);
  const [scale, setScale] = useState(1.1);
  const [rotation, setRotation] = useState(sourceRef.bounding_box?.rotation ?? 0);
  const [viewportDims, setViewportDims] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const [pdfError, setPdfError] = useState(false);

  useEffect(() => {
    setPageNum(sourceRef.page_number);
    setRotation(sourceRef.bounding_box?.rotation ?? 0);
  }, [sourceRef.document_id, sourceRef.page_number, sourceRef.bounding_box?.rotation]);

  useEffect(() => {
    let cancelled = false;
    setPdfError(false);

    async function renderPdf() {
      try {
        const loadingTask = pdfjsLib.getDocument(api.documentFileUrl(sourceRef.document_id));
        const pdfDoc = await loadingTask.promise;
        if (cancelled) return;
        setTotalPages(pdfDoc.numPages);
        const target = Math.max(1, Math.min(pageNum, pdfDoc.numPages));
        const page = await pdfDoc.getPage(target);
        if (cancelled) return;

        const viewport = page.getViewport({ scale, rotation });
        const canvas = canvasRef.current;
        if (!canvas) return;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        canvas.width = Math.ceil(viewport.width);
        canvas.height = Math.ceil(viewport.height);
        setViewportDims({ w: canvas.width, h: canvas.height });

        await page.render({ canvasContext: ctx, viewport }).promise;
      } catch {
        if (!cancelled) setPdfError(true);
      }
    }

    void renderPdf();
    return () => {
      cancelled = true;
    };
  }, [sourceRef.document_id, pageNum, scale, rotation]);

  const bbox: BoundingBox | null | undefined =
    pageNum === sourceRef.page_number ? sourceRef.bounding_box : null;

  const boxStyle = (() => {
    if (!bbox || !viewportDims.w || !viewportDims.h || bbox.page_width <= 0 || bbox.page_height <= 0) {
      return null;
    }
    const sx = viewportDims.w / bbox.page_width;
    const sy = viewportDims.h / bbox.page_height;
    return {
      left: Math.max(0, bbox.x0 * sx - 3),
      top: Math.max(0, bbox.y0 * sy - 3),
      width: Math.max(16, (bbox.x1 - bbox.x0) * sx + 6),
      height: Math.max(12, (bbox.y1 - bbox.y0) * sy + 6),
    };
  })();

  return (
    <div className="border border-slate-200 rounded bg-slate-50 flex flex-col overflow-hidden">
      <div className="px-3 py-2 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2 text-xs">
        <div>
          <span className="font-semibold text-slate-800">{titleLabel}:</span>{" "}
          <span className="font-mono">{sourceRef.original_filename}</span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => setPageNum((p) => Math.max(1, p - 1))}
            disabled={pageNum <= 1}
            className="p-1 rounded border border-slate-300 disabled:opacity-40"
            title="Previous Page"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </button>
          <span className="font-mono px-1">
            p.{pageNum}/{totalPages}
          </span>
          <button
            onClick={() => setPageNum((p) => Math.min(totalPages, p + 1))}
            disabled={pageNum >= totalPages}
            className="p-1 rounded border border-slate-300 disabled:opacity-40"
            title="Next Page"
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => setScale((s) => Math.max(0.6, Number((s - 0.2).toFixed(1))))}
            className="p-1 rounded border border-slate-300"
            title="Zoom Out"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => setScale((s) => Math.min(2.4, Number((s + 0.2).toFixed(1))))}
            className="p-1 rounded border border-slate-300"
            title="Zoom In"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => setRotation((r) => (r + 90) % 360)}
            className="p-1 rounded border border-slate-300"
            title="Rotate 90 deg"
          >
            <RotateCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="p-3 overflow-auto max-h-[420px] flex justify-center bg-slate-200/60">
        {pdfError ? (
          <img
            src={api.pageImageUrl(sourceRef.document_id, pageNum)}
            alt={`${sourceRef.original_filename} p.${pageNum}`}
            className="max-h-96 object-contain border border-slate-300 bg-white"
          />
        ) : (
          <div className="relative inline-block shadow border border-slate-300 bg-white">
            <canvas ref={canvasRef} />
            {boxStyle && (
              <div
                style={boxStyle}
                className="absolute border-2 border-amber-500 bg-amber-300/20 pointer-events-none"
                title="Highlighted evidence bounding box"
              />
            )}
          </div>
        )}
      </div>

      <div className="p-2.5 border-t border-slate-200 bg-white text-[11px] space-y-1">
        <div className="font-mono text-slate-500">
          Method: {sourceRef.extraction_method}
          {bbox ? ` · BBox [${bbox.x0}, ${bbox.y0}, ${bbox.x1}, ${bbox.y1}]` : ""}
        </div>
        <div className="font-mono bg-slate-50 p-1.5 rounded border border-slate-200 text-slate-800 max-h-20 overflow-auto">
          {sourceRef.source_text}
        </div>
      </div>
    </div>
  );
}

export function EvidenceExplorer({ finding }: { finding: Finding | null }) {
  if (!finding) {
    return (
      <div className="bg-white p-6 rounded border border-slate-200 text-sm text-slate-500">
        Select an engineering finding to open the split-screen PDF.js Evidence Explorer.
      </div>
    );
  }

  const refs = finding.supporting_references;
  return (
    <div className="space-y-4">
      {/* Structured Comparison Strip */}
      <div className="bg-white p-4 rounded border border-slate-200 text-xs space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-semibold text-sm text-slate-900">{finding.title}</span>
          <span className="font-mono px-2 py-0.5 rounded bg-slate-100 border border-slate-300">
            {finding.verification_status ?? finding.machine_status} · Rule {finding.rule_id}
          </span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-6 gap-2 font-mono">
          <div className="p-2 rounded bg-slate-50 border border-slate-200">
            <div className="text-[10px] text-slate-500">Observed Value</div>
            <div className="font-semibold">{finding.observed_value}</div>
          </div>
          <div className="p-2 rounded bg-slate-50 border border-slate-200">
            <div className="text-[10px] text-slate-500">Comparison Value</div>
            <div className="font-semibold">{finding.comparison_value ?? "N/A"}</div>
          </div>
          <div className="p-2 rounded bg-slate-50 border border-slate-200">
            <div className="text-[10px] text-slate-500">Decimal Diff</div>
            <div className="font-semibold">
              {finding.numerical_difference ?? "N/A"} {finding.units ?? ""}
            </div>
          </div>
          <div className="p-2 rounded bg-slate-50 border border-slate-200">
            <div className="text-[10px] text-slate-500">Entity Scope</div>
            <div className="truncate font-semibold">{finding.engineering_entity_id}</div>
          </div>
          <div className="p-2 rounded bg-slate-50 border border-slate-200">
            <div className="text-[10px] text-slate-500">Standard</div>
            <div className="truncate font-semibold">{finding.applicable_standard ?? "None cited"}</div>
          </div>
          <div className="p-2 rounded bg-slate-50 border border-slate-200">
            <div className="text-[10px] text-slate-500">Revision</div>
            <div className="font-semibold">{finding.revision_status}</div>
          </div>
        </div>
      </div>

      {/* Split-Screen PDF.js Panes */}
      <div className={`grid grid-cols-1 ${refs.length > 1 ? "lg:grid-cols-2" : ""} gap-4`}>
        {refs.slice(0, 2).map((ref, idx) => (
          <PdfPageCanvas
            key={`${ref.document_id}-${ref.page_number}-${idx}`}
            sourceRef={ref}
            titleLabel={refs.length > 1 ? `Source Document ${idx + 1}` : "Source Document"}
          />
        ))}
      </div>
    </div>
  );
}
