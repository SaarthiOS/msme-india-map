// Original advisor emblems: a gilded medallion with a simple glyph, drawn as inline SVG (no external art).
import { esc } from "./util.js";

const GLYPHS = {
  msme: `<circle cx="32" cy="25" r="11" fill="none" stroke="#fff4d2" stroke-width="2.4"/>
    <circle cx="32" cy="25" r="2.6" fill="#fff4d2" stroke="#2a1d08" stroke-width="1"/>
    <path d="M32 14v22M21 25h22M24.2 17.2l15.6 15.6M39.8 17.2 24.2 32.8" stroke="#fff4d2" stroke-width="1.4"/>
    <path d="M16 40h26c2 0 4 1.5 5 3.5H51v3H19l-3-3z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M24 46.5h12v5H24z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.3"/>`,
  // an anvil under a gear: the works
  manufacturing: `<path d="M32 10.5l2.6 3.3 4.1-1 .9 4.1 4.1.9-1 4.1 3.3 2.6-3.3 2.6 1 4.1-4.1.9-.9 4.1-4.1-1L32 38.5l-2.6-3.3-4.1 1-.9-4.1-4.1-.9 1-4.1-3.3-2.6 3.3-2.6-1-4.1 4.1-.9.9-4.1 4.1 1z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.3" stroke-linejoin="round"/>
    <circle cx="32" cy="24.5" r="5" fill="#c9a45c" stroke="#2a1d08" stroke-width="1.2"/>
    <path d="M14 42h30c2.5 0 4.5 1.6 5.5 3.6H52v3H22l-3-3h-5z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M26 48.6h12v4H26z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.3"/>`,
  // a classical bank: the informal economy's treasury
  economy: `<path d="M32 13 13 23v3h38v-3z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M17 29h5v15h-5zM25.5 29h5v15h-5zM33.5 29h5v15h-5zM42 29h5v15h-5z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.2"/>
    <path d="M14 46h36v5H14z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4"/>`,
  // two figures, one in front: who works in and owns the enterprises
  workforce: `<circle cx="24" cy="23" r="6.5" fill="#e9dcb7" stroke="#2a1d08" stroke-width="1.3"/>
    <path d="M12 47c0-8 5-13 12-13s12 5 12 13z" fill="#e9dcb7" stroke="#2a1d08" stroke-width="1.3"/>
    <circle cx="38" cy="26" r="7.5" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4"/>
    <path d="M24 52c0-9 6-15 14-15s14 6 14 15z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4"/>`,
  // a pot over a woven band: clusters and crafts
  crafts: `<path d="M26 14h12v3.5c0 1.2.7 2.2 1.7 2.9 4.6 3 7.3 7.7 7.3 12.6 0 7.9-6.7 13.5-15 13.5S17 40.9 17 33c0-4.9 2.7-9.6 7.3-12.6 1-.7 1.7-1.7 1.7-2.9z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.5" stroke-linejoin="round"/>
    <path d="M18.4 29.5h27.2M17.6 35h28.8" stroke="#8a6a2c" stroke-width="1.2" fill="none"/>
    <path d="M24 12h16v3H24z" fill="#e0b54c" stroke="#2a1d08" stroke-width="1.2"/>
    <path d="M12 52h40" stroke="#fff4d2" stroke-width="2.2" stroke-linecap="round"/>
    <path d="M14 49.5c4-2 8 2 12 0s8 2 12 0 8 2 12 0" stroke="#e0b54c" stroke-width="1.4" fill="none"/>`,
  // compass rose
  explorer: `<circle cx="32" cy="32" r="16" fill="none" stroke="#fff4d2" stroke-width="1.6" stroke-dasharray="2 3"/>
    <path d="M32 11 36 28 53 32 36 36 32 53 28 36 11 32 28 28z" fill="#fff4d2" stroke="#2a1d08" stroke-width="1.4" stroke-linejoin="round"/>
    <path d="M32 11 36 28 32 32zM53 32 36 36 32 32zM32 53 28 36 32 32zM11 32 28 28 32 32z" fill="#c9a45c"/>
    <circle cx="32" cy="32" r="2.6" fill="#2a1d08"/>`,
};

export function emblem(adv, size = 48, title = "") {
  const g = GLYPHS[adv.id] || GLYPHS.explorer;
  const gid = `advg-${adv.id}-${size}`;
  const a11y = title ? `role="img" aria-label="${esc(title)}"` : `aria-hidden="true" focusable="false"`;
  return `<svg class="adv-emblem" ${a11y} width="${size}" height="${size}" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <radialGradient id="${gid}-d" cx="40%" cy="35%" r="70%"><stop offset="0" stop-color="${esc(adv.color)}" stop-opacity="1"/><stop offset="1" stop-color="${esc(adv.dark || "#12202c")}"/></radialGradient>
      <linearGradient id="${gid}-r" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6dc8a"/><stop offset=".5" stop-color="#b4872f"/><stop offset="1" stop-color="#6e5020"/></linearGradient>
    </defs>
    <circle cx="32" cy="32" r="31" fill="#120d06"/>
    <circle cx="32" cy="32" r="29.5" fill="url(#${gid}-r)"/>
    <circle cx="32" cy="32" r="25.5" fill="url(#${gid}-d)" stroke="#2a1d08" stroke-width="1.2"/>
    <path d="M14 22a22 22 0 0 1 36 0" fill="none" stroke="rgba(255,240,200,.18)" stroke-width="3" stroke-linecap="round"/>
    ${g}
  </svg>`;
}
