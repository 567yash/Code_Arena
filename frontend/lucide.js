import { createIcons, icons } from "lucide";

// Expose only icons referenced by data-lucide attributes in rendered templates.
function initializeLucideIcons() {
  createIcons({ icons });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initializeLucideIcons, { once: true });
} else {
  initializeLucideIcons();
}
