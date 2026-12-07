// Saving vault files to disk without ever rendering them in the viewer's origin.

/** Click a temporary `<a download>`: the browser saves the file instead of opening it. */
export function saveHref(href: string, filename: string): void {
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/** Save text as an opaque file (octet-stream), so even HTML is only ever downloaded. */
export function saveText(content: string, filename: string): void {
  const url = URL.createObjectURL(new Blob([content], { type: "application/octet-stream" }));
  saveHref(url, filename);
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function baseName(path: string): string {
  return path.split("/").pop() || path;
}
