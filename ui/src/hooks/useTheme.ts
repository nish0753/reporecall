import { useCallback, useEffect, useState } from "react";
import { nextPref, parsePref, resolveTheme, THEME_KEY, type ThemePref } from "../lib/theme";

function readPref(): ThemePref {
  try {
    return parsePref(localStorage.getItem(THEME_KEY));
  } catch {
    return "system";
  }
}

/** The theme preference, applied to <html data-theme> and kept in sync with the OS. */
export function useTheme() {
  const [pref, setPref] = useState<ThemePref>(readPref);

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      document.documentElement.dataset.theme = resolveTheme(pref, media.matches);
    };
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [pref]);

  const cycle = useCallback(() => {
    setPref((current) => {
      const next = nextPref(current);
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch {
        // private mode: the choice lasts for this page only
      }
      return next;
    });
  }, []);

  return { pref, cycle };
}
