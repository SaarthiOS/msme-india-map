// The map-art model: turns infrastructure.json into the road and rail network the layers draw, once per data arrival.
//
//   createModel(w) → model; model.setData(name, data); model.version (bumps on change)
//   model fields: net (render/art/improvements.js prepareNetwork), data
//
// India × MSME: roads and rail are the only map-art layers (base-map texture). Upstream's ports, airports, forts,
// wonders and trade routes are not part of this fork.
import { prepareNetwork } from "../../render/art/improvements.js";

export function createModel(w) {
  const m = { w, version: 0, data: {}, net: null };
  m.setData = (name, data) => {
    m.data[name] = data || null;
    if (name === "infrastructure") m.net = data ? prepareNetwork(w, data) : null;
    m.version++;
  };
  return m;
}
