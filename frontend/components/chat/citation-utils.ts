// Citation anchor ids are scoped per-message, not just per-index — every
// assistant message renders its own Sources panel starting at [1], so a
// plain "citation-1" id would collide across messages in the same
// conversation and jump to the wrong one (always the first in the DOM).
export function citationElementId(messageId: string, citationNumber: number): string {
  return `citation-${messageId}-${citationNumber}`;
}

const FLASH_CLASS = "citation-flash";
const FLASH_DURATION_MS = 1400;

export function scrollToAndFlashCitation(elementId: string) {
  const el = document.getElementById(elementId);
  if (!el) return;

  el.scrollIntoView({ behavior: "smooth", block: "center" });

  // Restart the animation even if this citation was just flashed (e.g. the
  // user clicks the same [n] marker twice in a row) by forcing a reflow
  // between removing and re-adding the class.
  el.classList.remove(FLASH_CLASS);
  void el.offsetWidth;
  el.classList.add(FLASH_CLASS);
  window.setTimeout(() => el.classList.remove(FLASH_CLASS), FLASH_DURATION_MS);
}
