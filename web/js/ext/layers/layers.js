// Static map layers for the map art, as factories over a model (model.js) and a switch state.
//
//   makeLayers(model, on) → [layer, …]   on = {roads, rail} (booleans, read live)
//
// z slots (render/map.js Z): roads 55 and rail 56 (above rivers and borders, under city tiles). Everything is drawn
// into the cached static map; nothing animates. India × MSME: base-map texture only, with no statistics.
import { drawRoads, drawRail, ROAD_MIN_RPX } from "../../render/art/improvements.js";

export function makeLayers(model, on) {
  const m = model;
  const ver = () => `v${m.version}`;
  // While a lens colours the map, roads and rail fade so the data stays readable.
  const lensAlpha = (o) => (o.lens ? 0.55 : 1);
  const roads = {
    id: "roads", z: 55, minRpx: ROAD_MIN_RPX,
    visible: () => !!on.roads && !!m.net,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawRoads(ctx, m.net, vp, o);
    },
  };
  const rail = {
    id: "rail", z: 56, minRpx: ROAD_MIN_RPX,
    visible: () => !!on.rail && !!m.net,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawRail(ctx, m.net, vp, o);
    },
  };
  return [roads, rail];
}
