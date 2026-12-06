// Short vertical Reels (1080×1920, 15–20 s) for the launch calendar: one region or theme a day. Each opens on its
// hook number (on screen from the first frame, as a feed shows it), flies to the places it names and ends on the
// site's address. Same stage, overlays and score engine as the trailer.
//
// Every number is read from web/data at render time. A claim the data must back ("the most of any state", "the
// highest of the big states") is checked when the reel is built, and a reel whose claim no longer holds refuses to
// build instead of rendering a wrong caption.
//
//   trailer.html?reel=<id> renders one; REELS lists them in posting order.
import {
  camFly, smoother, gatherFacts, revealGroups, momentumOf, int, lakh, crore, times, cityPanelFor, W, H, FPS,
} from "./storyboard.js";
import {
  hookCard, topShade, endCard, caption, chip, lensLegend, cityPanel, leaderboard, pulseRing, revealDark, vignette,
  darken, win, smooth, lerp, clamp01, SAFE_V,
} from "./overlays.js";

const URL_TEXT = "saarthios.com/msme-india-map";
const BIG_STATE = 1e7; // "the big states": more than 1 crore people (Census 2011)
const pct = (v) => `${(v * 100).toFixed(1)}%`;
const num = (v) => (v >= 1e5 ? lakh(v) : int(v));
const ORD = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"];
const SRC = {
  mom: "New Udyam registrations, FY2025-26 ÷ FY2022-23 · Ministry of MSME",
  years: "Udyam registrations by year · Ministry of MSME",
  total: "Udyam registrations FY2021-22 to FY2025-26 · Ministry of MSME",
  owners: "NSO, ASUSE 2025 · share of sole-proprietor establishments",
  reg: "NSO, ASUSE 2025 · registered under any act (Udyam, GST, shops act…)",
  est: "NSO, ASUSE 2025 · unincorporated non-farm establishments",
  gi: "Geographical Indications Registry (IP India)",
};

function need(ok, msg) {
  if (!ok) throw new Error(`reel: ${msg}`);
}

// Where the map's subject sits in the tall frame (output px), by what shares the frame with it.
const REG = {
  caption: { x0: 40, x1: W - 40, y0: 290, y1: 1170 }, // above a caption
  hook: { x0: 30, x1: W - 30, y0: 760, y1: 1610 }, // under the hook text
  board: { x0: 40, x1: W - 40, y0: 860, y1: 1600 }, // under a leaderboard
  legend: { x0: 40, x1: W - 40, y0: 480, y1: 1180 }, // between the lens legend and a caption
  city: { x0: 40, x1: W - 40, y0: SAFE_V.top, y1: 880 }, // above the City View panel
  end: { x0: 30, x1: W - 30, y0: 300, y1: 1700 }, // behind the end card
};

/** The helpers every reel is written with: the data, places, cameras and map looks. */
function kit(stage) {
  const F = gatherFacts(stage);
  const { data, w } = stage, g = w.grid, R = stage.R, dpr = stage.dpr;
  const n = F.n;
  const byAbbr = new Map(F.states.map((s) => [s.abbr, s]));
  const S = (a) => {
    const s = byAbbr.get(a);
    need(s, `no state ${a}`);
    return s;
  };
  const C = (id) => {
    const c = stage.cityById.get(id);
    need(c, `no district ${id}`);
    return c;
  };
  const name = (c) => c.name.replace(/ \(R\)$/, " Rural").replace(/ \(U\)$/, " Urban");
  const years = (o) => {
    const y = o.udyam_years || {};
    need(y["2022-23"] != null && y["2025-26"] != null, `no yearly registrations for ${o.name}`);
    return { y23: y["2022-23"], y26: y["2025-26"] };
  };
  /** States ranked by fn (highest first), leaving out those without a value; opts.big keeps only the big states. */
  const rank = (fn, { big = false } = {}) => F.states.filter((s) => fn(s) != null && (!big || s.population > BIG_STATE)).sort((a, b) => fn(b) - fn(a));
  const owned = (s) => s.asuse?.female_owned ?? null;
  const reg = (s) => s.asuse?.registered ?? null;
  const est = (s) => s.asuse?.establishments ?? null;
  const total = (s) => s.udyam?.total ?? null;
  const gi = (s) => s.gi?.count ?? null;

  // cameras: an anchor is {pt (world km), rpx, sx, sy}: pt drawn at output pixel (sx, sy) at hex radius rpx
  const camOf = (a, z = 1) => {
    const rpx = a.rpx * z, k = (rpx / R) * dpr;
    return { x: a.pt.x + (W / 2 - a.sx) / k, y: a.pt.y + (H / 2 - a.sy) / k, rpx };
  };
  const at = (pt, rpx, rg) => ({ pt: { x: pt.x, y: pt.y }, rpx, sx: (rg.x0 + rg.x1) / 2, sy: (rg.y0 + rg.y1) / 2 });
  const fitBox = (b, rg, { max = 22, pad = 0.9 } = {}) => {
    const k = Math.min(((rg.x1 - rg.x0) * pad) / (b.x1 - b.x0), ((rg.y1 - rg.y0) * pad) / (b.y1 - b.y0)); // output px per km
    return at({ x: (b.x0 + b.x1) / 2, y: (b.y0 + b.y1) / 2 }, Math.min(max, (k / dpr) * R), rg);
  };
  const cellsBox = (test) => {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < g.size; i++) {
      if (!test(i)) continue;
      const x = g.cx(i), y = g.cy(i);
      x0 = Math.min(x0, x - g.R); x1 = Math.max(x1, x + g.R); y0 = Math.min(y0, y - g.R); y1 = Math.max(y1, y + g.R);
    }
    need(x0 < x1, "empty box");
    return { x0, y0, x1, y1 };
  };
  const india = (rg) => fitBox(cellsBox((i) => w.raw.owner[i] >= 0), rg, { pad: 0.97 });
  const states = (abbrs, rg, o) => {
    const ks = new Set(abbrs.map((a) => S(a).idx));
    return fitBox(cellsBox((i) => ks.has(w.raw.owner[i])), rg, o);
  };
  const around = (c, rg, rpx = 20) => at(c, rpx, rg);

  // looks: what the map shows. Highlight objects are made once (the renderer caches their geometry per object).
  const hl = ({ states: ab = [], cities = [], dim = true } = {}) => ({
    key: `${ab.join(",")}/${cities.join(",")}/${dim}`,
    obj: { states: new Set(ab.map((a) => S(a).idx)), cities: new Set(cities), dimOthers: dim },
  });
  const look = ({ lens = null, banners = true, labels = true, resources = false, types = null, hl: h = null, city = null } = {}) => ({
    key: [lens, banners, labels, resources, types ? [...types].join(",") : "", h?.key || "", city || ""].join("|"),
    view: { lens, banners, labels, resources, resourceTypes: types ? new Set(types) : undefined, highlight: h?.obj || null, city },
  });
  const wide = (lens, h = null) => look({ lens, banners: false, labels: false, hl: h });
  const legendOf = (id) => {
    const l = stage.lensById.get(id);
    need(l, `no lens ${id}`);
    return { name: l.name, unit: l.unit, icon: l.icon, emoji: l.emoji, ramp: l.ramp, lo: stage.formatLensTick(l, 0, 0), hi: stage.formatLensTick(l, 1, 4) };
  };
  const stateColor = (s) => `rgb(${(w.stateColor[s.idx] || [201, 164, 92]).map((v) => v | 0).join(",")})`;
  return { stage, data, F, n, S, C, name, years, rank, owned, reg, est, total, gi, camOf, at, india, states, around, hl, look, wide, legendOf, stateColor, R, dpr };
}

// --- shots --------------------------------------------------------------------------------------------------------
// A spec: {kind, dur, anchor (where the camera settles), look, fly (s spent flying in from the last shot's camera),
// push (slow zoom while it holds), overlay(ctx, u, frame, s), cues (local s: chimes in the score)}.

/** A darker floor under a caption, so the district banners on the map below never show through its text. */
function captionFloor(ctx, a) {
  if (a <= 0) return;
  const y0 = 1020, y1 = 1260, k = 0.8 * a;
  const g = ctx.createLinearGradient(0, y0, 0, y1);
  g.addColorStop(0, "rgba(5,9,15,0)");
  g.addColorStop(1, `rgba(5,9,15,${k})`);
  ctx.fillStyle = g;
  ctx.fillRect(0, y0, W, y1 - y0);
  ctx.fillStyle = `rgba(5,9,15,${k})`;
  ctx.fillRect(0, y1, W, H - y1);
}

/** The opening: the hook over the whole country (or a region), the map lifting out of the dark. */
function hook(K, { lens, kicker, big, line, anchor = K.india(REG.hook), look = K.wide(lens), dur = 3.0, bigPx }) {
  const glow = lens ? revealGroups(K.stage, lens) : null;
  return {
    kind: "hook", dur, anchor, look, push: 1.05, cues: [0.3],
    overlay(ctx, u, frame) {
      if (glow) revealDark(ctx, frame, glow, clamp01((u + 0.35) / 1.8));
      vignette(ctx, W, H, 0.6);
      topShade(ctx, W, 1000, 0.85 * (1 - smooth((u - dur + 0.5) / 0.5)));
      hookCard(ctx, W, H, { kicker, big, line, bigPx }, win(u, -1, dur - 0.02, 0, 0.4), clamp01((u + 0.6) / 0.9));
    },
  };
}

/** A place and its number: the camera flies there, a ring marks the district, the caption names the number. */
function beat(K, { anchor, look, cap, ring = [], dur = 3.8, fly = 1.1, push = 1.06 }) {
  const rings = [].concat(ring).filter(Boolean);
  return {
    kind: "beat", dur, fly, anchor, look, push, cues: [fly + 0.1],
    overlay(ctx, u, frame) {
      rings.forEach((c, i) => {
        const [sx, sy] = frame.toScreen(c.x, c.y), a = win(u, fly - 0.1 + i * 0.25, dur + 0.2, 0.3, 0.3);
        if (a <= 0) return;
        // a steady ring (so the district reads in any frame) with the pulse around it
        ctx.save();
        ctx.globalAlpha = a;
        ctx.beginPath();
        ctx.arc(sx, sy, 58, 0, Math.PI * 2);
        ctx.lineWidth = 7;
        ctx.strokeStyle = "rgba(20,14,4,.75)";
        ctx.stroke();
        ctx.lineWidth = 3.5;
        ctx.strokeStyle = "#ecd08e";
        ctx.shadowColor = "rgba(255,210,120,.9)";
        ctx.shadowBlur = 14;
        ctx.stroke();
        ctx.restore();
        pulseRing(ctx, sx, sy, 62, a, u + i * 0.3);
      });
      const ca = win(u, fly + 0.05, dur + 0.2, 0.35, 0.3);
      captionFloor(ctx, ca);
      caption(ctx, W, H, cap, ca, clamp01((u - fly - 0.05) / 0.6));
    },
  };
}

/** A ranking: the board at the top, the places it ranks lit on the map below. */
function board(K, { anchor, look, B, dur = 4.6, fly = 1.0 }) {
  const t0 = fly * 0.5;
  return {
    kind: "board", dur, fly, anchor, look, push: 1.04,
    cues: B.rows.map((r, i) => t0 + 0.2 + i * 0.22),
    overlay(ctx, u) {
      leaderboard(ctx, W, H, B, win(u, t0, dur + 0.2, 0.4, 0.3), u - t0);
    },
  };
}

/** A big number card over the map (the guess-the-state clues and the countdown). */
function card(K, { anchor, look, kicker, big, line, dur = 3.2, fly = 0.9, bigPx, shade = 0.8, tick = 0 }) {
  // tick > 0: `big` is a list shown one item every `tick` s (the countdown), each popping in
  const at = (u) => (tick ? Math.min(big.length - 1, Math.floor(u / tick)) : 0);
  return {
    kind: "card", dur, fly, anchor, look, push: 1.03,
    cues: tick ? big.map((_, i) => i * tick + 0.05) : [0.15],
    overlay(ctx, u) {
      vignette(ctx, W, H, 0.5);
      topShade(ctx, W, 1000, shade);
      const k = tick ? clamp01((u - at(u) * tick) / 0.35) : clamp01(u / 0.7);
      hookCard(ctx, W, H, { kicker, big: tick ? big[at(u)] : big, line, bigPx }, win(u, 0, dur + 0.05, 0.3, 0.25), k);
    },
  };
}

/** A district's City View with its panel (the GI products, the stats). */
function cityShot(K, { id, dur = 4.4, fly = 1.5 }) {
  const city = K.C(id);
  const cv = K.stage.cityView(city.id);
  const bb = cv.model.bbox;
  const panel = cityPanelFor(K.stage, city, { clusters: 0 });
  const anchor = (() => {
    const rg = REG.city;
    const k = Math.min(((rg.x1 - rg.x0) * 0.8) / (bb.x1 - bb.x0), ((rg.y1 - rg.y0) * 0.8) / (bb.y1 - bb.y0));
    return K.at({ x: (bb.x0 + bb.x1) / 2, y: (bb.y0 + bb.y1) / 2 }, (k / K.dpr) * K.R, rg);
  })();
  const open = fly - 0.5; // the City View starts drawing its borders just before the camera lands
  return {
    kind: "city", dur, fly, anchor, push: 1.07, cues: [open, fly + 0.2],
    look: K.look({ city: city.id }),
    viewAt: (u) => ({ cityAnimMs: Math.max(0, u - open) * 1000 }),
    blendAt: open, blendLen: 0.6,
    overlay(ctx, u) {
      cityPanel(ctx, W, H, panel, win(u, fly, dur + 0.3, 0.3, 0.3), clamp01((u - fly) / 0.7), u - fly + 0.5);
    },
  };
}

/** Lenses one after another on the whole map, the legend changing with them. */
function montage(K, { ids, cap, per = 0.85, fly = 1.0, anchor = K.india(REG.legend) }) {
  const L = ids.map((id) => ({ id, legend: K.legendOf(id), look: K.wide(id) }));
  const dur = fly + per * L.length + 0.4, X = 0.35; // X: crossfade between lenses
  const at = (u) => {
    const v = Math.max(0, u - fly);
    const i = Math.min(L.length - 1, Math.floor(v / per));
    const k = i < L.length - 1 ? smooth((v - (i + 1) * per + X) / X) : 0;
    return { i, k };
  };
  return {
    kind: "montage", dur, fly, anchor, push: 1.04, look: L[0].look,
    cues: L.map((_, i) => fly + i * per),
    layers(u, cam, base) {
      if (u < fly) return base;
      const { i, k } = at(u);
      const out = [{ view: { ...cam, ...L[i].look.view } }];
      if (k > 0) out.push({ view: { ...cam, ...L[i + 1].look.view }, alpha: k });
      return out;
    },
    overlay(ctx, u) {
      const { i, k } = at(u);
      const a = win(u, fly * 0.6, dur + 0.2, 0.35, 0.3);
      lensLegend(ctx, W, H, L[i].legend, a, k > 0 ? L[i + 1].legend : null, k);
      captionFloor(ctx, a);
      caption(ctx, W, H, cap, a, clamp01((u - fly * 0.6) / 0.6));
    },
  };
}

/** Clusters, facility centres and GI products coming onto the map one kind at a time, with a chip for each. */
function resourcesShot(K, { center, rpx = 40, stages, fly = 1.1, gap = 0.7 }) {
  const anchor = K.at(center, rpx, { x0: 40, x1: W - 40, y0: 700, y1: 1460 });
  const st = stages.map((s, i) => ({ ...s, at: fly + 0.1 + i * gap }));
  const dur = st[st.length - 1].at + 2.0;
  const typesAt = (m) => st.slice(0, m).flatMap((s) => s.types);
  const view = (m) => K.look({ resources: m > 0, types: m > 0 ? typesAt(m) : null }).view;
  return {
    kind: "resources", dur, fly, anchor, push: 1.08, look: K.look({}),
    cues: st.map((s) => s.at + 0.1),
    layers(u, cam, base) {
      if (u < fly) return base;
      let m = 0;
      while (m < st.length && u >= st[m].at + 0.45) m++;
      const out = [{ view: { ...cam, ...view(m) } }];
      if (m < st.length && u > st[m].at) out.push({ view: { ...cam, ...view(m + 1) }, alpha: smooth((u - st[m].at) / 0.45) });
      return out;
    },
    overlay(ctx, u) {
      let y = SAFE_V.top;
      for (const s of st) {
        const a = win(u, s.at, dur + 0.2, 0.4, 0.3);
        if (a > 0) chip(ctx, SAFE_V.left - (1 - smooth((u - s.at) / 0.4)) * 40, y, s.chip, a, { size: 0.9 });
        y += 86;
      }
    },
  };
}

/** The end card: back out to the whole country, the address and who made it. */
function end(K, { line, lens = "momentum", dur = 3.4, fly = 1.0 }) {
  const facts = `Free · open source · ${K.data.sources.length} public data sources`;
  return {
    kind: "end", dur, fly, anchor: K.india(REG.end), look: K.wide(lens), push: 1.03, cues: [0.2],
    overlay(ctx, u) {
      darken(ctx, W, H, 0.6 * smooth((u - 0.1) / 0.6));
      vignette(ctx, W, H, 0.9 * smooth(u / 0.6));
      endCard(ctx, W, H, { title: "India × MSME", subtitle: line, url: URL_TEXT }, { facts, by: "Made in India by SaarthiOS" },
        smooth((u - 0.25) / 0.5), clamp01((u - 0.3) / 0.7));
    },
  };
}

// --- the reels ------------------------------------------------------------------------------------------------------
// Each returns its shot specs. The districts and states a reel visits are editorial choices (the playbook's hooks);
// the numbers on screen are not.

const momCap = (K, place, c, kicker) => {
  const { y23, y26 } = K.years(c);
  return {
    kicker,
    title: `${place}: ${times(momentumOf(c))}`,
    sub: `${num(y23)} new MSMEs in FY2022-23 → ${num(y26)} in FY2025-26`,
    source: SRC.mom,
  };
};

export const REELS = [
  {
    id: "northeast", day: "T+1", date: "Wed 9 Dec", title: "The Northeast surge",
    build(K) {
      const NE = ["AR", "AS", "MN", "ML", "MZ", "NL", "SK", "TR"];
      const fast = K.rank((s) => s.mom).slice(0, 5);
      const top = fast[0];
      need(NE.includes(top.abbr), "the fastest-growing state is no longer in the Northeast");
      const inNE = fast.filter((s) => NE.includes(s.abbr)).length;
      need(inNE >= 3, "fewer than 3 of the 5 fastest-growing states are in the Northeast");
      const as = K.S("AS"), dh = K.C("AS-dhubri");
      const { y23, y26 } = K.years(top);
      return [
        hook(K, { lens: "momentum", kicker: "The Northeast surge", big: times(top.mom), line: `${top.name}: new MSMEs in three years, the fastest growth of any state` }),
        beat(K, {
          anchor: K.states([top.abbr], REG.caption, { max: 20 }), look: K.look({ lens: "momentum", hl: K.hl({ states: [top.abbr] }) }),
          cap: { kicker: top.name, title: `${num(y23)} → ${num(y26)}`, sub: "new MSMEs a year, FY2022-23 to FY2025-26", source: SRC.years },
        }),
        board(K, {
          anchor: K.states(fast.map((s) => s.abbr), REG.board), look: K.look({ lens: "momentum", banners: false, hl: K.hl({ states: fast.map((s) => s.abbr) }) }),
          B: {
            title: "Fastest-growing states", note: `${inNE} of the top 5 are in the Northeast`, source: SRC.mom,
            rows: fast.map((s) => ({ name: s.name, value: s.mom, text: times(s.mom), color: K.stateColor(s) })),
          },
        }),
        beat(K, {
          anchor: K.around(dh, REG.caption, 20), look: K.look({ lens: "momentum", hl: K.hl({ states: ["AS"], dim: false }) }), ring: dh,
          cap: momCap(K, "Dhubri", dh, `${as.name} · ${times(as.mom)} statewide`),
        }),
        end(K, { line: "How fast is your district growing?" }),
      ];
    },
  },
  {
    id: "uttar-pradesh", day: "T+2", date: "Thu 10 Dec", title: "Uttar Pradesh",
    build(K) {
      const up = K.S("UP");
      const byTotal = K.rank(K.total), r = byTotal.indexOf(up) + 1;
      need(r >= 1 && r <= 3, "Uttar Pradesh is no longer in the top 3 by MSMEs");
      const byGi = K.rank(K.gi);
      need(byGi[0] === up, "Uttar Pradesh no longer has the most GI products");
      const mau = K.C("UP-mau"), { y23, y26 } = K.years(up);
      const giTypes = ["gi_craft", "gi_textile", "gi_food", "gi_manufactured"];
      return [
        hook(K, {
          lens: "msme_density", kicker: "Uttar Pradesh", big: lakh(up.udyam.total),
          line: r === 1 ? "MSMEs on Udyam, the most of any state" : `MSMEs on Udyam, ${ORD[r]} only to ${byTotal[0].name}`,
          anchor: K.states(["UP"], REG.hook, { max: 14 }), look: K.wide("msme_density", K.hl({ states: ["UP"] })),
        }),
        beat(K, {
          anchor: K.states(["UP"], REG.caption, { max: 16 }), look: K.look({ lens: "momentum", banners: false, hl: K.hl({ states: ["UP"] }) }),
          cap: { kicker: "Uttar Pradesh", title: `New MSMEs up ${times(up.mom)}`, sub: `${lakh(y23)} in FY2022-23 → ${lakh(y26)} in FY2025-26`, source: SRC.mom },
        }),
        beat(K, {
          anchor: K.around(mau, REG.caption, 20), look: K.look({ lens: "momentum", hl: K.hl({ states: ["UP"], dim: false }) }), ring: mau,
          cap: momCap(K, "Mau", mau, "Uttar Pradesh"),
        }),
        beat(K, {
          anchor: K.around(K.C("UP-varanasi"), REG.caption, 26), look: K.look({ resources: true, types: giTypes, hl: K.hl({ states: ["UP"], dim: false }) }),
          cap: { kicker: "Crafts", title: `${up.gi.count} GI products`, sub: `the most of any state; ${byGi[1].name} has ${byGi[1].gi.count}`, source: SRC.gi },
        }),
        cityShot(K, { id: "UP-varanasi" }),
        end(K, { line: "Find what your district makes" }),
      ];
    },
  },
  {
    id: "how-we-built-it", day: "T+3", date: "Fri 11 Dec", title: "How we built it",
    build(K) {
      const nLens = K.data.lenses.lenses.length;
      const gj = K.C("GJ-ahmadabad");
      return [
        hook(K, { lens: null, kicker: "How we built it", big: String(K.data.sources.length), line: "public datasets, drawn as one strategy-game map of India's MSMEs", look: K.wide(null) }),
        montage(K, {
          ids: ["msme_density", "momentum", "women_owned", "registered", "wage", "artisans", "makers_density", "small_medium"],
          cap: { kicker: "Lenses", title: `${nLens} lenses, one map`, sub: "Udyam · NSO's ASUSE 2025 · Census 2011 · GI Registry · SFURTI", source: "Every number names its government source" },
        }),
        beat(K, {
          anchor: K.around(gj, REG.caption, 26), look: K.look({ lens: null }), dur: 4.2,
          cap: { kicker: "Open source", title: "MIT licence, on GitHub", sub: "A fork of Karpathy's usaciv, rebuilt district by district for India", source: "github.com/SaarthiOS/msme-india-map" },
        }),
        end(K, { line: "Read the code, check every number" }),
      ];
    },
  },
  {
    id: "women-owners", day: "T+4", date: "Sat 12 Dec", title: "Women owners",
    build(K) {
      const by = K.rank(K.owned), top5 = by.slice(0, 5);
      const half = by.filter((s) => s.asuse.female_owned > 0.5);
      need(half.length >= 1, "no state has a women-owned majority any more");
      need(half.every((s) => ["AR", "AS", "MN", "ML", "MZ", "NL", "SK", "TR"].includes(s.abbr)), "a women-owned majority outside the Northeast");
      const bigTop = K.rank(K.owned, { big: true })[0];
      const halfNames = half.map((s) => s.name).join(" and ");
      return [
        hook(K, { lens: "women_owned", kicker: "Women owners", big: pct(K.n.asuse.female_owned), line: "of India's informal sole-proprietor firms are owned by women" }),
        beat(K, {
          anchor: K.states(half.map((s) => s.abbr), REG.caption, { max: 20 }), look: K.look({ lens: "women_owned", hl: K.hl({ states: half.map((s) => s.abbr) }) }),
          cap: { kicker: "The Northeast", title: half.map((s) => `${s.name} ${pct(s.asuse.female_owned)}`).join(" · "), sub: `More than half the firms in ${halfNames} are owned by women`, source: SRC.owners },
        }),
        board(K, {
          anchor: K.states(top5.map((s) => s.abbr), REG.board), look: K.look({ lens: "women_owned", banners: false, hl: K.hl({ states: top5.map((s) => s.abbr) }) }),
          B: { title: "Women-owned share", source: SRC.owners, rows: top5.map((s) => ({ name: s.name, value: s.asuse.female_owned, text: pct(s.asuse.female_owned), color: K.stateColor(s) })) },
        }),
        beat(K, {
          anchor: K.states([bigTop.abbr], REG.caption, { max: 22 }), look: K.look({ lens: "women_owned", hl: K.hl({ states: [bigTop.abbr] }) }),
          cap: { kicker: bigTop.name, title: `${pct(bigTop.asuse.female_owned)} women-owned`, sub: "the highest of any state with more than 1 crore people", source: SRC.owners },
        }),
        end(K, { line: "See who owns the firms in your district", lens: "women_owned" }),
      ];
    },
  },
  {
    id: "guess-the-state", day: "T+5", date: "Sun 13 Dec", title: "Guess the state",
    build(K) {
      const kl = K.S("KL");
      const regBig = K.rank(K.reg, { big: true });
      need(regBig[0] === kl, "Kerala no longer has the highest registered share of the big states");
      const dark = K.look({ lens: null, banners: false, labels: false });
      const shape = K.look({ lens: null, banners: false, labels: false, hl: K.hl({ states: ["KL"] }) });
      const whole = K.india(REG.hook), south = K.states(["KL", "TN", "KA"], REG.hook, { max: 14 });
      return [
        hook(K, { lens: null, kicker: "Guess the state", big: "?", bigPx: 260, line: "Three clues. Name it before the answer.", look: dark, anchor: whole }),
        card(K, { anchor: whole, look: dark, kicker: "Clue 1 of 3", big: lakh(kl.udyam.total), line: "MSMEs registered on Udyam" }),
        card(K, { anchor: whole, look: dark, kicker: "Clue 2 of 3", big: pct(kl.asuse.registered), line: "of its informal firms are registered: the highest of the big states" }),
        card(K, { anchor: south, look: shape, kicker: "Clue 3 of 3", big: String(kl.gi.count), line: "GI products, and this is its shape" }),
        card(K, { anchor: south, look: shape, kicker: "Your answer?", big: ["3", "2", "1"], tick: 0.7, bigPx: 300, line: "", dur: 2.1, shade: 0.6 }),
        beat(K, {
          anchor: K.states(["KL"], REG.caption, { max: 20 }), look: K.look({ lens: "msme_density", hl: K.hl({ states: ["KL"] }) }), fly: 1.2, dur: 4.0,
          cap: { kicker: "The answer", title: kl.name, sub: `${lakh(kl.udyam.total)} MSMEs · ${pct(kl.asuse.registered)} registered · ${kl.gi.count} GI products`, source: `${SRC.total} · ASUSE 2025 · GI Registry` },
        }),
        end(K, { line: "Make a clue card for your own state" }),
      ];
    },
  },
  {
    id: "maharashtra-gujarat", day: "T+6", date: "Mon 14 Dec", title: "Maharashtra and Gujarat",
    build(K) {
      const mh = K.S("MH"), gj = K.S("GJ");
      need(K.rank(K.total)[0] === mh, "Maharashtra no longer has the most MSMEs");
      const pune = K.C("MH-pune"), dohad = K.C("GJ-dohad");
      const topCity = [...K.data.cities].filter((c) => c.udyam?.total).sort((a, b) => b.udyam.total - a.udyam.total)[0];
      need(topCity === pune, "Pune is no longer the district with the most MSMEs");
      return [
        hook(K, {
          lens: "msme_density", kicker: "Maharashtra & Gujarat", big: lakh(mh.udyam.total), line: "MSMEs in Maharashtra, the most of any state",
          anchor: K.states(["MH", "GJ"], REG.hook, { max: 14 }), look: K.wide("msme_density", K.hl({ states: ["MH", "GJ"] })),
        }),
        beat(K, {
          anchor: K.around(pune, REG.caption, 20), look: K.look({ lens: "msme_density", hl: K.hl({ states: ["MH"], dim: false }) }), ring: pune,
          cap: { kicker: "Maharashtra", title: `Pune: ${int(pune.udyam.total)}`, sub: "MSMEs, the most of any district in India", source: SRC.total },
        }),
        beat(K, {
          anchor: K.states(["GJ"], REG.caption, { max: 18 }), look: K.look({ lens: "women_owned", hl: K.hl({ states: ["GJ"] }) }),
          cap: { kicker: "Gujarat", title: `${lakh(gj.udyam.total)} MSMEs`, sub: `Women own ${pct(gj.asuse.female_owned)} of its sole-proprietor firms (India ${pct(K.n.asuse.female_owned)})`, source: `${SRC.total} · ${SRC.owners}` },
        }),
        beat(K, {
          anchor: K.around(dohad, REG.caption, 20), look: K.look({ lens: "momentum", hl: K.hl({ states: ["GJ"], dim: false }) }), ring: dohad,
          cap: momCap(K, "Dohad", dohad, "Gujarat"),
        }),
        end(K, { line: "Find your district on the map" }),
      ];
    },
  },
  {
    id: "telangana-andhra", day: "T+7", date: "Tue 15 Dec", title: "Telangana and Andhra Pradesh",
    build(K) {
      const tg = K.S("TG"), ap = K.S("AP");
      need(K.rank((s) => s.mom, { big: true })[0] === tg, "Telangana is no longer the fastest-growing big state");
      const wr = K.C("TG-warangal-r"), kd = K.C("AP-kadapa-ysr"), { y23, y26 } = K.years(ap);
      return [
        hook(K, {
          lens: "momentum", kicker: "Telangana & Andhra Pradesh", big: times(tg.mom), line: "Telangana's new MSMEs in three years, the fastest of the big states",
          anchor: K.states(["TG", "AP"], REG.hook, { max: 16 }), look: K.wide("momentum", K.hl({ states: ["TG", "AP"] })),
        }),
        beat(K, {
          anchor: K.around(wr, REG.caption, 20), look: K.look({ lens: "momentum", hl: K.hl({ states: ["TG"], dim: false }) }), ring: wr,
          cap: momCap(K, K.name(wr), wr, "Telangana"),
        }),
        beat(K, {
          anchor: K.states(["AP"], REG.caption, { max: 16 }), look: K.look({ lens: "momentum", banners: false, hl: K.hl({ states: ["AP"] }) }),
          cap: { kicker: "Andhra Pradesh", title: `New MSMEs up ${times(ap.mom)}`, sub: `${lakh(y23)} in FY2022-23 → ${lakh(y26)} in FY2025-26`, source: SRC.mom },
        }),
        beat(K, {
          anchor: K.around(kd, REG.caption, 20), look: K.look({ lens: "momentum", hl: K.hl({ states: ["AP"], dim: false }) }), ring: kd,
          cap: momCap(K, kd.name, kd, "Andhra Pradesh"),
        }),
        end(K, { line: "How fast is your district growing?" }),
      ];
    },
  },
  {
    id: "crafts-gi", day: "T+8", date: "Wed 16 Dec", title: "Crafts and GI",
    build(K) {
      const n = K.n, gi = n.gi, cl = n.clusters, cfc = n.cfc;
      const topGi = [...K.data.cities].filter((c) => c.gi?.count).sort((a, b) => b.gi.count - a.gi.count)[0];
      const items = K.data.resources.items, anchor = K.C("TN-coimbatore");
      const near = items.filter((it) => Math.abs(it.x - anchor.x) < 330 && Math.abs(it.y - anchor.y) < 190);
      need(near.length > 5, "no dense patch of resources around Coimbatore");
      const mid = { x: near.reduce((s, it) => s + it.x, 0) / near.length, y: near.reduce((s, it) => s + it.y, 0) / near.length };
      return [
        hook(K, { lens: "artisans", kicker: "Crafts & GI", big: int(gi.count), line: "crafts, handlooms, foods and goods with a Geographical Indication" }),
        resourcesShot(K, {
          center: mid,
          stages: [
            { types: ["cluster"], chip: { icon: "r-cluster", label: `${int(cl.count)} SFURTI clusters`, sub: `${lakh(cl.artisans)} artisans · Ministry of MSME` } },
            { types: ["cfc"], chip: { icon: "r-cfc", label: `${int(cfc.count)} facility centres`, sub: "MSE-CDP: shared machines for a cluster" } },
            { types: ["gi_craft", "gi_textile"], chip: { icon: "r-gi_textile", label: `${int(gi.kinds.craft + gi.kinds.textile)} GI crafts & handlooms`, sub: "Geographical Indications Registry" } },
            { types: ["gi_food", "gi_manufactured"], chip: { icon: "r-gi_food", label: `${int(gi.kinds.food + gi.kinds.manufactured)} GI foods & goods`, sub: "with a registered place of origin" } },
          ],
        }),
        cityShot(K, { id: topGi.id, fly: 1.7 }),
        end(K, { line: "What does your district make?", lens: "artisans" }),
      ];
    },
  },
  {
    id: "the-east", day: "T+9", date: "Thu 17 Dec", title: "The East",
    build(K) {
      const od = K.S("OR"), wb = K.S("WB"), br = K.S("BR");
      const sp = K.C("OR-subarnapur"), kb = K.C("WB-koch-bihar"), ga = K.C("BR-gaya");
      const both = (s, c) => ({ kicker: "The East", title: `${s.name}: ${times(s.mom)}`, sub: `${c.name} district: ${times(momentumOf(c))}`, source: SRC.mom });
      return [
        hook(K, {
          lens: "momentum", kicker: "The East", big: times(momentumOf(sp)), line: `${sp.name}, ${od.name}: new MSMEs in three years`,
          anchor: K.states(["OR", "WB", "BR"], REG.hook, { max: 14 }), look: K.wide("momentum", K.hl({ states: ["OR", "WB", "BR"] })),
        }),
        beat(K, { anchor: K.states(["OR"], REG.caption, { max: 18 }), look: K.look({ lens: "momentum", hl: K.hl({ states: ["OR"] }) }), ring: sp, cap: momCap(K, sp.name, sp, `${od.name} · ${times(od.mom)} statewide`) }),
        beat(K, { anchor: K.states(["WB"], REG.caption, { max: 18 }), look: K.look({ lens: "momentum", hl: K.hl({ states: ["WB"] }) }), ring: kb, cap: both(wb, kb) }),
        beat(K, { anchor: K.states(["BR"], REG.caption, { max: 18 }), look: K.look({ lens: "momentum", hl: K.hl({ states: ["BR"] }) }), ring: ga, cap: both(br, ga) }),
        end(K, { line: "How fast is your district growing?" }),
      ];
    },
  },
  {
    id: "the-south", day: "T+10", date: "Fri 18 Dec", title: "The South",
    build(K) {
      const SOUTH = ["TN", "KA", "AP", "TG", "KL"];
      const tn = K.S("TN"), ka = K.S("KA");
      const byTotal = K.rank(K.total), r = byTotal.indexOf(tn) + 1;
      const south = SOUTH.map(K.S).sort((a, b) => b.udyam.total - a.udyam.total);
      need(south[0] === tn, "Tamil Nadu no longer has the most MSMEs in the South");
      const sum = south.reduce((s, x) => s + x.udyam.total, 0);
      const tnTop = [...K.data.cities].filter((c) => c.states.includes("TN") && c.udyam?.total).sort((a, b) => b.udyam.total - a.udyam.total)[0];
      const kaTop = [...K.data.cities].filter((c) => c.states.includes("KA") && c.udyam?.total).sort((a, b) => b.udyam.total - a.udyam.total)[0];
      return [
        hook(K, {
          lens: "msme_density", kicker: "The South", big: lakh(tn.udyam.total), line: `MSMEs in Tamil Nadu, ${ORD[r]} in India`,
          anchor: K.states(SOUTH, REG.hook, { max: 14 }), look: K.wide("msme_density", K.hl({ states: SOUTH })),
        }),
        beat(K, {
          anchor: K.states(["TN"], REG.caption, { max: 18 }), look: K.look({ lens: "msme_density", hl: K.hl({ states: ["TN"] }) }), ring: tnTop,
          cap: { kicker: "Tamil Nadu", title: `${tn.udyam.per_1000.toFixed(1)} per 1,000 people`, sub: `India: ${K.n.udyam.per_1000.toFixed(1)} · ${tnTop.name}: ${lakh(tnTop.udyam.total)} MSMEs`, source: SRC.total },
        }),
        board(K, {
          anchor: K.states(SOUTH, REG.board), look: K.look({ lens: "msme_density", banners: false, hl: K.hl({ states: SOUTH }) }),
          B: { title: "MSMEs in the South", note: `${crore(sum)} across the five states`, source: SRC.total, rows: south.map((s) => ({ name: s.name, value: s.udyam.total, text: lakh(s.udyam.total), color: K.stateColor(s) })) },
        }),
        beat(K, {
          anchor: K.around(kaTop, REG.caption, 20), look: K.look({ lens: "msme_density", hl: K.hl({ states: ["KA"], dim: false }) }), ring: kaTop,
          cap: { kicker: "Karnataka", title: `${lakh(ka.udyam.total)} MSMEs`, sub: `${kaTop.name}: ${lakh(kaTop.udyam.total)} of them`, source: SRC.total },
        }),
        end(K, { line: "Find your district on the map" }),
      ];
    },
  },
  {
    id: "informal-giant", day: "T+11", date: "Sat 19 Dec", title: "The informal giant",
    build(K) {
      const n = K.n;
      const top5 = K.rank(K.est).slice(0, 5);
      return [
        hook(K, { lens: "informal_density", kicker: "The informal giant", big: crore(n.asuse.establishments), line: "informal non-farm establishments in India" }),
        beat(K, {
          anchor: K.india(REG.caption), look: K.wide("registered"), fly: 0.8,
          cap: { kicker: "Formalised", title: `Only ${pct(n.asuse.registered)} registered`, sub: "under any act: Udyam, GST, a shops act or another", source: SRC.reg },
        }),
        board(K, {
          anchor: K.states(top5.map((s) => s.abbr), REG.board), look: K.look({ lens: "registered", banners: false, hl: K.hl({ states: top5.map((s) => s.abbr) }) }),
          B: {
            title: "Most informal firms", note: "and the share of them registered under any act", source: `${SRC.est} · registered under any act`,
            rows: top5.map((s) => ({ name: s.name, value: s.asuse.establishments, text: `${s.asuse.establishments >= 1e7 ? crore(s.asuse.establishments) : lakh(s.asuse.establishments)} · ${pct(s.asuse.registered)}`, color: K.stateColor(s) })),
          },
        }),
        end(K, { line: "See how formal your district is", lens: "registered" }),
      ];
    },
  },
  {
    id: "centre-north", day: "T+13", date: "Mon 21 Dec", title: "The centre and north",
    build(K) {
      const mp = K.S("MP"), rj = K.S("RJ"), hr = K.S("HR");
      const an = K.C("MP-ashoknagar"), mw = K.C("HR-mewat");
      const byTotal = K.rank(K.total), r = byTotal.indexOf(rj) + 1;
      const jp = [...K.data.cities].filter((c) => c.states.includes("RJ") && c.udyam?.total).sort((a, b) => b.udyam.total - a.udyam.total)[0];
      return [
        hook(K, {
          lens: "momentum", kicker: "The centre and north", big: times(momentumOf(an)), line: `${an.name}, ${mp.name}: new MSMEs in three years`,
          anchor: K.states(["MP", "RJ", "HR"], REG.hook, { max: 14 }), look: K.wide("momentum", K.hl({ states: ["MP", "RJ", "HR"] })),
        }),
        beat(K, { anchor: K.states(["MP"], REG.caption, { max: 16 }), look: K.look({ lens: "momentum", hl: K.hl({ states: ["MP"] }) }), ring: an, cap: momCap(K, an.name, an, `${mp.name} · ${times(mp.mom)} statewide`) }),
        beat(K, {
          anchor: K.states(["RJ"], REG.caption, { max: 16 }), look: K.look({ lens: "msme_density", hl: K.hl({ states: ["RJ"] }) }), ring: jp,
          cap: { kicker: "Rajasthan", title: `${lakh(rj.udyam.total)} MSMEs`, sub: `${ORD[r]} in India · ${jp.name}: ${lakh(jp.udyam.total)}`, source: SRC.total },
        }),
        beat(K, { anchor: K.around(mw, REG.caption, 20), look: K.look({ lens: "momentum", hl: K.hl({ states: ["HR"], dim: false }) }), ring: mw, cap: momCap(K, mw.name, mw, `${hr.name}`) }),
        end(K, { line: "How fast is your district growing?" }),
      ];
    },
  },
];

// --- assembly -------------------------------------------------------------------------------------------------------

/** Build reel `id` into a storyboard the trailer renderer and score read: {shots, duration, fps, frames, …}. */
export function buildReel(stage, id) {
  const meta = REELS.find((r) => r.id === id);
  need(meta, `no reel "${id}" (one of: ${REELS.map((r) => r.id).join(", ")})`);
  const K = kit(stage);
  const specs = meta.build(K);
  const viewKm = (c) => W / ((c.rpx / K.R) * K.dpr); // km across the frame
  const shots = [];
  let t = 0, prevEnd = null, prevLook = null;
  specs.forEach((sp, i) => {
    const dur = sp.dur, fly = i === 0 ? 0 : sp.fly ?? 1.1, push = sp.push ?? 1.05;
    const A = prevEnd, B = K.camOf(sp.anchor, 1);
    // a far flight rises (zooms out) mid-way, so the ground never streaks
    const h = A ? Math.max(0, Math.min(3, Math.hypot(B.x - A.x, B.y - A.y) / Math.min(viewKm(A), viewKm(B)) - 0.5)) : 0;
    const cam = (u) => (A && u < fly ? camFly(A, B, smoother(u / fly), h) : K.camOf(sp.anchor, lerp(1, push, smooth((u - fly) / Math.max(0.1, dur - fly)))));
    const from = prevLook, lk = sp.look;
    const blendAt = sp.blendAt ?? fly * 0.25, blendLen = sp.blendLen ?? Math.max(0.45, fly * 0.6);
    const viewOf = (L, u) => ({ ...L.view, ...(L === lk && sp.viewAt ? sp.viewAt(u) : {}) });
    const shot = {
      id: `${sp.kind}${i}`, kind: sp.kind, t0: t, t1: t + dur, trans: i ? "cut" : undefined, cues: sp.cues || [],
      render(u) {
        const c = cam(u);
        const a = from && from.key !== lk.key ? smooth((u - blendAt) / blendLen) : 1;
        const base = [];
        if (a < 1) base.push({ view: { ...c, ...viewOf(from, u) } });
        if (a > 0) base.push({ view: { ...c, ...viewOf(lk, u) }, alpha: base.length ? a : 1 });
        return sp.layers ? sp.layers(u, c, base) : base;
      },
      overlay: (ctx, u, frame) => sp.overlay?.(ctx, u, frame),
    };
    shots.push(shot);
    prevEnd = cam(dur);
    prevLook = sp.kind === "city" ? K.look({}) : lk; // after the City View, the next shot flies out over the plain map
    t += dur;
  });
  const duration = +t.toFixed(3);
  return {
    kind: "reel", id, meta, shots, duration, fps: FPS, frames: Math.round(duration * FPS), fade: 0.45, fadeIn: 0,
    cfg: { title: "India × MSME", url: URL_TEXT },
  };
}
