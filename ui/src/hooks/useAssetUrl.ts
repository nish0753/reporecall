import { useEffect, useState } from "react";
import type { Space } from "../api";
import { useData } from "../data/source";

/** Resolve a vault asset to a URL (cloud: a signed URL). Null until it's ready. */
export function useAssetUrl(space: Space, folder: string, path: string, download = false): string | null {
  const data = useData();
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setUrl(null);
    data
      .assetUrl(space, folder, path, download)
      .then((u) => !cancelled && setUrl(u))
      .catch(() => !cancelled && setUrl(null));
    return () => {
      cancelled = true;
    };
  }, [data, space, folder, path, download]);

  return url;
}
