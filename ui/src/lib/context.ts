import { createContext, useContext } from "react";
import type { ProjectMeta, Space } from "../api";
import type { Selection } from "./vault";

/** Where the document being rendered lives; used to resolve images and code refs. */
export interface DocContextValue {
  space: Space;
  folder: string;
  path: string;
  meta: ProjectMeta | null; // projects only
  hasClone: boolean; // code refs can fetch snippets (projects space)
  navigate: (sel: Selection) => void;
}

export const DocContext = createContext<DocContextValue | null>(null);

export function useDocContext(): DocContextValue {
  const ctx = useContext(DocContext);
  if (!ctx) throw new Error("DocContext missing");
  return ctx;
}
