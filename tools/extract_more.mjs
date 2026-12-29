import fs from "fs";
import * as acorn from "acorn";

const code = fs.readFileSync(fs.existsSync("main_bundle.js") ? "main_bundle.js" : (fs.existsSync("../main_bundle.js") ? "../main_bundle.js" : new URL("./main_bundle.js", import.meta.url)), "utf8");
const ast = acorn.parse(code, { ecmaVersion: "latest", sourceType: "module" });
const results = new Map();

function visit(node) {
  if (!node || typeof node !== "object") return;
  if (Array.isArray(node)) { for (const n of node) visit(n); return; }

  if (node.type === "Literal" && typeof node.value === "string") {
    const s = node.value;
    if (s.length >= 2 && s.length <= 200 && /[A-Za-z]/.test(s)) {
      if (!/^[a-z0-9_]+$/.test(s) && !/^[a-z]+([A-Z][a-z0-9]+)+$/.test(s) && !/^(?:[a-z]+-)+[a-z]+$/.test(s)) {
        if ((s.match(/(?:flex|px-|py-|mt-|mb-|bg-|text-|rounded|border|hover:|dark:|items-|justify-)/g) || []).length === 0) {
          if (!s.includes("://") && !s.startsWith("/") && !s.endsWith(".js") && !s.endsWith(".css") && !/^[\\$#]/.test(s) && !s.includes("function") && !s.includes("=>") && !s.includes("var ")) {
            const before = code.slice(Math.max(0, node.start - 60), node.start);
            let context = "other";
            if (/\?\s*$/.test(before)) context = "ternary";
            if (/\[\s*$/.test(before)) context = "array-start";
            if (/toast|success|info\s*\(/.test(before.slice(-40))) context = "toast";

            if (!results.has(s)) results.set(s, { count: 0, contexts: new Set(), sample: code.slice(Math.max(0, node.start - 55), node.end + 30) });
            const r = results.get(s);
            r.count++;
            r.contexts.add(context);
          }
        }
      }
    }
  }

  for (const k of Object.keys(node)) {
    if (k === "start" || k === "end") continue;
    visit(node[k]);
  }
}
visit(ast);

const out = [];
for (const [s, info] of results) {
  const sample = info.sample;
  const isUiArea = sample.includes("jsx") || sample.includes("children") || sample.includes("placeholder") || sample.includes("title") || sample.includes("aria-label");
  const isBranch = info.contexts.has("ternary") || info.contexts.has("toast");
  if (isUiArea || (isBranch && (s.includes(" ") || /^[A-Z]/.test(s)))) {
    if (/Minified React error|Expected.*got|markdown|delimiter|backref|regex|regexp|unicode category|character class|LaTeX|KaTeX/i.test(s)) continue;
    out.push({ s, count: info.count, contexts: [...info.contexts], sample: info.sample });
  }
}
out.sort((a, b) => a.s.localeCompare(b.s));
fs.writeFileSync("../branch_strings.json", JSON.stringify(out, null, 1), "utf8");
console.log("branch candidates:", out.length);
