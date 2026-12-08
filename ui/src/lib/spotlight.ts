// Cursor-following glow for `.lift` cards: writes the pointer position inside the hovered
// card to its --mx / --my custom properties. One passive listener for the whole page.

export function cursorOffset(clientX: number, clientY: number, rect: { left: number; top: number }) {
  return { x: `${Math.round(clientX - rect.left)}px`, y: `${Math.round(clientY - rect.top)}px` };
}

export function installSpotlight(doc: Document = document): () => void {
  const onMove = (e: PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    const card = (e.target as Element | null)?.closest?.(".lift") as HTMLElement | null;
    if (!card) return;
    const { x, y } = cursorOffset(e.clientX, e.clientY, card.getBoundingClientRect());
    card.style.setProperty("--mx", x);
    card.style.setProperty("--my", y);
  };
  doc.addEventListener("pointermove", onMove, { passive: true });
  return () => doc.removeEventListener("pointermove", onMove);
}
