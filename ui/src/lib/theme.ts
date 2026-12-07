// Light / dark theme. The preference is saved per browser; "system" follows the OS.
// index.html applies the same rule inline before first paint, so keep the two in step.

export type ThemePref = "system" | "light" | "dark";
export type Theme = "light" | "dark";

export const THEME_KEY = "reporecall-theme";
const ORDER: ThemePref[] = ["system", "light", "dark"];

export function parsePref(raw: string | null | undefined): ThemePref {
  return raw === "light" || raw === "dark" ? raw : "system";
}

export function resolveTheme(pref: ThemePref, systemDark: boolean): Theme {
  if (pref === "system") return systemDark ? "dark" : "light";
  return pref;
}

/** The toggle's next preference: System → Light → Dark → System. */
export function nextPref(pref: ThemePref): ThemePref {
  return ORDER[(ORDER.indexOf(pref) + 1) % ORDER.length];
}

export const PREF_LABEL: Record<ThemePref, string> = {
  system: "Theme: match system",
  light: "Theme: light",
  dark: "Theme: dark",
};
