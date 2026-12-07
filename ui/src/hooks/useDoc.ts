import { useEffect, useState } from "react";
import type { Doc, Space } from "../api";
import { useData } from "../data/source";

export interface DocState {
  doc: Doc | null;
  error: string | null;
  loading: boolean;
}

/**
 * Load a vault document; refetch whenever `tick` changes (a live event for this file).
 * The previous document stays on screen while reloading, so live updates don't flicker.
 */
export function useDoc(space: Space, folder: string, path: string, tick: number): DocState {
  const data = useData();
  const [state, setState] = useState<DocState>({ doc: null, error: null, loading: true });

  useEffect(() => {
    let cancelled = false;
    setState((s) => ({ ...s, loading: true }));
    data
      .fetchDoc(space, folder, path)
      .then((doc) => !cancelled && setState({ doc, error: null, loading: false }))
      .catch((err: Error) => !cancelled && setState({ doc: null, error: err.message, loading: false }));
    return () => {
      cancelled = true;
    };
  }, [data, space, folder, path, tick]);

  return state;
}
