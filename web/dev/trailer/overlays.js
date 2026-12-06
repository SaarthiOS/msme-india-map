// Trailer overlays, drawn in output pixels (1920×1080) on top of the rendered map: title and end cards, captions,
// chips, the lens legend, the city panel and the states leaderboard. Canvas 2D only, using the app's own icons
// (with the emoji the app falls back to where a lens has no drawn icon). Adapted from usaciv's trailer (MIT).
import { drawIcon, hasIcon } from "../../js/icons.js";

export const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
export const SANS = '-apple-system, "Helvetica Neue", "Segoe UI", system-ui, sans-serif';
const GOLD = "#c9a45c", GOLD_HI = "#ecd08e", INK = "#efe4c6", INK_DIM = "#b9ab88";

// Layout: landscape (1920×1080), or vertical (1080×1920) for Reels and Shorts, where the text stays inside the
// platforms' safe area: clear of the bar at the top, the caption drawn over the bottom and the buttons on the right.
let VERT = false;
export function setVertical(v) { VERT = !!v; }
export const SAFE_V = { top: 250, bottom: 330, left: 64, right: 150 };

/** Split text into lines no wider than maxW in the current font (at most `max` lines; the last one may overrun). */
function wrapLines(ctx, text, maxW, max = 3) {
  const words = String(text).split(/\s+/);
  const lines = [];
  let cur = "";
  for (const wd of words) {
    const t = cur ? `${cur} ${wd}` : wd;
    if (cur && ctx.measureText(t).width > maxW && lines.length < max - 1) { lines.push(cur); cur = wd; }
    else cur = t;
  }
  if (cur) lines.push(cur);
  return lines;
}

// --- timing helpers -----------------------------------------------------------------------------------------------
export const clamp01 = (t) => Math.max(0, Math.min(1, t));
export const smooth = (t) => { t = clamp01(t); return t * t * (3 - 2 * t); };
export const easeInOut = (t) => { t = clamp01(t); return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2; };
export const easeOut = (t) => { t = clamp01(t); return 1 - (1 - t) ** 3; };
export const lerp = (a, b, t) => a + (b - a) * t;
/** 0 before `a`, eased up to 1 over `fin` s, held, eased down to 0 over `fout` s ending at `b`. */
export function win(t, a, b, fin = 0.35, fout = 0.35) {
  if (t < a || t > b) return 0;
  return Math.min(fin > 0 ? smooth((t - a) / fin) : 1, fout > 0 ? smooth((b - t) / fout) : 1);
}

function spacing(ctx, px) {
  if ("letterSpacing" in ctx) ctx.letterSpacing = `${px}px`;
}

// --- frame treatments ---------------------------------------------------------------------------------------------
export function vignette(ctx, W, H, k = 0.55) {
  if (k <= 0) return;
  const g = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 1.05);
  g.addColorStop(0, "rgba(4,8,14,0)");
  g.addColorStop(1, `rgba(4,8,14,${k})`);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);
}

export function darken(ctx, W, H, a) {
  if (a <= 0) return;
  ctx.fillStyle = `rgba(5,9,15,${a})`;
  ctx.fillRect(0, 0, W, H);
}

/** A horizontal band of shade behind captions: transparent at the top edge, `a` at the bottom. */
function bottomShade(ctx, W, H, h, a) {
  const g = ctx.createLinearGradient(0, H - h, 0, H);
  g.addColorStop(0, "rgba(5,9,15,0)");
  g.addColorStop(0.55, `rgba(5,9,15,${a * 0.75})`);
  g.addColorStop(1, `rgba(5,9,15,${a})`);
  ctx.fillStyle = g;
  ctx.fillRect(0, H - h, W, h);
}

// The app's emblem: a gold-rimmed saffron disc with a cog (as in the top bar), never a national emblem.
function cog(ctx, cx, cy, R, fill) {
  const teeth = 8, r0 = R * 0.74;
  ctx.beginPath();
  for (let k = 0; k < teeth * 4; k++) {
    const a = (k / (teeth * 4)) * Math.PI * 2 - Math.PI / 2;
    const rr = k % 4 === 1 || k % 4 === 2 ? R : r0;
    ctx.lineTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr);
  }
  ctx.closePath();
  ctx.moveTo(cx + R * 0.34, cy);
  ctx.arc(cx, cy, R * 0.34, 0, Math.PI * 2, true);
  ctx.fillStyle = fill;
  ctx.fill("evenodd");
}

function emblem(ctx, x, y, r) {
  ctx.beginPath(); ctx.arc(x, y, r + 3, 0, Math.PI * 2); ctx.fillStyle = "#120d06"; ctx.fill();
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
  const g = ctx.createLinearGradient(x, y - r, x, y + r);
  g.addColorStop(0, "#f1d690"); g.addColorStop(1, "#9c7633");
  ctx.fillStyle = g; ctx.fill();
  ctx.beginPath(); ctx.arc(x, y, r * 0.84, 0, Math.PI * 2);
  const o = ctx.createLinearGradient(x, y - r, x, y + r);
  o.addColorStop(0, "#f0a04a"); o.addColorStop(1, "#c4621c");
  ctx.fillStyle = o; ctx.fill();
  cog(ctx, x, y, r * 0.56, "#fff4dc");
}

/** An icon id from icons.js, or the emoji the app shows in its place. */
export function glyphAt(ctx, o, x, y, size, opts = { shadow: true }) {
  if (o.icon && hasIcon(o.icon)) { drawIcon(ctx, o.icon, x, y, size, opts); return; }
  if (!o.emoji) return;
  ctx.save();
  ctx.font = `${Math.round(size * 0.72)}px "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(o.emoji, x, y + size * 0.04);
  ctx.restore();
}

// An ornamental rule: line – diamond – line.
function ornament(ctx, cx, y, half, alpha = 1) {
  ctx.save();
  ctx.globalAlpha *= alpha;
  const g = ctx.createLinearGradient(cx - half, 0, cx + half, 0);
  g.addColorStop(0, "rgba(201,164,92,0)");
  g.addColorStop(0.5, "rgba(236,208,142,1)");
  g.addColorStop(1, "rgba(201,164,92,0)");
  ctx.fillStyle = g;
  ctx.fillRect(cx - half, y - 1, half - 18, 2);
  ctx.fillRect(cx + 18, y - 1, half - 18, 2);
  ctx.beginPath();
  ctx.moveTo(cx, y - 7); ctx.lineTo(cx + 9, y); ctx.lineTo(cx, y + 7); ctx.lineTo(cx - 9, y); ctx.closePath();
  ctx.fillStyle = GOLD_HI;
  ctx.fill();
  ctx.restore();
}

/** Gold, engraved serif text (centred at x). */
function goldText(ctx, text, x, y, px, { track = 0.12, align = "center", weight = "bold", maxW = 0 } = {}) {
  ctx.save();
  ctx.font = `${weight} ${px}px ${SERIF}`;
  spacing(ctx, px * track);
  if (maxW > 0) {
    const wd = ctx.measureText(text).width;
    if (wd > maxW) {
      px *= maxW / wd;
      ctx.font = `${weight} ${px}px ${SERIF}`;
      spacing(ctx, px * track);
    }
  }
  ctx.textAlign = align;
  ctx.textBaseline = "alphabetic";
  // drop shadow
  ctx.fillStyle = "rgba(0,0,0,.75)";
  ctx.shadowColor = "rgba(0,0,0,.8)";
  ctx.shadowBlur = px * 0.25;
  ctx.fillText(text, x, y + px * 0.04);
  ctx.shadowBlur = 0;
  ctx.shadowColor = "transparent";
  const g = ctx.createLinearGradient(0, y - px * 0.8, 0, y + px * 0.1);
  g.addColorStop(0, "#fff0c4");
  g.addColorStop(0.45, "#ecd08e");
  g.addColorStop(0.55, "#c9a45c");
  g.addColorStop(1, "#8f6a2c");
  ctx.fillStyle = g;
  ctx.fillText(text, x, y);
  ctx.lineWidth = Math.max(1, px / 60);
  ctx.strokeStyle = "rgba(60,40,10,.55)";
  ctx.strokeText(text, x, y);
  ctx.restore();
}

function plainText(ctx, text, x, y, font, color, { align = "center", track = 0, shadow = true, maxW = 0 } = {}) {
  ctx.save();
  ctx.font = font;
  spacing(ctx, track);
  if (maxW > 0) {
    const wd = ctx.measureText(text).width;
    if (wd > maxW) {
      ctx.font = font.replace(/(\d+(?:\.\d+)?)px/, (m, v) => `${(+v * maxW) / wd}px`);
      spacing(ctx, (track * maxW) / wd);
    }
  }
  ctx.textAlign = align;
  ctx.textBaseline = "alphabetic";
  if (shadow) {
    ctx.shadowColor = "rgba(0,0,0,.85)";
    ctx.shadowBlur = 10;
    ctx.shadowOffsetY = 2;
  }
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
  ctx.restore();
}

// --- title and end cards ------------------------------------------------------------------------------------------

/** k: 0..1 reveal progress (the title's tracking eases in). */
export function titleCard(ctx, W, H, cfg, alpha, k = 1) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const cy = H * (VERT ? 0.42 : 0.46);
  emblem(ctx, W / 2, cy - 170, 38);
  goldText(ctx, cfg.title.toUpperCase(), W / 2, cy, 118, { track: 0.06 + 0.06 * easeOut(k), maxW: W - 2 * SAFE_V.left });
  ornament(ctx, W / 2, cy + 44, VERT ? 300 : 360, smooth(k * 1.4 - 0.2));
  if (cfg.subtitle) subtitleLines(ctx, W, cfg.subtitle, cy + 108, 46, 0.5);
  ctx.restore();
}

export function endCard(ctx, W, H, cfg, lines, alpha, k = 1) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const cy = H * (VERT ? 0.4 : 0.42), maxW = W - 2 * SAFE_V.left;
  emblem(ctx, W / 2, cy - 160, 36);
  goldText(ctx, cfg.title.toUpperCase(), W / 2, cy, 104, { track: 0.11, maxW });
  ornament(ctx, W / 2, cy + 40, VERT ? 300 : 340);
  const sl = cfg.subtitle ? subtitleLines(ctx, W, cfg.subtitle, cy + 102, 42, 0.4) : 1;
  const dy = (sl - 1) * 54;
  ctx.globalAlpha = alpha * smooth(k * 2);
  plainText(ctx, lines.facts, W / 2, cy + 196 + dy, `600 38px ${SANS}`, GOLD_HI, { track: 1.5, maxW });
  const cta = cfg.url || lines.fallback;
  if (cta) {
    ctx.globalAlpha = alpha * smooth(k * 2 - 0.4);
    plainText(ctx, cta, W / 2, cy + 290 + dy, `600 ${cfg.url ? 54 : 44}px ${SANS}`, "#ffffff", { track: cfg.url ? 1 : 3, maxW });
  }
  if (lines.by) {
    ctx.globalAlpha = alpha * smooth(k * 2 - 0.7);
    plainText(ctx, lines.by, W / 2, cy + 372 + dy, `500 34px ${SANS}`, INK_DIM, { track: 2, maxW });
  }
  ctx.restore();
}

/** A shade from the top edge down (behind a Reel's hook text): `a` at the top, clear at h. */
export function topShade(ctx, W, h, a) {
  if (a <= 0) return;
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, `rgba(5,9,15,${a})`);
  g.addColorStop(0.6, `rgba(5,9,15,${a * 0.7})`);
  g.addColorStop(1, "rgba(5,9,15,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, h);
}

/**
 * A Reel's hook, centred in the top of the tall frame: {kicker (small caps between two rules), big (the number, in
 * engraved gold), line (one or two lines of plain text)}. k: 0..1 reveal (the number settles from a little larger).
 * Returns the y just under the text.
 */
export function hookCard(ctx, W, H, c, alpha, k = 1) {
  if (alpha <= 0) return 0;
  ctx.save();
  ctx.globalAlpha = alpha;
  const maxW = W - 2 * SAFE_V.left;
  let y = SAFE_V.top + 40;
  if (c.kicker) {
    ctx.font = `600 32px ${SANS}`;
    spacing(ctx, 6);
    const kw = ctx.measureText(c.kicker.toUpperCase()).width;
    ctx.fillStyle = GOLD;
    ctx.fillRect(W / 2 - kw / 2 - 74, y - 12, 50, 3);
    ctx.fillRect(W / 2 + kw / 2 + 24, y - 12, 50, 3);
    plainText(ctx, c.kicker.toUpperCase(), W / 2, y, `600 32px ${SANS}`, GOLD_HI, { track: 6, maxW: maxW - 160 });
  }
  const px = (c.bigPx || 210) * (1.06 - 0.06 * easeOut(k));
  y += 40 + px * 0.86;
  goldText(ctx, c.big, W / 2, y, px, { track: 0.02, maxW });
  y += 40;
  if (c.line) {
    ctx.save();
    ctx.globalAlpha *= smooth(k * 1.6 - 0.2);
    const font = `600 48px ${SANS}`;
    ctx.font = font;
    const lines = wrapLines(ctx, c.line, maxW - 20, 3);
    lines.forEach((ln) => { y += 60; plainText(ctx, ln, W / 2, y, font, INK, { maxW }); });
    ctx.restore();
  }
  ctx.restore();
  return y;
}

/** The italic subtitle under a card's title: one line, or wrapped onto two in the vertical frame. Returns the count. */
function subtitleLines(ctx, W, text, y, px, track) {
  const font = `italic ${px}px ${SERIF}`;
  if (!VERT) { plainText(ctx, text, W / 2, y, font, INK, { track }); return 1; }
  ctx.save();
  ctx.font = font;
  spacing(ctx, track);
  const lines = wrapLines(ctx, text, W - 2 * SAFE_V.left - 40, 2);
  ctx.restore();
  lines.forEach((ln, i) => plainText(ctx, ln, W / 2, y + i * px * 1.25, font, INK, { track, maxW: W - 2 * SAFE_V.left }));
  return lines.length;
}

// --- captions -----------------------------------------------------------------------------------------------------

/**
 * Lower-left caption: {kicker (small caps, gold), title (big serif), sub (sans), source (small)}. `p` is the reveal
 * progress used to slide it up.
 */
export function caption(ctx, W, H, c, alpha, p = 1) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const x = VERT ? SAFE_V.left : 96;
  let y = (VERT ? H - SAFE_V.bottom : H - 92) + (1 - easeOut(p)) * 30;
  if (VERT) {
    // a taller shade (the text block is higher and may wrap), and every line wrapped to the safe width
    bottomShade(ctx, W, H, 900, 0.92);
    const maxW = W - SAFE_V.left - SAFE_V.right;
    const block = (text, font, track, gap, draw) => {
      ctx.save();
      ctx.font = font;
      spacing(ctx, track);
      const lines = wrapLines(ctx, text, maxW, 2);
      ctx.restore();
      for (let i = lines.length - 1; i >= 0; i--) { draw(lines[i], y); y -= gap; }
    };
    if (c.source) { block(c.source, `500 30px ${SANS}`, 0.5, 40, (ln, yy) => plainText(ctx, ln, x, yy, `500 30px ${SANS}`, "#cfc29f", { align: "left", track: 0.5, maxW })); y -= 18; }
    if (c.sub) { block(c.sub, `600 42px ${SANS}`, 0, 54, (ln, yy) => plainText(ctx, ln, x, yy, `600 42px ${SANS}`, INK, { align: "left", maxW })); y -= 16; }
    if (c.title) { block(c.title, `bold 74px ${SERIF}`, 74 * 0.03, 84, (ln, yy) => goldText(ctx, ln, x, yy, 74, { align: "left", track: 0.03, maxW })); y -= 8; }
  } else {
    bottomShade(ctx, W, H, 420, 0.9);
    if (c.source) {
      plainText(ctx, c.source, x, y, `500 30px ${SANS}`, "#cfc29f", { align: "left", track: 0.5 });
      y -= 58;
    }
    if (c.sub) {
      plainText(ctx, c.sub, x, y, `600 42px ${SANS}`, INK, { align: "left" });
      y -= 70;
    }
    if (c.title) {
      goldText(ctx, c.title, x, y, 78, { align: "left", track: 0.03 });
      y -= 92;
    }
  }
  if (c.kicker) {
    ctx.fillStyle = GOLD;
    ctx.fillRect(x, y - 13, 46, 3);
    plainText(ctx, c.kicker.toUpperCase(), x + 62, y, `600 28px ${SANS}`, GOLD_HI, { align: "left", track: 5 });
  }
  ctx.restore();
}

/** A pill chip with an icon medallion: {icon, label, sub}. Returns its height. (x, y) = top-left. */
export function chip(ctx, x, y, c, alpha, { size = 1 } = {}) {
  if (alpha <= 0) return 0;
  ctx.save();
  ctx.globalAlpha = alpha;
  const h = 76 * size, ic = 58 * size;
  ctx.font = `bold ${36 * size}px ${SERIF}`;
  spacing(ctx, 1.5);
  const lw = ctx.measureText(c.label).width;
  ctx.font = `500 ${25 * size}px ${SANS}`;
  spacing(ctx, 0.4);
  const sw = c.sub ? ctx.measureText(c.sub).width : 0;
  const wdt = h + 18 * size + Math.max(lw, sw) + 34 * size;
  const r = h / 2;
  ctx.beginPath();
  ctx.roundRect(x, y, wdt, h, r);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(36,54,74,.94)");
  g.addColorStop(1, "rgba(17,26,37,.94)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.6)";
  ctx.shadowBlur = 18;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  if (c.icon && hasIcon(c.icon)) drawIcon(ctx, c.icon, x + r, y + r, ic, { shadow: true });
  const tx = x + h + 14 * size;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.font = `bold ${36 * size}px ${SERIF}`;
  spacing(ctx, 1.5);
  ctx.fillStyle = GOLD_HI;
  ctx.fillText(c.label, tx, y + (c.sub ? 38 : 50) * size);
  if (c.sub) {
    ctx.font = `500 ${25 * size}px ${SANS}`;
    spacing(ctx, 0.4);
    ctx.fillStyle = "#cfc29f";
    ctx.fillText(c.sub, tx, y + 65 * size);
  }
  ctx.restore();
  return h;
}

/**
 * The lens legend, top-right: name + unit + a colour ramp with its end values. During a change from A to B (k 0..1)
 * the box stays put, the ramp crossfades and the text never overlaps: A's text slides up and out over the first
 * half, B's rises in over the second.
 */
export function lensLegend(ctx, W, H, A, alpha, B = null, k = 0) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const wdt = 620, x = VERT ? (W - wdt) / 2 : W - wdt - 80, y = VERT ? SAFE_V.top : 70, h = 196;
  ctx.beginPath();
  ctx.roundRect(x, y, wdt, h, 14);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(36,54,74,.95)");
  g.addColorStop(1, "rgba(15,23,33,.95)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.6)";
  ctx.shadowBlur = 24;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  ctx.save();
  ctx.clip();
  const rx = x + 34, ry = y + 118, rw = wdt - 68, rh = 22;
  ctx.fillStyle = "rgba(0,0,0,.7)";
  ctx.fillRect(rx - 2, ry - 2, rw + 4, rh + 4);
  const ramp = (L, a) => {
    if (a <= 0) return;
    const rg = ctx.createLinearGradient(rx, 0, rx + rw, 0);
    L.ramp.forEach((c, i) => rg.addColorStop(i / (L.ramp.length - 1), c));
    ctx.globalAlpha = alpha * a;
    ctx.fillStyle = rg;
    ctx.fillRect(rx, ry, rw, rh);
  };
  ramp(A, 1);
  if (B) ramp(B, smooth(k));
  const text = (L, a, dy) => {
    if (a <= 0) return;
    ctx.globalAlpha = alpha * a;
    glyphAt(ctx, L, x + 58, y + 58 + dy, 66);
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.font = `bold 46px ${SERIF}`;
    spacing(ctx, 3);
    ctx.fillStyle = GOLD_HI;
    ctx.fillText(L.name.toUpperCase(), x + 110, y + 62 + dy, wdt - 140);
    ctx.font = `500 23px ${SANS}`;
    spacing(ctx, 0.3);
    ctx.fillStyle = INK_DIM;
    ctx.fillText(L.unit, x + 112, y + 94 + dy, wdt - 140);
    ctx.font = `600 25px ${SANS}`;
    spacing(ctx, 0);
    ctx.fillStyle = INK;
    ctx.fillText(L.lo, rx, ry + rh + 34 + dy * 0.4);
    ctx.textAlign = "right";
    ctx.fillText(L.hi, rx + rw, ry + rh + 34 + dy * 0.4);
  };
  if (B && k > 0) {
    const out = smooth(k / 0.55), inn = smooth((k - 0.45) / 0.55);
    text(A, 1 - out, -28 * out);
    text(B, inn, 28 * (1 - inn));
  } else text(A, 1, 0);
  ctx.restore();
  ctx.restore();
}

/** A gold ring that pulses around a point on the map (to point at the city a caption names). */
export function pulseRing(ctx, x, y, r, alpha, t) {
  if (alpha <= 0) return;
  ctx.save();
  for (let i = 0; i < 2; i++) {
    const p = ((t * 0.9 + i * 0.5) % 1);
    ctx.globalAlpha = alpha * (1 - p) * 0.85;
    ctx.beginPath();
    ctx.arc(x, y, r * (0.75 + 0.6 * p), 0, Math.PI * 2);
    ctx.lineWidth = 5 * (1 - p) + 1.5;
    ctx.strokeStyle = GOLD_HI;
    ctx.shadowColor = "rgba(255,210,120,.9)";
    ctx.shadowBlur = 18;
    ctx.stroke();
  }
  ctx.restore();
}

// --- city panel -------------------------------------------------------------------------------------------------

/**
 * The city "screen": a right-hand panel in the style of the app's City View dock.
 * P = {name, full, badge: {label, color, icon}, stats: [[value, label]], gi: {count, items: [{icon, name}], names},
 *      makes: {line, sub}, clusters: [{icon, name, line}], source}
 * slide: 0..1 (slides in from the right); tt: seconds since the panel started (the medallions and rows pop in).
 */
export function cityPanel(ctx, W, H, P, alpha, slide, tt) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const pw = VERT ? W - 96 : 820;
  const x = VERT ? 48 : W - pw - 56 + (1 - easeOut(slide)) * (pw + 80);
  const y = VERT ? 880 + (1 - easeOut(slide)) * (H - 800) : 56, h = VERT ? H - 880 - 300 : H - 112;
  ctx.beginPath();
  ctx.roundRect(x, y, pw, h, 16);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(30,46,64,.96)");
  g.addColorStop(1, "rgba(12,19,28,.96)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.7)";
  ctx.shadowBlur = 30;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  ctx.save();
  ctx.clip();
  const px = x + 44, iw = pw - 88;
  let cy = y + 92;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  goldText(ctx, P.name.toUpperCase(), px, cy, 64, { align: "left", track: 0.08 });
  if (P.badge) {
    ctx.font = `bold 26px ${SANS}`;
    spacing(ctx, 1.5);
    const bw = ctx.measureText(P.badge.label.toUpperCase()).width + 74;
    const bx = x + pw - 44 - bw, by = cy - 46;
    ctx.beginPath();
    ctx.roundRect(bx, by, bw, 50, 25);
    ctx.fillStyle = P.badge.color;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(255,240,200,.7)";
    ctx.stroke();
    if (P.badge.icon && hasIcon(P.badge.icon)) drawIcon(ctx, P.badge.icon, bx + 26, by + 25, 40, { shadow: false });
    ctx.fillStyle = "#fffaf0";
    ctx.fillText(P.badge.label.toUpperCase(), bx + 52, by + 35);
  }
  cy += 40;
  ctx.font = `500 22px ${SANS}`;
  spacing(ctx, 0.3);
  ctx.fillStyle = INK_DIM;
  ctx.fillText(P.full, px, cy, iw);
  const rule = () => { ctx.fillStyle = "rgba(201,164,92,.5)"; ctx.fillRect(px, cy, iw, 1.5); };
  const head = (text) => {
    ctx.font = `600 24px ${SANS}`;
    spacing(ctx, 4);
    ctx.fillStyle = GOLD_HI;
    ctx.textAlign = "left";
    ctx.fillText(text, px, cy);
  };
  // stats row
  cy += 30;
  rule();
  cy += 66;
  const colW = iw / P.stats.length;
  P.stats.forEach(([val, lab], i) => {
    const sx = px + i * colW;
    ctx.font = `bold 46px ${SERIF}`;
    spacing(ctx, 0.5);
    ctx.fillStyle = INK;
    ctx.fillText(val, sx, cy);
    ctx.font = `500 21px ${SANS}`;
    spacing(ctx, 1.2);
    ctx.fillStyle = INK_DIM;
    ctx.fillText(lab.toUpperCase(), sx, cy + 32);
  });
  cy += 74;
  rule();
  // GI products: one medallion per product, popping in one by one, then the best-known names
  if (P.gi) {
    cy += 52;
    head(`GEOGRAPHICAL INDICATIONS · ${P.gi.count}`);
    const n = P.gi.items.length, gap = Math.min(iw / Math.max(8, n), 64), ic = Math.min(54, gap * 0.92);
    const fy = cy + 56;
    P.gi.items.forEach((it, i) => {
      const a = smooth((tt - 0.35 - i * 0.06) / 0.2);
      if (a <= 0) return;
      ctx.save();
      ctx.globalAlpha *= a;
      drawIcon(ctx, it.icon, px + i * gap + gap / 2, fy - (1 - a) * 10, ic * (0.8 + 0.2 * easeOut(a)), { shadow: true });
      ctx.restore();
    });
    cy = fy + 66;
    const a = smooth((tt - 0.35 - n * 0.06) / 0.4);
    if (a > 0) {
      ctx.save();
      ctx.globalAlpha *= a;
      ctx.font = `600 29px ${SANS}`;
      spacing(ctx, 0);
      ctx.fillStyle = INK;
      ctx.fillText(P.gi.names, px, cy, iw);
      ctx.restore();
    }
    cy += 34;
    rule();
  }
  // what it makes and its craft clusters: rows with an icon, coming in after the medallions
  const rows = [...(P.makes ? [{ ...P.makes, head: "WHAT IT MAKES" }] : []), ...(P.clusters || []).map((c, k) => ({ ...c, head: k ? null : "CRAFT CLUSTERS" }))];
  let delay = 1.5;
  for (const r of rows) {
    if (r.head) {
      cy += 52;
      const a = smooth((tt - delay) / 0.3);
      ctx.save();
      ctx.globalAlpha *= a;
      head(r.head);
      ctx.restore();
      cy += 26;
    }
    const a = smooth((tt - delay - 0.15) / 0.3);
    if (a > 0) {
      ctx.save();
      ctx.globalAlpha *= a;
      if (r.icon && hasIcon(r.icon)) drawIcon(ctx, r.icon, px + 32, cy + 34, 60, { shadow: true });
      ctx.font = `bold 34px ${SERIF}`;
      spacing(ctx, 1);
      ctx.fillStyle = INK;
      ctx.fillText(r.name, px + 82, cy + 30, iw - 90);
      ctx.font = `500 23px ${SANS}`;
      spacing(ctx, 0.2);
      ctx.fillStyle = INK_DIM;
      ctx.fillText(r.line, px + 82, cy + 62, iw - 90);
      ctx.restore();
    }
    cy += 84;
    delay += 0.3;
  }
  ctx.font = `500 19px ${SANS}`;
  spacing(ctx, 0.5);
  ctx.fillStyle = "rgba(185,171,136,.85)";
  ctx.fillText(P.source, px, y + h - 30, iw);
  ctx.restore();
  ctx.restore();
}

// --- leaderboard --------------------------------------------------------------------------------------------------

/**
 * The top states, top-right: {title, rows: [{name, value, text, color}], source}. Each row slides in and its bar
 * grows, one after another (tt: seconds since the board started).
 */
export function leaderboard(ctx, W, H, B, alpha, tt) {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  const rowH = 74, bw = VERT ? W - 2 * SAFE_V.left : 700, x = VERT ? SAFE_V.left : W - bw - 80, y = VERT ? SAFE_V.top : 70;
  const noteH = B.note ? 70 : 0;
  const h = 96 + B.rows.length * rowH + 20 + noteH;
  ctx.beginPath();
  ctx.roundRect(x, y, bw, h, 14);
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, "rgba(36,54,74,.95)");
  g.addColorStop(1, "rgba(15,23,33,.95)");
  ctx.fillStyle = g;
  ctx.shadowColor = "rgba(0,0,0,.6)";
  ctx.shadowBlur = 24;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2;
  ctx.strokeStyle = GOLD;
  ctx.stroke();
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.font = `600 24px ${SANS}`;
  spacing(ctx, 4);
  ctx.fillStyle = GOLD_HI;
  ctx.fillText(B.title.toUpperCase(), x + 34, y + 56);
  const max = Math.max(...B.rows.map((r) => r.value));
  B.rows.forEach((r, i) => {
    const a = smooth((tt - 0.2 - i * 0.22) / 0.3);
    if (a <= 0) return;
    const ry = y + 96 + i * rowH;
    ctx.save();
    ctx.globalAlpha *= a;
    ctx.translate((1 - easeOut(a)) * 30, 0);
    // rank medallion
    ctx.beginPath();
    ctx.arc(x + 58, ry + 22, 22, 0, Math.PI * 2);
    const m = ctx.createLinearGradient(0, ry, 0, ry + 44);
    m.addColorStop(0, "#f1d690"); m.addColorStop(1, "#9c7633");
    ctx.fillStyle = m;
    ctx.fill();
    ctx.font = `bold 24px ${SERIF}`;
    spacing(ctx, 0);
    ctx.textAlign = "center";
    ctx.fillStyle = "#1a1208";
    ctx.fillText(String(i + 1), x + 58, ry + 31);
    ctx.textAlign = "left";
    ctx.font = `bold 32px ${SERIF}`;
    spacing(ctx, 0.5);
    ctx.fillStyle = INK;
    ctx.fillText(r.name, x + 98, ry + 22);
    ctx.textAlign = "right";
    ctx.font = `bold 32px ${SERIF}`;
    ctx.fillStyle = GOLD_HI;
    ctx.fillText(r.text, x + bw - 34, ry + 22);
    ctx.textAlign = "left";
    const grow = easeOut(clamp01((tt - 0.35 - i * 0.22) / 0.6));
    const tw = bw - 132, tx = x + 98, ty = ry + 36;
    ctx.fillStyle = "rgba(0,0,0,.45)";
    ctx.fillRect(tx, ty, tw, 10);
    ctx.fillStyle = r.color || GOLD;
    ctx.fillRect(tx, ty, tw * (r.value / max) * grow, 10);
    ctx.restore();
  });
  if (B.note) {
    const a = smooth((tt - 0.4 - B.rows.length * 0.22) / 0.4);
    if (a > 0) {
      ctx.save();
      ctx.globalAlpha *= a;
      plainText(ctx, B.note, x + 34, y + 96 + B.rows.length * rowH + 34, `600 34px ${SANS}`, INK, { align: "left", maxW: bw - 68 });
      ctx.restore();
    }
  }
  if (B.source) {
    ctx.font = `500 19px ${SANS}`;
    spacing(ctx, 0.5);
    ctx.fillStyle = "rgba(185,171,136,.85)";
    ctx.fillText(B.source, x + 34, y + h - 14, bw - 68);
  }
  ctx.restore();
}

/** The opening reveal: land hexes, grouped by lens value (highest first), each group lifting out of the dark in
 *  turn. groups: [Path2D in world km]; frame: {cam, toScreen}; p: 0..1 through the reveal. */
export function revealDark(ctx, frame, groups, p, { span = 0.32, dark = "rgb(10,16,26)", depth = 0.86 } = {}) {
  if (p >= 1) return;
  const { cam } = frame;
  const [ox, oy] = frame.toScreen(0, 0), [ux] = frame.toScreen(1, 0);
  const k = ux - ox; // output px per km
  ctx.save();
  ctx.setTransform(k, 0, 0, k, ox, oy);
  ctx.fillStyle = dark;
  groups.forEach((path, b) => {
    const q = clamp01((p - (b / groups.length) * (1 - span)) / span);
    if (q >= 1) return;
    ctx.globalAlpha = depth * (1 - easeOut(q));
    ctx.fill(path);
  });
  ctx.restore();
  void cam;
}
