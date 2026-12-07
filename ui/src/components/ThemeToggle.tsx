import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "../hooks/useTheme";
import { PREF_LABEL } from "../lib/theme";

const ICON = { system: Monitor, light: Sun, dark: Moon };

/** Cycles the theme preference: match system → light → dark. */
export function ThemeToggle({ className = "" }: { className?: string }) {
  const { pref, cycle } = useTheme();
  const Icon = ICON[pref];
  return (
    <button
      type="button"
      data-testid="theme-toggle"
      onClick={cycle}
      title={`${PREF_LABEL[pref]} (click to change)`}
      aria-label={PREF_LABEL[pref]}
      className={`inline-flex h-9 w-9 items-center justify-center rounded-lg text-muted transition-colors hover:bg-subtle hover:text-ink ${className}`}
    >
      <Icon className="h-[18px] w-[18px]" />
    </button>
  );
}
