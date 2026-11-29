// Tile improvements: roads and railroads, drawn in code as strategy-map art (India × MSME: base-map texture only;
// upstream's ports, airports and freight trade routes are not part of this fork).
//
// Everything here is drawn into the CACHED static map (see ext/layers/, which registers the layers), never per frame:
//   * Roads and rail come from infrastructure.json as links between neighbouring hex centres. prepareNetwork() turns
//     them into Path2D pieces once (bucketed into ~300 km tiles so a draw only strokes what is on screen). Inside a hex
//     a road with exactly two links of its class is a smooth quadratic curve through the centre, so a run of links
//     reads as one winding road rather than a zigzag; junctions and dead ends are straight spokes. Rail sharing a link
//     with a road is shifted to one side so the two read as parallel lines.
//
// Exports
//   prepareNetwork(w, infra) → net                     once per data load
//   drawRoads(ctx, net, vp, o) / drawRail(ctx, net, vp, o)   world transform (km), o = the static-layer options
//   ROAD_MIN_RPX, MAJOR_MIN_RPX, RAIL2_MIN_RPX           zoom thresholds (hex radius in css px)
import { bucketPx, deviceScale, getSprite, drawSprite } from "./sprites.js";

const H = Math.sqrt(3) / 2; // edge-midpoint distance in hex radii
const TILE_KM = 300;
const DIR_COS = [0, 1, 2, 3, 4, 5].map((d) => Math.cos((d * Math.PI) / 3));
const DIR_SIN = [0, 1, 2, 3, 4, 5].map((d) => Math.sin((d * Math.PI) / 3));

export const ROAD_MIN_RPX = 10; // Interstates and main-line rail from the region view ("mid") in
export const MAJOR_MIN_RPX = 18; // major highways and secondary rail once hexes are big enough to read them
export const RAIL2_MIN_RPX = 18;
const DETAIL_RPX = 30; // cobbles, centre dashes, sleepers

// --- network geometry ----------------------------------------------------------------------------------------------

/** Direction 0..5 from cell a to its neighbour b, or -1. */
function dirTo(grid, a, b) {
  for (let d = 0; d < 6; d++) if (grid.neighbour(a, d) === b) return d;
  return -1;
}

/**
 * Build Path2D pieces for a list of links ([a, b, cls, ...]).
 * classes: the class values in drawing order; each tile gets one Path2D per class.
 * offsetOf(a, b) → km to shift the link sideways (0 = on the centre line). The shift goes to one fixed physical side
 * of the line (below it, leaning right), so it is the same seen from either end and a run of links never swaps sides.
 */
function buildPieces(w, links, classes, offsetOf = null) {
  const { grid } = w;
  const R = grid.R;
  const byCell = new Map(); // cell → [{d, cls, vx, vy}]
  const add = (i, d, cls, vx, vy) => {
    let l = byCell.get(i);
    if (!l) byCell.set(i, (l = []));
    l.push({ d, cls, vx, vy });
  };
  for (const [a, b, cls] of links) {
    const d = dirTo(grid, a, b);
    if (d < 0) continue;
    const off = offsetOf ? offsetOf(a, b) : 0;
    let px = -DIR_SIN[d], py = DIR_COS[d];
    if (py + 0.3 * px < 0) { px = -px; py = -py; }
    add(a, d, cls, off * px, off * py);
    add(b, (d + 3) % 6, cls, off * px, off * py);
  }
  const tiles = new Map(); // "tx,ty" → {x0, y0, x1, y1, paths: {cls: Path2D}}
  for (const [i, list] of byCell) {
    const cx = grid.cx(i), cy = grid.cy(i);
    const key = `${Math.floor(cx / TILE_KM)},${Math.floor(cy / TILE_KM)}`;
    let t = tiles.get(key);
    if (!t) tiles.set(key, (t = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity, paths: {} }));
    t.x0 = Math.min(t.x0, cx - R); t.y0 = Math.min(t.y0, cy - R);
    t.x1 = Math.max(t.x1, cx + R); t.y1 = Math.max(t.y1, cy + R);
    for (const cls of classes) {
      const mine = list.filter((p) => p.cls === cls);
      if (!mine.length) continue;
      const p = t.paths[cls] || (t.paths[cls] = new Path2D());
      // end of a piece: the shared edge midpoint (+ the link's sideways shift); hub: the centre + the mean shift
      const ends = mine.map((q) => [cx + R * H * DIR_COS[q.d] + q.vx, cy + R * H * DIR_SIN[q.d] + q.vy]);
      let hx = 0, hy = 0;
      for (const q of mine) { hx += q.vx; hy += q.vy; }
      hx = cx + hx / mine.length; hy = cy + hy / mine.length;
      if (mine.length === 2) {
        // a through road: one smooth curve, tangent to both links where it crosses the hex edges
        p.moveTo(ends[0][0], ends[0][1]);
        p.quadraticCurveTo(hx, hy, ends[1][0], ends[1][1]);
      } else {
        for (const e of ends) { p.moveTo(hx, hy); p.lineTo(e[0], e[1]); }
      }
    }
  }
  return [...tiles.values()];
}

/**
 * infrastructure.json → {roads: tiles, rail: tiles, roadLinks: Set, counts}.
 * Road classes: 0 expressway / major highway, 1 highway. Rail tiers: 0 main, 1 secondary.
 */
export function prepareNetwork(w, infra) {
  const roads = Array.isArray(infra?.roads) ? infra.roads : [];
  const rail = Array.isArray(infra?.rail) ? infra.rail : [];
  const roadLinks = new Map(); // "a,b" → class
  for (const [a, b, cls] of roads) roadLinks.set(a < b ? `${a},${b}` : `${b},${a}`, cls);
  const R = w.grid.R;
  // Rail on a road link runs alongside it (a fifth of a hex to the side); elsewhere on the centre line.
  const railOff = (a, b) => (roadLinks.has(a < b ? `${a},${b}` : `${b},${a}`) ? 0.2 * R : 0);
  return {
    roads: buildPieces(w, roads, [1, 0]),
    rail: buildPieces(w, rail, [1, 0], railOff),
    roadLinks,
    counts: { roads: roads.length, rail: rail.length },
  };
}

function visibleTiles(tiles, vp, pad) {
  const out = [];
  for (const t of tiles) {
    if (t.x1 < vp.x0 - pad || t.x0 > vp.x1 + pad || t.y1 < vp.y0 - pad || t.y0 > vp.y1 + pad) continue;
    out.push(t);
  }
  return out;
}

function strokeAll(ctx, tiles, cls) {
  for (const t of tiles) if (t.paths[cls]) ctx.stroke(t.paths[cls]);
}

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/** Road widths in css px at a zoom (exported for the legend / gallery). */
export function roadWidths(Rpx) {
  return { inter: clamp(Rpx * 0.095, 1.7, 9), major: clamp(Rpx * 0.06, 1.1, 5.5) };
}

/** Paved Interstates (stone kerbs, pale paving, cobble joints when close) and dirt-track major highways. */
export function drawRoads(ctx, net, vp, o) {
  if (!net || o.Rpx < ROAD_MIN_RPX) return;
  const s = vp.s, Rpx = o.Rpx;
  const tiles = visibleTiles(net.roads, vp, 2 * (o.Rpx / s));
  if (!tiles.length) return;
  const { inter, major } = roadWidths(Rpx);
  const fade = clamp((Rpx - ROAD_MIN_RPX) / 4, 0.55, 1); // softer while just switched on
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const a0 = ctx.globalAlpha;
  ctx.globalAlpha = a0 * fade;
  // Major highways: a packed-earth track with a darker rut edge.
  if (Rpx >= MAJOR_MIN_RPX) {
    ctx.strokeStyle = "rgba(74,56,34,.55)";
    ctx.lineWidth = (major + 1.4) / s;
    strokeAll(ctx, tiles, 1);
    ctx.strokeStyle = "#c9ab78";
    ctx.lineWidth = major / s;
    strokeAll(ctx, tiles, 1);
    if (Rpx >= DETAIL_RPX) {
      ctx.strokeStyle = "rgba(120,92,56,.45)";
      ctx.lineWidth = Math.max(0.6, major * 0.18) / s;
      ctx.setLineDash([major * 0.9 / s, major * 1.6 / s]);
      strokeAll(ctx, tiles, 1);
      ctx.setLineDash([]);
    }
  }
  // Interstates: dark stone kerb, pale paving, then (close) a cobble rhythm and a faint crown line.
  ctx.strokeStyle = "rgba(52,40,26,.8)";
  ctx.lineWidth = (inter + 2.2) / s;
  strokeAll(ctx, tiles, 0);
  ctx.strokeStyle = "#a98f63";
  ctx.lineWidth = (inter + 0.8) / s;
  strokeAll(ctx, tiles, 0);
  ctx.strokeStyle = "#e6d6ad";
  ctx.lineWidth = inter / s;
  strokeAll(ctx, tiles, 0);
  if (Rpx >= DETAIL_RPX) {
    ctx.lineCap = "butt";
    ctx.strokeStyle = "rgba(138,112,72,.5)";
    ctx.lineWidth = inter * 0.92 / s;
    ctx.setLineDash([0.7 / s, inter * 0.75 / s]);
    strokeAll(ctx, tiles, 0);
    ctx.setLineDash([]);
    ctx.lineCap = "round";
    ctx.strokeStyle = "rgba(255,250,232,.55)";
    ctx.lineWidth = Math.max(0.6, inter * 0.16) / s;
    strokeAll(ctx, tiles, 0);
  }
  ctx.globalAlpha = a0;
}

/** Railroads: a ballast bed, sleepers (near), a steel line with a bright edge. Secondary lines thinner, nearer. */
export function drawRail(ctx, net, vp, o) {
  if (!net || o.Rpx < ROAD_MIN_RPX) return;
  const s = vp.s, Rpx = o.Rpx;
  const tiles = visibleTiles(net.rail, vp, 2 * (Rpx / s));
  if (!tiles.length) return;
  const fade = clamp((Rpx - ROAD_MIN_RPX) / 4, 0.55, 1);
  const a0 = ctx.globalAlpha;
  ctx.globalAlpha = a0 * fade;
  ctx.lineJoin = "round";
  const tiers = Rpx >= RAIL2_MIN_RPX ? [1, 0] : [0];
  for (const tier of tiers) {
    const k = tier === 0 ? 1 : 0.72;
    const tie = clamp(Rpx * 0.11, 2.6, 9) * k; // sleeper length (css px)
    const steel = clamp(Rpx * 0.022, 0.9, 2.4) * k;
    // ballast bed: a pale casing, so the line reads on dark forest as well as on pale plains
    ctx.lineCap = "round";
    ctx.strokeStyle = Rpx >= 16 ? "rgba(168,154,132,.55)" : "rgba(226,214,190,.5)";
    ctx.lineWidth = (Rpx >= 16 ? tie + 1 : steel + 2.6) / s;
    strokeAll(ctx, tiles, tier);
    if (Rpx >= 16) {
      // sleepers: a dashed line as wide as a sleeper is long
      ctx.lineCap = "butt";
      ctx.strokeStyle = tier === 0 ? "#4a3424" : "rgba(74,52,36,.85)";
      ctx.lineWidth = tie / s;
      const gap = clamp(Rpx * 0.06, 2.2, 6);
      ctx.setLineDash([Math.max(0.9, gap * 0.45) / s, gap / s]);
      strokeAll(ctx, tiles, tier);
      ctx.setLineDash([]);
    }
    ctx.lineCap = "round";
    ctx.strokeStyle = "#2a2522";
    ctx.lineWidth = (steel + (Rpx >= 16 ? 0 : 0.5)) / s;
    strokeAll(ctx, tiles, tier);
    if (Rpx >= DETAIL_RPX) {
      ctx.strokeStyle = "rgba(210,214,222,.7)";
      ctx.lineWidth = Math.max(0.5, steel * 0.35) / s;
      strokeAll(ctx, tiles, tier);
    }
  }
  ctx.globalAlpha = a0;
}

// --- shared sprite helpers -------------------------------------------------------------------------------------------

/** Stamp a sprite of an art box (art units: 1 = half the glyph's size) at (x, y), sizeU user units across. */
function stamp(ctx, key, x, y, size, box, paint) {
  const k = size / 2; // user units per art unit
  const upx = bucketPx(deviceScale(ctx) * k, { min: 3, max: 200 });
  const spr = getSprite(key, upx, box, paint);
  drawSprite(ctx, spr, x, y, k);
}

const BOX = { x0: -1.25, y0: -1.25, x1: 1.25, y1: 1.25 };

function shadow(g, y = 0.78, rx = 0.9, ry = 0.22, a = 0.32) {
  g.fillStyle = `rgba(20,14,6,${a})`;
  g.beginPath();
  g.ellipse(0, y, rx, ry, 0, 0, Math.PI * 2);
  g.fill();
}

function inkStroke(g, upx, wPx = 1.1, col = "rgba(28,20,10,.9)") {
  g.lineWidth = wPx / upx;
  g.strokeStyle = col;
  g.stroke();
}
