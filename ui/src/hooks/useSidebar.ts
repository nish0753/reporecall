import { useCallback, useEffect, useState } from "react";
import { DESKTOP_QUERY, isSidebarShortcut, parseSidebarPref, SIDEBAR_KEY, type SidebarPref } from "../lib/layout";

function readPref(): SidebarPref {
  try {
    return parseSidebarPref(localStorage.getItem(SIDEBAR_KEY));
  } catch {
    return "expanded";
  }
}

const desktopNow = () => typeof window !== "undefined" && window.matchMedia(DESKTOP_QUERY).matches;

export interface SidebarState {
  isDesktop: boolean;
  /** Desktop: the sidebar is a slim rail of space icons. */
  collapsed: boolean;
  /** Small screens: the drawer is open. */
  drawerOpen: boolean;
  /** The top-bar button: collapse/expand on desktop, open/close the drawer otherwise. */
  toggle: () => void;
  expand: () => void;
  closeDrawer: () => void;
}

export function useSidebar(): SidebarState {
  const [isDesktop, setIsDesktop] = useState(desktopNow);
  const [pref, setPref] = useState<SidebarPref>(readPref);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia(DESKTOP_QUERY);
    const onChange = () => {
      setIsDesktop(mq.matches);
      if (mq.matches) setDrawerOpen(false);
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const save = useCallback((next: SidebarPref) => {
    setPref(next);
    try {
      localStorage.setItem(SIDEBAR_KEY, next);
    } catch {
      /* private mode: keep it for this session only */
    }
  }, []);

  const toggle = useCallback(() => {
    if (desktopNow()) save(readPref() === "collapsed" ? "expanded" : "collapsed");
    else setDrawerOpen((o) => !o);
  }, [save]);

  const expand = useCallback(() => save("expanded"), [save]);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isSidebarShortcut(e)) {
        e.preventDefault();
        toggle();
      } else if (e.key === "Escape") {
        setDrawerOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggle]);

  // Don't let the page scroll behind an open drawer.
  useEffect(() => {
    if (!drawerOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [drawerOpen]);

  return { isDesktop, collapsed: pref === "collapsed", drawerOpen, toggle, expand, closeDrawer };
}
