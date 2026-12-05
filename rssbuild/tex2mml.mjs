// Batch LaTeX -> MathML renderer.
// stdin:  JSON {items: [{tex: string, display: boolean}], macros: {"\\name": "def"}}
// stdout: JSON array of MathML strings (null if rendering failed)
import katex from "katex";

// MathML Core (Chromium) ignores mtable@columnalign, so aligned/array columns
// end up centred. Mirror it as inline text-align on each <mtd>.
function alignCells() {
  const stack = []; // per open mtable: {aligns, col}
  return (tag, close, name, attrs) => {
    if (name === "mtable") {
      if (close) stack.pop();
      else {
        const m = attrs.match(/columnalign="([^"]*)"/);
        stack.push({ aligns: m ? m[1].split(/\s+/) : null, col: 0 });
      }
      return tag;
    }
    const top = stack[stack.length - 1];
    if (!top || close) return tag;
    if (name === "mtr") { top.col = 0; return tag; }
    // <mtd>
    const i = top.col++;
    if (!top.aligns || attrs.includes("style=")) return tag;
    const a = top.aligns[Math.min(i, top.aligns.length - 1)];
    return a === "center" ? tag : `<mtd${attrs} style="text-align:${a}">`;
  };
}

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const { items, macros } = JSON.parse(Buffer.concat(chunks).toString("utf8"));

const out = items.map(({ tex, display }) => {
  try {
    const html = katex.renderToString(tex, {
      output: "mathml",
      displayMode: display,
      throwOnError: true,
      strict: "ignore",
      trust: false,
      macros: { "\\mbox": "\\text{#1}", ...macros }, // copy: KaTeX mutates it on \gdef; \mbox is MathJax-only
    });
    // Drop KaTeX's <span class="katex"> wrapper, keep the bare <math> element,
    // and remove empty "glue"/eqn-num cells that only look right with KaTeX's
    // CSS (which feed readers don't have) — without it they spread columns apart.
    return html
      .replace(/^<span class="katex">/, "")
      .replace(/<\/span>$/, "")
      .replace(/<mtd class ?="(?:mtr-glue|mml-eqn-num)"><\/mtd>/g, "")
      // A trailing \\ in align: KaTeX 0.19 keeps the empty last row (extra space below).
      .replace(/<mtr>(?:<mtd[^>]*>(?:<mstyle[^>]*>)?<mrow><\/mrow>(?:<\/mstyle>)?<\/mtd>)+<\/mtr>(?=<\/mtable>)/g, "")
      .replace(/<(\/?)(mtable|mtr|mtd)\b([^>]*)>/g, alignCells());
  } catch (e) {
    process.stderr.write(`[tex2mml] ${e.message}\n`);
    return null;
  }
});

process.stdout.write(JSON.stringify(out));
