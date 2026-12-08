import { X } from "lucide-react";
import { useEffect, type ReactNode } from "react";

/** Centered dialog: closes on Escape, the X button, or a click outside. */
export function Modal({
  title,
  subtitle,
  onClose,
  children,
  size = "md",
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  /** "sm" for short confirmations. */
  size?: "sm" | "md";
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-scrim backdrop-blur-[2px] sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
        className={`max-h-[92dvh] w-full ${size === "sm" ? "max-w-md" : "max-w-2xl"} overflow-y-auto rounded-t-2xl border border-line bg-surface p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-xl sm:max-h-[90vh] sm:rounded-2xl sm:p-7 animate-[modal-in_180ms_var(--ease-out-soft)]`}
        onClick={(e) => e.stopPropagation()}
      >
        <div aria-hidden className="mx-auto -mt-1 mb-3 h-1 w-10 rounded-full bg-line sm:hidden" />
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="modal-title" className="text-xl font-semibold tracking-tight">{title}</h2>
            {subtitle && <p className="mt-1.5 text-[15px] text-muted">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-1.5 text-muted transition-colors hover:bg-subtle hover:text-ink">
            <X className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
