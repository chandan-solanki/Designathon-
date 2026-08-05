// Citation anchor ids are scoped per-message, not just per-index — every
// assistant message renders its own Sources panel starting at [1], so a
// plain "citation-1" id would collide across messages in the same
// conversation and jump to the wrong one (always the first in the DOM).
export function citationElementId(messageId: string, citationNumber: number): string {
  return `citation-${messageId}-${citationNumber}`;
}

const FLASH_CLASS = "citation-flash";
const FLASH_DURATION_MS = 1400;
const CITATION_ROW_ATTR = "data-citation-row";

function flash(el: Element) {
  // Restart the animation even if this citation was just flashed (e.g. the
  // user clicks the same [n] marker twice in a row) by forcing a reflow
  // between removing and re-adding the class.
  el.classList.remove(FLASH_CLASS);
  void (el as HTMLElement).offsetWidth;
  el.classList.add(FLASH_CLASS);
  window.setTimeout(() => el.classList.remove(FLASH_CLASS), FLASH_DURATION_MS);
}

// Forward jump: an inline "[n]" marker in the answer text -> its entry in
// the Sources footer. Citations sharing a document are grouped into one
// footer row (citation-footer.tsx) — every number in the group still gets
// its own #id anchor (so every inline "[n]" resolves to *something*), but
// only the row's first index actually carries the id on the visible row
// itself; the rest are invisible anchors placed inside that same row. Rather
// than flash the (possibly invisible) exact match, this walks up to the
// nearest [data-citation-row] ancestor and flashes/scrolls that instead.
export function scrollToAndFlashCitation(elementId: string) {
  const el = document.getElementById(elementId);
  if (!el) return;
  const target = el.closest(`[${CITATION_ROW_ATTR}]`) ?? el;

  target.scrollIntoView({ behavior: "smooth", block: "center" });
  flash(target);
}

// Reverse jump: clicking a footer citation's "[n]" badge scrolls to and
// flashes the *first* inline occurrence of that marker in the answer text
// (rehype-citation-links.ts gives every inline marker a matching
// data-citation anchor with this same href, even though there's normally
// only one occurrence per number).
export function scrollToAndFlashInlineCitation(messageId: string, citationNumber: number) {
  const href = `#${citationElementId(messageId, citationNumber)}`;
  const el = document.querySelector(`a[data-citation="true"][href="${href}"]`);
  if (!el) return;

  el.scrollIntoView({ behavior: "smooth", block: "center" });
  flash(el);
}
