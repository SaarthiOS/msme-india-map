// Map-art extension: highways and railways as static layers drawn into the cached map (nothing animates), each with
// a switch in the "Map" menu.
//
// India × MSME: roads and rail are base-map texture (like rivers), with no statistics. Upstream's ports, airports,
// military forts, wonders and freight trade routes are not MSME measures and are not part of this fork.
//
// Data: infrastructure.json (loaded eagerly by main.js right after the first frame; app.loadData returns the same
// promise). A missing file (null) leaves the layers off and their switches harmless.
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";

const TOGGLES = [
  { id: "roads", label: "Highways", icon: "t-road", def: true, title: "Expressways and highways (Natural Earth, base-map texture)", layers: ["roads"] },
  { id: "rail", label: "Railways", icon: "t-rail", def: true, title: "Main and secondary railway lines (Natural Earth, base-map texture)", layers: ["rail"] },
];

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on);
  for (const l of layers) app.registerStaticLayer(l);

  for (const t of TOGGLES) {
    app.ui.addMapToggle({
      id: t.id, label: t.label, icon: t.icon, title: t.title, default: t.def,
      get: () => on[t.id],
      set: (v) => {
        on[t.id] = !!v;
        app.requestDraw();
      },
    });
  }

  const apply = (data) => {
    model.setData("infrastructure", data);
    app.requestDraw();
  };
  if (app.data.infrastructure !== undefined) apply(app.data.infrastructure);
  else app.loadData("infrastructure").then(apply, (err) => console.warn("map layers: infrastructure failed to load", err));

  app.mapArt = { model, on, layers };
}
