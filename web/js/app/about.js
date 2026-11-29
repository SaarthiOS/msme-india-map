// "About this map": a dialog over the map, opened from the footer credit or a #about link. Its content is plain HTML
// already in index.html (written by `python -m pipeline seo` from web/data), so crawlers and visitors without
// JavaScript read it as the page itself (index.html's <noscript> styles); this module only opens and closes it.
// opts: {onLegal()} opens the legal disclaimer (the dialog's #legal links), without a hash change that would reset
// the map's lens and selection.
export function initAbout({ onLegal } = {}) {
  const modal = document.getElementById("about");
  if (!modal) return { open() {}, close() {}, toggle() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".about-card");
  let restore = null;

  const focusables = () => [...card.querySelectorAll("button, a[href]")];
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) return close();
    if (e.target.closest('a[href="#legal"]') && onLegal) {
      e.preventDefault();
      close();
      onLegal();
    }
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = focusables();
    const i = f.indexOf(document.activeElement);
    const next = e.shiftKey ? (i <= 0 ? f.length - 1 : i - 1) : (i < 0 || i === f.length - 1 ? 0 : i + 1);
    e.preventDefault(); // keep focus inside the dialog
    f[next]?.focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.scrollTop = 0;
      card.querySelector("[data-close]")?.focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
