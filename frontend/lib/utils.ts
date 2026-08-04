import { clsx, type ClassValue } from "clsx"
import { extendTailwindMerge } from "tailwind-merge"

// tailwind-merge ships a static ruleset mirroring stock Tailwind — it has no
// way to see this project's custom `--text-*` theme scale (app/globals.css).
// Without this, every one of those role names (text-sidebar, text-button, …)
// falls through to the generic "any unrecognized text-* is a color" catch-all
// and gets silently dropped whenever combined with a real text-color class
// (e.g. `cn("text-sidebar", "text-sidebar-foreground/75")` would keep only
// the second one). Registering them under the font-size group fixes that.
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [
        {
          text: [
            "display",
            "section",
            "card-title",
            "table-header",
            "table-body",
            "nav-item",
            "button",
            "field",
            "chat-user",
            "chat-assistant",
            "citation-filename",
            "citation-meta",
            "status-badge",
            "label-sm",
          ],
        },
      ],
    },
  },
})

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
