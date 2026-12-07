import { Download, Maximize2, Minus, Plus, RotateCcw, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

interface DiagramProps {
  src: string;
  downloadHref: string;
  alt: string;
}

/** Inline diagram preview; click to open a zoomable, pannable lightbox with a download button. */
export function Diagram({ src, downloadHref, alt }: DiagramProps) {
  const [open, setOpen] = useState(false);
  return (
    <span className="not-prose my-4 block">
      <span className="group relative block overflow-hidden rounded-lg border border-line bg-surface">
        <button type="button" onClick={() => setOpen(true)} className="block w-full cursor-zoom-in p-3">
          <img src={src} alt={alt} className="mx-auto max-h-[480px] object-contain" />
        </button>
        <span className="absolute right-2 top-2 flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
          <IconButton label="Zoom" onClick={() => setOpen(true)}>
            <Maximize2 className="h-4 w-4" />
          </IconButton>
          <a href={downloadHref} aria-label="Download" title="Download PNG" className={iconButtonClass}>
            <Download className="h-4 w-4" />
          </a>
        </span>
      </span>
      {alt && <span className="mt-1.5 block text-center text-xs text-muted">{alt}</span>}
      {open && <Lightbox src={src} alt={alt} downloadHref={downloadHref} onClose={() => setOpen(false)} />}
    </span>
  );
}

const iconButtonClass =
  "inline-flex h-8 w-8 items-center justify-center rounded-md border border-line bg-surface/95 text-muted shadow-sm hover:text-ink";

function IconButton(props: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-label={props.label} title={props.label} onClick={props.onClick} className={iconButtonClass}>
      {props.children}
    </button>
  );
}

const MIN_ZOOM = 0.5;
const MAX_ZOOM = 5;

function Lightbox({ src, alt, downloadHref, onClose }: DiagramProps & { onClose: () => void }) {
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number } | null>(null);

  const clampZoom = (z: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z));
  const reset = useCallback(() => {
    setZoom(1);
    setOffset({ x: 0, y: 0 });
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "+" || e.key === "=") setZoom((z) => clampZoom(z * 1.25));
      if (e.key === "-") setZoom((z) => clampZoom(z / 1.25));
      if (e.key === "0") reset();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, reset]);

  return (
    <div
      role="dialog"
      aria-label={alt || "Diagram"}
      className="fixed inset-0 z-50 flex flex-col bg-ink/40 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="m-6 flex flex-1 flex-col overflow-hidden rounded-xl border border-line bg-surface shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-line px-4 py-2">
          <span className="text-sm font-medium">{alt || "Diagram"}</span>
          <div className="flex items-center gap-1">
            <IconButton label="Zoom out" onClick={() => setZoom((z) => clampZoom(z / 1.25))}>
              <Minus className="h-4 w-4" />
            </IconButton>
            <span className="w-14 text-center font-mono text-xs text-muted">{Math.round(zoom * 100)}%</span>
            <IconButton label="Zoom in" onClick={() => setZoom((z) => clampZoom(z * 1.25))}>
              <Plus className="h-4 w-4" />
            </IconButton>
            <IconButton label="Reset" onClick={reset}>
              <RotateCcw className="h-4 w-4" />
            </IconButton>
            <a href={downloadHref} aria-label="Download" title="Download PNG" className={iconButtonClass}>
              <Download className="h-4 w-4" />
            </a>
            <IconButton label="Close" onClick={onClose}>
              <X className="h-4 w-4" />
            </IconButton>
          </div>
        </div>
        <div
          className="relative flex-1 cursor-grab overflow-hidden bg-subtle active:cursor-grabbing"
          onWheel={(e) => setZoom((z) => clampZoom(z * (e.deltaY < 0 ? 1.1 : 1 / 1.1)))}
          onPointerDown={(e) => {
            drag.current = { x: e.clientX - offset.x, y: e.clientY - offset.y };
            (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
          }}
          onPointerMove={(e) => {
            if (drag.current) setOffset({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y });
          }}
          onPointerUp={() => (drag.current = null)}
        >
          <img
            src={src}
            alt={alt}
            draggable={false}
            className="absolute left-1/2 top-1/2 max-h-[90%] max-w-[90%] select-none"
            style={{
              transform: `translate(calc(-50% + ${offset.x}px), calc(-50% + ${offset.y}px)) scale(${zoom})`,
            }}
          />
        </div>
      </div>
    </div>
  );
}
