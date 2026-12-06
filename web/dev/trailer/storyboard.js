// The launch trailer's storyboard: shots, camera moves and the words on screen. Every number shown comes from
// web/data at render time (see gatherFacts and the shots below); nothing here is hard-coded data. Adapted from
// usaciv's trailer (MIT): the same eight shots and shot ids (score.js times the music to them), retold for India's
// MSMEs. Every measure on screen is an MSME measure, and India is drawn as on the Government of India's official map.
//
// To re-render with the site's address, set CONFIG.url and press Render again.
export const CONFIG = {
  title: "India × MSME",
  subtitle: "", // filled from the data: "4.5 crore MSMEs as a strategy game — built from public data"
  url: "saarthios.com/msme-india-map", // shown big on the end card ("" shows the cta line instead)
  cta: "Explore every district · link below",
};

import {
  titleCard, endCard, caption, chip, lensLegend, cityPanel, leaderboard, pulseRing, revealDark, vignette, darken,
  win, smooth, lerp, clamp01, setVertical, SAFE_V,
} from "./overlays.js";
import { badgeOf } from "../../js/ext/cityView/districts.js";
import { lensScale } from "../../js/world.js";

export const FPS = 30;
// ?format=vertical renders the 1080×1920 cut for Reels and Shorts (same shots, music and timing, re-framed).
// ?reel=<id> renders one of the short vertical Reels in reels.js (always 1080×1920).
const Q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
export const REEL = Q.get("reel");
export const VERT = Q.get("format") === "vertical" || !!REEL;
export const W = VERT ? 1080 : 1920, H = VERT ? 1920 : 1080;
setVertical(VERT);
const FADE = 0.45; // crossfade between shots, s

// --- number formatting (Indian numbering) ------------------------------------------------------------------------
export const int = (v) => Math.round(v).toLocaleString("en-IN");
export const lakh = (v) => `${(v / 1e5).toFixed(1)} lakh`;
export const crore = (v) => `${(v / 1e7).toFixed(1)} crore`;
const short = (v) => (v >= 1e7 ? `${(v / 1e7).toFixed(1)} Cr` : v >= 1e5 ? `${(v / 1e5).toFixed(1)}L` : int(v));
export const times = (v) => `${v.toFixed(1)}×`;
export const momentumOf = (o) => {
  const y = o?.udyam_years || {};
  return y["2022-23"] >= 50 && y["2025-26"] != null ? y["2025-26"] / y["2022-23"] : null;
};

// --- camera -----------------------------------------------------------------------------------------------------
/** Interpolate two camera keys: position linearly, zoom geometrically (so a zoom feels even). */
export function camAt(a, b, k) {
  return { x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), rpx: Math.exp(lerp(Math.log(a.rpx), Math.log(b.rpx), k)) };
}
/** A zoom between two keys that keeps the ground under the moving point steady (no swing). */
export function camZoom(a, b, k) {
  const rpx = Math.exp(lerp(Math.log(a.rpx), Math.log(b.rpx), k));
  const u = Math.abs(1 / b.rpx - 1 / a.rpx) < 1e-9 ? k : (1 / rpx - 1 / a.rpx) / (1 / b.rpx - 1 / a.rpx);
  return { x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), rpx };
}
/** A flight between two far-apart keys: it rises (zooms out by up to 1 + h) mid-way, so the ground never streaks. */
export function camFly(a, b, k, h = 4) {
  const c = camAt(a, b, k);
  return { ...c, rpx: c.rpx / (1 + h * Math.sin(Math.PI * k)) };
}
export const smoother = (k) => { k = clamp01(k); return k * k * k * (k * (6 * k - 15) + 10); };
export const glide = (k) => 0.35 * clamp01(k) + 0.65 * smooth(k);
export const easeOutQ = (k) => 1 - (1 - clamp01(k) ** 1.3) ** 4;

/** Everything the storyboard reads from the data, gathered once (so the words are checkable in one place). */
export function gatherFacts(stage) {
  const { data, w } = stage;
  const g = w.grid;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < g.size; i++) {
    if (w.raw.owner[i] < 0) continue;
    const x = g.cx(i), y = g.cy(i);
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  const land = { x0, y0, x1, y1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
  const css = { w: W / stage.dpr, h: H / stage.dpr };
  // the whole country: fills the landscape frame; in the vertical one it sits between the legend and the caption
  const homeRpx = Math.min((css.w * 0.94) / (x1 - x0 + 2 * g.R), (css.h * (VERT ? 0.47 : 0.92)) / (y1 - y0 + 2 * g.R)) * g.R;
  const src = new Map(data.sources.map((s) => [s.id, s]));
  const stateIdx = new Map(w.raw.states.map((s, i) => [s.abbr, i]));
  // a state's centre: the mean of its hexes
  const centreOf = (abbr) => {
    const k = stateIdx.get(abbr);
    let sx = 0, sy = 0, n = 0;
    for (let i = 0; i < g.size; i++) if (w.raw.owner[i] === k) { sx += g.cx(i); sy += g.cy(i); n++; }
    return n ? { x: sx / n, y: sy / n } : { x: land.cx, y: land.cy };
  };
  const n = data.nation.nation;
  const states = data.states.map((s) => ({ ...s, mom: momentumOf(s), idx: stateIdx.get(s.abbr) }));
  return {
    land, homeRpx, src, css, stateIdx, centreOf, n, states,
    momentum: momentumOf(n),
    risers: states.filter((s) => s.mom != null).sort((a, b) => b.mom - a.mom).slice(0, 3),
    top: states.filter((s) => s.udyam?.total).sort((a, b) => b.udyam.total - a.udyam.total).slice(0, 5),
    biggest: [...data.cities].filter((c) => c.udyam?.total).sort((a, b) => b.udyam.total - a.udyam.total)[0],
  };
}

/** The land hexes in `groups` equal groups by a lens's value, highest first (cells without a value last). */
export function revealGroups(stage, lensId, groups = 10) {
  const { w } = stage, g = w.grid, lens = stage.lensById.get(lensId), t = lensScale(lens);
  const cells = [];
  for (let i = 0; i < g.size; i++) {
    if (w.raw.owner[i] < 0) continue;
    const v = lens.values[i], tv = v == null ? null : t(v);
    cells.push([i, tv == null || Number.isNaN(tv) ? -1 : tv]);
  }
  cells.sort((a, b) => b[1] - a[1]);
  const paths = Array.from({ length: groups }, () => new Path2D());
  cells.forEach(([i], r) => {
    const p = paths[Math.min(groups - 1, Math.floor((r / cells.length) * groups))];
    const x = g.cx(i), y = g.cy(i);
    p.moveTo(x + g.corners[0][0], y + g.corners[0][1]);
    for (let c = 1; c < 6; c++) p.lineTo(x + g.corners[c][0], y + g.corners[c][1]);
    p.closePath();
  });
  return paths;
}

/** The City View panel's contents for a district: stats, GI products, what it makes, its craft clusters. */
export function cityPanelFor(stage, city, { clusters = VERT ? 0 : 1 } = {}) {
  const { data } = stage;
  const badge = badgeOf(data.districts, city.id);
  const KIND_ICON = { textile: "r-gi_textile", craft: "r-gi_craft", food: "r-gi_food", manufactured: "r-gi_manufactured" };
  const giList = [...(city.gi_list || [])].sort((a, b) => ["textile", "craft", "food", "manufactured"].indexOf(a.kind) - ["textile", "craft", "food", "manufactured"].indexOf(b.kind));
  const pretty = (s) => s.replace(/\bAnd\b/g, "&").replace(/\s+Craft$/i, "");
  const firstWord = giList[0]?.name.split(" ")[0] || "";
  const giNames = giList.slice(0, 3).map((g, i) => (i && g.name.startsWith(firstWord + " ") ? pretty(g.name.slice(firstWord.length + 1)) : pretty(g.name)));
  const fam = new Map((data.nation.mfg_families || []).map((f) => [f.id, f]));
  const lead = (city.manufacturing?.families || []).filter((f) => f[2] != null).sort((a, b) => b[2] - a[2])[0];
  const others = new Set(data.cities.filter((c) => c.id !== city.id).map((c) => c.name.toLowerCase()));
  const ownClusters = (city.cluster_list || []).filter((c) => !c.name.toLowerCase().split(/\s+/).some((wd) => others.has(wd)));
  const panel = {
    name: city.name,
    full: city.full,
    badge: badge && badge.district ? { label: badge.label, color: badge.color, icon: badge.icon } : null,
    stats: [[lakh(city.udyam.total), "MSMEs"], [times(momentumOf(city)), "new MSMEs vs FY23"], [city.udyam.per_1000.toFixed(1), "per 1,000 people"]],
    gi: city.gi?.count ? {
      count: city.gi.count,
      items: giList.map((g) => ({ icon: KIND_ICON[g.kind] || "r-gi_craft" })),
      names: `${giNames.join(" · ")}${city.gi.count > 3 ? ` · +${city.gi.count - 3} more` : ""}`,
    } : null,
    makes: lead && lead[2] >= 1.5 ? {
      icon: "i-manufacturing",
      name: fam.get(lead[0])?.name || lead[0][0].toUpperCase() + lead[0].slice(1),
      line: `${lead[2].toFixed(1)}× India's share of manufacturing workers (Census 2011)`,
    } : null,
    clusters: ownClusters.slice(0, clusters).map((c) => ({ icon: "r-cluster", name: c.name, line: `${int(c.artisans)} artisans · ${c.sector.toLowerCase()} · SFURTI, Ministry of MSME` })),
    source: "Udyam (Ministry of MSME) · GI Registry · SFURTI · Census 2011",
  };
  return panel;
}

/**
 * Build the shot list. Each shot: {id, t0, t1, render(sec) → [{view, alpha}] (map layers to blend, in order),
 * overlay(ctx, sec, frame)} where sec is the shot's local time and frame = {toScreen(x, y) → output px}.
 */
export function buildStoryboard(stage, cfg = CONFIG) {
  const { data } = stage;
  const F = gatherFacts(stage);
  const { land, homeRpx, src, n } = F;
  cfg = { ...cfg, subtitle: cfg.subtitle || `${crore(n.udyam.total)} MSMEs as a strategy game — built from public data` };
  const shots = [];
  const shot = (s) => { shots.push(s); return s; };
  const WIDE = { banners: false, resources: false, labels: false }; // whole-map look: no banners or state names
  const srcName = (id) => { const s = src.get(id); return s ? s.title.replace(/\s*\(.*?\)\s*/g, " ").trim() : id; };
  /** The camera that puts world point pt at output pixel (sx, sy) at hex radius rpx. */
  const place = (pt, rpx, sy = H / 2, sx = W / 2) => {
    const k = (rpx / stage.R) * stage.dpr;
    return { x: pt.x + (W / 2 - sx) / k, y: pt.y + (H / 2 - sy) / k, rpx };
  };
  const landC = { x: land.cx, y: land.cy };

  // Transitions (`trans` on the incoming shot): "dip" = through dark, "punch" = a quick zoom-through cut between
  // places far apart, "cut" = the camera carries on from the previous shot's last frame. Times are absolute seconds.
  const T_MOM = 3.6, T_BIG = 9.4, T_LENS = 13.6, T_CRAFT = 19.6, T_CITY = 24.4, T_BOARD = 29.6, T_END = 32.8, T_OUT = 36;

  // 1. Title over the whole map: the districts light up out of the dark, fastest-growing first. -----------------
  const MOM = stage.lensById.get("momentum");
  const glow = revealGroups(stage, "momentum");
  const ne = F.centreOf(F.risers[0]?.abbr || "ML");
  const homeA = VERT ? place(landC, homeRpx * 0.97, 900) : { x: land.cx, y: land.cy, rpx: homeRpx * 0.97 };
  const homeB = VERT ? place({ x: lerp(land.cx, ne.x, 0.4), y: lerp(land.cy, ne.y, 0.4) }, homeRpx * 1.22, 860)
    : { x: lerp(land.cx, ne.x, 0.32), y: lerp(land.cy, ne.y, 0.32), rpx: homeRpx * 1.3 };
  // one slow push from the title through the momentum shot, towards the fastest-growing state
  const momCam = (T) => camAt(homeA, homeB, glide(T / (T_BIG + 0.3)));
  shot({
    id: "title", t0: 0, t1: T_MOM + 0.2,
    render: (t) => [{ view: { ...momCam(t), lens: "momentum", ...WIDE } }],
    overlay(ctx, t, frame) {
      revealDark(ctx, frame, glow, clamp01((t - 0.2) / 2.6));
      darken(ctx, W, H, 0.42 * (1 - smooth((t - T_MOM + 0.9) / 0.8))); // gone just before the cut
      vignette(ctx, W, H, 0.85);
      titleCard(ctx, W, H, cfg, win(t, -0.5, T_MOM - 0.05, 0.9, 0.6), clamp01((t + 0.4) / 1.6));
    },
  });

  // 2. Momentum: the headline. The camera keeps pushing towards the Northeast; rings mark the three fastest states.
  const MOM_T = T_BIG - T_MOM;
  const legendOf = (l) => ({ name: l.name, unit: l.unit, icon: l.icon, emoji: l.emoji, ramp: l.ramp, lo: stage.formatLensTick(l, 0, 0), hi: stage.formatLensTick(l, 1, 4) });
  shot({
    id: "rockies", t0: T_MOM, trans: "cut", t1: T_BIG,
    render: (t) => [
      { view: { ...momCam(T_MOM + t), lens: "momentum", ...WIDE } },
      { view: { ...momCam(T_MOM + t), lens: "momentum", ...WIDE, labels: true }, alpha: smooth((t - 0.2) / 0.6) },
    ],
    overlay(ctx, t, frame) {
      vignette(ctx, W, H, 0.85 - 0.5 * smooth(t / 0.8)); // carries on from the title's
      const a = win(t, 0.4, MOM_T - 0.05, 0.45, 0.3);
      F.risers.forEach((s, i) => {
        const c = F.centreOf(s.abbr), [sx, sy] = frame.toScreen(c.x, c.y);
        pulseRing(ctx, sx, sy, 34, win(t, 1.2 + i * 0.45, MOM_T - 0.05, 0.4, 0.3), t + i * 0.3);
      });
      lensLegend(ctx, W, H, legendOf(MOM), a);
      caption(ctx, W, H, {
        kicker: "Momentum",
        title: `New MSMEs up ${times(F.momentum)} in three years`,
        sub: F.risers.map((s) => `${s.name} ${times(s.mom)}`).join(" · "),
        source: "Udyam registrations FY2025-26 ÷ FY2022-23 · Ministry of MSME",
      }, a, clamp01((t - 0.4) / 0.6));
    },
  });

  // 3. Cities: punch into the district with the most MSMEs, which ends on the right third. ------------------------
  const big = F.biggest;
  const BIG_T = T_LENS - T_BIG;
  const bigEnd = VERT ? place(big, 60, 720) : { x: big.x - 60, y: big.y + 10, rpx: 60 };
  const DRIFT = -22; // km/s westward under the whole move, so the camera never parks before the pull-out
  const bigCam = (t) => { const c = camAt({ x: big.x + 260, y: big.y - 120, rpx: 26 }, bigEnd, smooth(t / BIG_T)); return { ...c, x: c.x + DRIFT * (t - BIG_T) }; };
  shot({
    id: "cities", t0: T_BIG, trans: "punch", t1: T_LENS,
    render: (t) => [{ view: { ...bigCam(t) } }],
    overlay(ctx, t, frame) {
      const a = win(t, 1.2, BIG_T - 0.05, 0.5, 0.4);
      const [sx, sy] = frame.toScreen(big.x, big.y);
      pulseRing(ctx, sx, sy, frame.cam.scale * stage.R * 1.5 * 2.2, a, t);
      caption(ctx, W, H, {
        kicker: "Cities",
        title: big.name,
        sub: `${int(big.udyam.total)} MSMEs on Udyam · the most of any district`,
        source: `Every banner counts a district's registered MSMEs · Ministry of MSME`,
      }, a, clamp01((t - 1.2) / 0.6));
    },
  });

  // 4. Lenses: pull out to the whole map as the first lens washes in, then two more while the camera drifts. -------
  const PHRASE = { women_owned: "women owners", registered: "formalisation", artisans: "crafts", wage: "wages", msme_density: "MSME density" };
  const LENSES = ["women_owned", "registered", "artisans"].map((id) => stage.lensById.get(id)).filter(Boolean);
  const nLens = data.lenses.lenses.length;
  const LENS_T = T_CRAFT - T_LENS, ZO = 1.0, LD = (LENS_T - ZO) / LENSES.length, LK = 0.4;
  const lensA = VERT ? place({ x: land.cx - 40, y: land.cy + 20 }, homeRpx * 1.0, 860) : { x: land.cx - 80, y: land.cy + 30, rpx: homeRpx * 1.02 };
  const lensB = VERT ? place({ x: land.cx + 40, y: land.cy }, homeRpx * 1.06, 860) : { x: land.cx + 90, y: land.cy + 10, rpx: homeRpx * 1.1 };
  const lensCam = (t) => {
    if (t >= ZO) return camAt(lensA, lensB, clamp01((t - ZO) / (LENS_T - ZO)));
    const c = camZoom(bigEnd, lensA, smooth(t / ZO));
    return { ...c, x: c.x + DRIFT * t * (1 - smooth(t / ZO)) };
  };
  const lensAt = (t) => {
    const u = Math.max(0, t - ZO);
    const i = Math.min(LENSES.length - 1, Math.floor(u / LD));
    const k = i < LENSES.length - 1 ? smooth((u - (i + 1) * LD + LK) / LK) : 0;
    return { i, k };
  };
  shot({
    id: "lenses", t0: T_LENS, trans: "cut", t1: T_CRAFT,
    cues: LENSES.map((l, i) => (i === 0 ? 0.1 : ZO + i * LD - LK / 2)),
    render(t) {
      const cam = lensCam(t);
      if (t < ZO) {
        return [
          { view: { ...cam } },
          { view: { ...cam, lens: LENSES[0].id, ...WIDE }, alpha: smooth((t - 0.1) / (ZO - 0.2)) },
        ];
      }
      const { i, k } = lensAt(t);
      const out = [{ view: { ...cam, lens: LENSES[i].id, ...WIDE } }];
      if (k > 0) out.push({ view: { ...cam, lens: LENSES[i + 1].id, ...WIDE }, alpha: k });
      return out;
    },
    overlay(ctx, t) {
      vignette(ctx, W, H, 0.5 * smooth(t / ZO));
      const { i, k } = lensAt(t);
      const whole = win(t, 0.55, LENS_T - 0.05, 0.4, 0.3);
      lensLegend(ctx, W, H, legendOf(LENSES[i]), whole, k > 0 ? legendOf(LENSES[i + 1]) : null, k);
      const cur = LENSES[k > 0.5 ? i + 1 : i];
      caption(ctx, W, H, {
        kicker: "Lenses",
        title: `${nLens} lenses`,
        sub: `Colour India by ${LENSES.map((l) => PHRASE[l.id] || l.name.toLowerCase()).join(", ")}, wages…`,
        source: `${cur.name}: ${srcName(cur.source)}`,
      }, whole, clamp01((t - 0.55) / 0.6));
    },
  });

  // 5. Clusters & crafts: dive into Tamil Nadu's Kongu belt, the densest patch of clusters, facility centres and GI
  // products, and bring them in one kind at a time. -----------------------------------------------------------------
  const items = data.resources.items;
  const anchor = stage.cityById.get("TN-coimbatore") || big;
  const near = items.filter((it) => Math.abs(it.x - anchor.x) < 330 && Math.abs(it.y - anchor.y) < 190);
  const mid = near.length ? { x: near.reduce((s, it) => s + it.x, 0) / near.length, y: near.reduce((s, it) => s + it.y, 0) / near.length } : anchor;
  const gi = n.gi, cl = n.clusters, cfc = n.cfc;
  const STAGES = [
    { at: 1.05, types: ["cluster"], chip: { icon: "r-cluster", label: `${int(cl.count)} SFURTI clusters`, sub: `Traditional industries · ${lakh(cl.artisans)} artisans across India` } },
    { at: 1.75, types: ["cfc"], chip: { icon: "r-cfc", label: `${int(cfc.count)} common facility centres`, sub: "MSE-CDP: shared machines for a cluster's firms" } },
    { at: 2.45, types: ["gi_craft", "gi_textile"], chip: { icon: "r-gi_textile", label: `${int(gi.kinds.craft + gi.kinds.textile)} GI crafts & handlooms`, sub: "Geographical Indications Registry, all of India" } },
    { at: 3.15, types: ["gi_food", "gi_manufactured"], chip: { icon: "r-gi_food", label: `${int(gi.kinds.food + gi.kinds.manufactured)} GI foods & goods`, sub: "Foods and made goods with a registered origin" } },
  ];
  const typesAt = (k) => new Set(STAGES.slice(0, k).flatMap((s) => s.types));
  const CRAFT_T = T_CITY - T_CRAFT, ZI = 1.0;
  // (vertical: the dense patch sits below the stack of chips)
  const tnA = VERT ? place({ x: mid.x - 20, y: mid.y + 10 }, 40, 1080) : { x: mid.x - 30, y: mid.y + 10, rpx: 40 };
  const tnB = VERT ? place({ x: mid.x + 10, y: mid.y - 10 }, 46, 1080) : { x: mid.x + 10, y: mid.y - 10, rpx: 46 };
  const lensV = { x: (lensB.x - lensA.x) / (LENS_T - ZO), y: (lensB.y - lensA.y) / (LENS_T - ZO) };
  const craftCam = (t) => {
    if (t >= ZI) return camAt(tnA, tnB, glide((t - ZI) / (CRAFT_T - ZI + 0.35)));
    const c = camZoom(lensB, tnA, smooth(t / ZI)), d = t * (1 - smooth(t / ZI));
    return { ...c, x: c.x + lensV.x * d, y: c.y + lensV.y * d };
  };
  shot({
    id: "improvements", t0: T_CRAFT, trans: "cut", t1: T_CITY,
    cues: STAGES.map((s) => s.at + 0.1),
    render(t) {
      const cam = craftCam(t);
      if (t < ZI) {
        return [
          { view: { ...cam } },
          { view: { ...cam, lens: LENSES[LENSES.length - 1].id, ...WIDE }, alpha: 1 - smooth((t - 0.15) / (ZI - 0.3)) },
        ];
      }
      let k = 0;
      while (k < STAGES.length && t >= STAGES[k].at + 0.45) k++;
      const view = (m) => ({ ...cam, resources: m > 0, resourceTypes: typesAt(m) });
      const out = [{ view: view(k) }];
      if (k < STAGES.length && t > STAGES[k].at) out.push({ view: view(k + 1), alpha: smooth((t - STAGES[k].at) / 0.45) });
      return out;
    },
    overlay(ctx, t) {
      vignette(ctx, W, H, 0.5 * (1 - smooth(t / (ZI * 0.8))));
      let y = VERT ? SAFE_V.top : 70;
      const cx0 = VERT ? SAFE_V.left : 80;
      for (const s of STAGES) {
        const a = win(t, s.at, CRAFT_T - 0.1, 0.4, 0.3);
        if (a > 0) chip(ctx, cx0 - (1 - smooth((t - s.at) / 0.4)) * 40, y, s.chip, a, { size: 0.9 });
        y += 86;
      }
    },
  });

  // 6. A city screen: fly north to Varanasi and open its City View. -----------------------------------------------
  const city = stage.cityById.get("UP-varanasi") || big;
  const cv = stage.cityView(city.id);
  const bb = cv.model.bbox;
  const panel = cityPanelFor(stage, city);
  const CITY_T = T_BOARD - T_CITY, FLY = 1.7, CITY_IN = 0.6;
  // frame: the city in the open map beside the panel (landscape: left of it; vertical: above it)
  const mapW = VERT ? F.css.w : (W - 820 - 56) / stage.dpr;
  const mapH = VERT ? (880 - SAFE_V.top) / stage.dpr : F.css.h;
  const fitRpx = Math.min((mapW * 0.8) / (bb.x1 - bb.x0), (mapH * (VERT ? 0.8 : 0.7)) / (bb.y1 - bb.y0)) * stage.R;
  const bbC = { x: (bb.x0 + bb.x1) / 2, y: (bb.y0 + bb.y1) / 2 };
  const cityCam = (rpx) => {
    if (VERT) return place(bbC, rpx, (SAFE_V.top + 880) / 2);
    const s = rpx / stage.R;
    return { x: bbC.x + (F.css.w / 2 - mapW / 2) / s, y: bbC.y + 10 / s, rpx };
  };
  const vA = cityCam(fitRpx * 0.95), vB = cityCam(fitRpx * 1.07);
  // the flight bows inland (west of the coast at mid-way), over the Deccan rather than the Bay of Bengal
  const inland = (c, k) => ({ ...c, x: c.x - 220 * Math.sin(Math.PI * k) });
  shot({
    id: "city", t0: T_CITY, trans: "cut", t1: T_BOARD,
    cues: [FLY - CITY_IN, 1.3],
    render(t) {
      const cam = t < FLY ? inland(camFly(craftCam(CRAFT_T), vA, smoother(t / FLY), 4), smoother(t / FLY)) : camAt(vA, vB, ((u) => 0.5 * u + 0.5 * u * u)(clamp01((t - FLY) / (CITY_T - FLY))));
      const on = smooth((t - (FLY - CITY_IN)) / CITY_IN);
      const cityAnimMs = Math.max(0, t - (FLY - CITY_IN)) * 1000;
      if (on >= 1) return [{ view: { ...cam, city: city.id, cityAnimMs } }];
      const all = typesAt(STAGES.length);
      const out = [{ view: { ...cam, resources: true, resourceTypes: all } }];
      const noNames = smooth(t / 0.35);
      if (noNames < 1) out.push({ view: { ...cam, labels: false, resources: true, resourceTypes: all }, alpha: noNames });
      else out[0].view.labels = false;
      const plain = smooth((t - 0.1) / 0.6);
      if (plain > 0) out.push({ view: { ...cam, labels: false }, alpha: plain });
      if (on > 0) out.push({ view: { ...cam, city: city.id, cityAnimMs }, alpha: on });
      return out;
    },
    overlay(ctx, t) {
      cityPanel(ctx, W, H, panel, win(t, 1.3, CITY_T + 0.3, 0.3, 0.4), clamp01((t - 1.3) / 0.7), t - 0.8);
    },
  });

  // 7. Leaderboard: punch out to the whole country; the five states with the most MSMEs light up in turn. ---------
  const BOARD_T = T_END - T_BOARD;
  const topIdx = new Set(F.top.map((s) => s.idx));
  const board = {
    title: "Most MSMEs on Udyam",
    rows: F.top.map((s) => ({ name: s.name, value: s.udyam.total, text: lakh(s.udyam.total), color: `rgb(${(stage.w.stateColor[s.idx] || [201, 164, 92]).map((v) => v | 0).join(",")})` })),
    source: "Udyam registrations to FY2025-26 · Ministry of MSME",
  };
  const mh = F.centreOf(F.top[0]?.abbr || "MH");
  // (vertical: the board is at the top, the country below it)
  const bA = VERT ? place(mh, 9, 1180) : { x: mh.x + 40, y: mh.y - 30, rpx: 9 };
  const endB = VERT ? place(landC, homeRpx * 0.9, 1170) : { x: land.cx, y: land.cy + 5, rpx: homeRpx * 0.98 };
  const boardCam = (t) => {
    const k = easeOutQ(t / (T_OUT - T_BOARD)), z = camZoom(bA, endB, k), l = camAt(bA, endB, k);
    return { x: (z.x + l.x) / 2, y: (z.y + l.y) / 2, rpx: z.rpx };
  };
  shot({
    id: "trade", t0: T_BOARD, trans: "punch", t1: T_END,
    render(t) {
      const cam = boardCam(t);
      // the MSME density lens under it, so the leading states glow in an MSME measure while the rest dim
      const v = { ...cam, lens: "msme_density", banners: false, resources: false };
      return [
        { view: v },
        { view: { ...v, highlight: { states: topIdx, dimOthers: true } }, alpha: smooth((t - 0.3) / 0.5) },
      ];
    },
    overlay(ctx, t) {
      leaderboard(ctx, W, H, board, win(t, 0.25, BOARD_T + 0.6, 0.4, 0.5), t - 0.25);
      if (VERT) return; // the board says it all in the tall frame (no room for a caption under the country)
      caption(ctx, W, H, {
        kicker: "Leaderboards",
        title: `${F.top[0].name}: ${lakh(F.top[0].udyam.total)} MSMEs`,
        sub: "Every state and district, ranked",
        source: "Udyam registrations FY2021-22 to FY2025-26 · Ministry of MSME",
      }, win(t, 0.45, BOARD_T - 0.05, 0.45, 0.3), clamp01((t - 0.45) / 0.6));
    },
  });

  // 8. End card: the camera keeps settling on the whole map as the card comes up. --------------------------------
  shot({
    id: "end", t0: T_END, trans: "cut", t1: T_OUT,
    render(t) {
      const cam = boardCam(BOARD_T + t);
      return [
        { view: { ...cam, lens: "momentum", ...WIDE }, alpha: 1 },
        { view: { ...cam, lens: "msme_density", banners: false, resources: false, highlight: { states: topIdx, dimOthers: true } }, alpha: 1 - smooth(t / 0.9) },
      ];
    },
    overlay(ctx, t) {
      darken(ctx, W, H, 0.55 * smooth(t / 0.5));
      vignette(ctx, W, H, 0.9 * smooth(t / 0.5));
      endCard(ctx, W, H, cfg, { facts: `${data.sources.length} public data sources · every number traceable`, fallback: cfg.cta },
        smooth((t - 0.1) / 0.5), clamp01((t - 0.15) / 0.6));
    },
  });

  const duration = T_OUT;
  return { shots, duration, fps: FPS, frames: Math.round(duration * FPS), fade: FADE, cfg, facts: F, panel, board };
}

/** Shots visible at absolute time T, each with its transition progress `alpha` (0..1 over the incoming shot's fade).
 * A shot stays on screen until the next one is fully in (whatever its own t1 says), and everything under a fully
 * opaque shot is dropped. Transitions (`trans` on the incoming shot): undefined = crossfade (FADE s); "dip" = through
 * dark (DIP s); "punch" = zoom-through cut (PUNCH s; main.js draws it); "cut" = none (the camera carries on). */
const DIP = 0.6, PUNCH = 0.4;
export const fadeOf = (sb, s) => s.fade ?? ({ dip: DIP, punch: PUNCH, cut: 0 }[s.trans] ?? sb.fade);
export function activeShots(sb, T) {
  const out = [];
  sb.shots.forEach((s, i) => {
    const next = sb.shots[i + 1];
    const end = next ? Math.max(s.t1, next.t0 + fadeOf(sb, next)) : s.t1;
    if (T < s.t0 || T >= end) return;
    const f = fadeOf(sb, s);
    const alpha = i === 0 || f <= 0 ? 1 : clamp01((T - s.t0) / f);
    out.push({ shot: s, alpha: s.trans ? alpha : smooth(alpha), sec: T - s.t0 });
  });
  let k = out.length - 1;
  while (k > 0 && out[k].alpha < 1) k--;
  return out.slice(k);
}
