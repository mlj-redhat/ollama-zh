import fs from "fs";
import * as acorn from "acorn";

const code = fs.readFileSync(fs.existsSync("main_bundle.js") ? "main_bundle.js" : (fs.existsSync("../main_bundle.js") ? "../main_bundle.js" : new URL("./main_bundle.js", import.meta.url)), "utf8");
const ast = acorn.parse(code, { ecmaVersion: "latest", sourceType: "module" });
const items = new Map();

const UI_KEYS = new Set([
  "children", "title", "label", "placeholder", "description", "text",
  "heading", "subtitle", "message", "tooltip", "alt", "aria-label", "ariaLabel", "emptyText", "confirmText", "cancelText"
]);

function walk(node, parent) {
  if (!node || typeof node !== "object") return;
  if (Array.isArray(node)) { for (const n of node) walk(n, parent); return; }

  if (node.type === "Literal" && typeof node.value === "string") {
    const s = node.value;
    const before = code.slice(Math.max(0, node.start - 40), node.start);
    let cat = "other";
    if (parent && parent.type === "Property") {
      const k = parent.key.name || parent.key.value;
      if (k === "className") cat = "skip";
      else if (UI_KEYS.has(k) && parent.value === node) cat = "ui-prop";
    } else if (/===\s*$|!==\s*$|case\s+$/.test(before)) {
      cat = "comparison";
    }
    if (s.length >= 2 && s.length < 250 && cat !== "skip") {
      if (!items.has(s)) items.set(s, { count: 0, cats: new Set(), samples: [] });
      const it = items.get(s);
      it.count++;
      it.cats.add(cat);
      if (it.samples.length < 3) it.samples.push(code.slice(Math.max(0, node.start - 45), Math.min(code.length, node.end + 20)));
    }
  }

  if (node.type === "TemplateLiteral" && node.expressions.length > 0) {
    const rawParts = node.quasis.map(q => q.value.raw);
    const cooked = node.quasis.map(q => q.value.cooked).join(" ");
    if (cooked.trim().length >= 4 && /[A-Za-z]/.test(cooked) && (cooked.match(/(?:flex|px-|py-|mt-|bg-|text-|rounded)/g) || []).length < 2) {
      const key = "TMPL:" + JSON.stringify(rawParts) + "::" + cooked.trim();
      if (!items.has(key)) items.set(key, { count: 0, cats: new Set(["tmpl"]), samples: [code.slice(Math.max(0, node.start - 30), Math.min(code.length, node.end + 25))] });
      items.get(key).count++;
    }
  }

  for (const k of Object.keys(node)) {
    if (k === "start" || k === "end") continue;
    walk(node[k], node);
  }
}
walk(ast, null);

const out = [];
for (const [s, info] of items) {
  if (info.cats.has("skip")) continue;
  if (/^([a-z]+:)?\/?[\w.-]+\/[\w./-]*$/.test(s) && !s.includes(" ")) continue;
  if (/^[\w-]+(\.[\w-]+)+$/.test(s)) continue;
  if (/^#[0-9a-fA-F]{3,8}$/.test(s)) continue;
  if (!/[A-Za-z]/.test(s)) continue;
  if ((s.match(/(?:flex|px-|py-|mt-|mb-|bg-|text-|rounded|border|hover:|dark:|items-|justify-)/g) || []).length >= 2) continue;
  out.push({ s, count: info.count, cats: [...info.cats], samples: info.samples });
}
out.sort((a, b) => {
  const ca = a.cats.includes("ui-prop") ? 0 : 1;
  const cb = b.cats.includes("ui-prop") ? 0 : 1;
  return ca - cb || a.s.localeCompare(b.s);
});
fs.writeFileSync("../ui_strings.json", JSON.stringify(out, null, 1), "utf8");
console.log("Total:", out.length, "ui-prop:", out.filter(x => x.cats.includes("ui-prop")).length, "tmpl:", out.filter(x => x.cats.includes("tmpl")).length);
