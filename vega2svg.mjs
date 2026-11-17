// Render Vega-Lite specs to static SVG (no browser needed).
// stdin:  {"items": [{"spec": {...}, "width": 600, "height": 400}], "config": {...}}
// stdout: [svg string | null, ...]  (null when a spec fails to render)
import * as vega from "vega";
import { compile } from "vega-lite";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { items, config } = JSON.parse(input);

function stripKeys(value, key) {
  if (Array.isArray(value)) return value.map((v) => stripKeys(v, key));
  if (value && typeof value === "object")
    return Object.fromEntries(Object.entries(value).filter(([k]) => k !== key).map(([k, v]) => [k, stripKeys(v, key)]));
  return value;
}

async function render({ spec, width, height, config: extra }) {
  spec = { ...spec };
  if (spec.width === undefined || spec.width === "container") spec.width = width;
  if (spec.height === undefined || spec.height === "container") spec.height = height;
  // Default "pad" autosizing: the plot keeps the given size and legends/axes
  // add to it ("fit" squeezes the plot to nothing next to a wide legend).
  // Retry without custom label expressions: some pages ship them corrupted
  // ('$' mangled by a string replace upstream), and plain labels beat no chart.
  const attempts = [spec, stripKeys(spec, "labelExpr")];
  let last;
  for (let i = 0; i < attempts.length; i++) {
    const s = attempts[i];
    try {
      const { spec: vg } = compile(s, { config: { ...config, ...(extra || {}) } });
      const view = new vega.View(vega.parse(vg), { renderer: "none", logLevel: vega.Error });
      const svg = await view.toSVG();
      view.finalize();
      return svg;
    } catch (e) {
      last = e;
      // Signals the site's page supplies at runtime (e.g. dotcomChartWidth).
      const m = /Unrecognized signal name: "(\w+)"/.exec(String(e));
      if (m && attempts.length < 8) {
        const value = /width/i.test(m[1]) ? width : /height/i.test(m[1]) ? height : 0;
        attempts.push({ ...s, params: [...(s.params || []), { name: m[1], value }] });
      }
    }
  }
  process.stderr.write(`vega: ${last}\n`);
  return null;
}

const out = [];
for (const item of items) out.push(await render(item));
process.stdout.write(JSON.stringify(out));
