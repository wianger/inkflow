"""Turn MathJax-style LaTeX embedded in HTML into static MathML.

RSS readers don't run MathJax, but the WebKit/Chromium views most of them use
render MathML natively, so we pre-render every formula with KaTeX (via node).
Equation numbers, \\label and \\eqref are resolved here, because KaTeX's MathML
output has no auto-numbering.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_NUMBERED_ENVS = "equation|align|gather|multline|eqnarray|alignat|flalign"
_MATH_PATTERNS = (
    r"\\begin\{(?P<env>" + _NUMBERED_ENVS + r")(?P<star>\*?)\}(?P<envbody>.*?)\\end\{(?P=env)(?P=star)\}"
    r"|\$\$(?P<dd>.+?)\$\$"
    r"|\\\[(?P<br>.+?)\\\]"
    r"|\\\((?P<pr>.+?)\\\)"
)
_MATH_RE = re.compile(_MATH_PATTERNS + r"|(?<![\\$])\$(?P<d>[^$]+?)(?<!\\)\$", re.S)
_MATH_RE_NO_DOLLAR = re.compile(_MATH_PATTERNS + r"|(?P<d>(?!))", re.S)  # same groups, no `$...$`
_PROTECT_RE = re.compile(r"<(pre|code|script|style)\b.*?</\1>", re.S | re.I)
_LABEL_RE = re.compile(r"\\label\{([^}]*)\}")
_TAG_RE = re.compile(r"\\tag\*?\{([^}]*)\}")
_NONUM_RE = re.compile(r"\\(nonumber|notag)\b")
_REF_RE = re.compile(r"\\(eqref|ref)\{([^}]*)\}")


def _rows(tex: str) -> list[str]:
    """The rows of a multi-line environment: split at \\\\ outside braces and nested environments."""
    rows, depth, start, i = [], 0, 0, 0
    while i < len(tex):
        if tex.startswith("\\begin{", i):
            depth += 1
        elif tex.startswith("\\end{", i):
            depth -= 1
        elif tex.startswith("\\\\", i) and depth == 0:
            rows.append(tex[start:i])
            start = i + 2
        if tex[i] == "\\":
            i += 2  # a command or an escaped character such as \{
            continue
        depth += {"{": 1, "}": -1}.get(tex[i], 0)
        i += 1
    rows.append(tex[start:])
    return [r for r in rows if r.strip()]


def _clean_tex(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)  # a line break is whitespace: "\\quad<br>H" is not "\\quadH"
    s = re.sub(r"</?(p|span|em|strong|i|b)\b[^>]*>", "", s, flags=re.I)
    return html.unescape(s).replace("\xa0", " ").replace("\u200b", "").strip()


_TEXT_CMD_RE = re.compile(r"\\(?:text|textbf|textit|textrm|textsf|texttt|textup|mbox)\s*\{")


def _escape_text_underscores(tex: str) -> str:
    """MathJax prints a bare `_` inside \\text{...} as an underscore; KaTeX
    rejects it and the whole formula fails. Escape those (math nested in the
    text, `$...$`, is left alone)."""
    out, pos = [], 0
    while (m := _TEXT_CMD_RE.search(tex, pos)) is not None:
        out.append(tex[pos : m.end()])
        depth, i, in_math, buf = 1, m.end(), False, []
        while i < len(tex) and depth:
            c = tex[i]
            if c == "\\" and i + 1 < len(tex):
                buf.append(tex[i : i + 2])
                i += 2
                continue
            if c == "$":
                in_math = not in_math
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == "_" and not in_math:
                c = "\\_"
            buf.append(c)
            i += 1
        out.append("".join(buf))
        pos = i
    out.append(tex[pos:])
    return "".join(out)


_SCRIPT_CMD_RE = re.compile(r"(?<!\\)([_^])\\([A-Za-z]+)")  # not an escaped \\_
_TWO_ARGS = {"frac", "dfrac", "tfrac", "binom"}


def _brace_scripts(tex: str) -> str:
    """MathJax accepts a command right after `_`/`^` (`t_\\max`,
    `\\nabla_\\tilde{x}`); KaTeX wants it braced (`t_{\\max}`,
    `\\nabla_{\\tilde{x}}`). Brace the command with its arguments."""
    out, pos = [], 0
    while (m := _SCRIPT_CMD_RE.search(tex, pos)) is not None:
        out.append(tex[pos : m.start()])
        end, args = m.end(), 2 if m.group(2) in _TWO_ARGS else 1
        while args and end < len(tex) and tex[end] == "{":  # the command's {argument}s, if any
            depth, j = 0, end
            while j < len(tex):
                depth += {"{": 1, "}": -1}.get(tex[j], 0)
                j += 1
                if depth == 0:
                    break
            end, args = j, args - 1
        out.append(f"{m.group(1)}{{\\{m.group(2)}{tex[m.end() : end]}}}")
        pos = end
    out.append(tex[pos:])
    return "".join(out)


_NEWCMD_RE = re.compile(r"\\(?:re)?newcommand\s*\{?\s*\\?([A-Za-z]+)\s*\}?\s*(?:\[(\d)\])?\s*\{")
_REQUIRE_RE = re.compile(r"\\require\{[^}]*\}")


def _extract_macros(tex: str, macros: dict[str, str]) -> str:
    """Pull MathJax-style \\newcommand definitions out of `tex` into `macros`.

    MathJax keeps these page-global (and tolerates `\\newcommand{tr}` without a
    backslash), so they must be collected once and passed to every formula."""
    out, pos = [], 0
    while (m := _NEWCMD_RE.search(tex, pos)) is not None:
        depth, i = 1, m.end()
        while i < len(tex) and depth:
            depth += {"{": 1, "}": -1}.get(tex[i], 0)
            i += 1
        macros["\\" + m.group(1)] = tex[m.end() : i - 1]
        out.append(tex[pos : m.start()])
        pos = i
    out.append(tex[pos:])
    return _REQUIRE_RE.sub("", "".join(out))


def _render_batch(items: list[dict], macros: dict[str, str]) -> list[str | None]:
    if not items:
        return []
    proc = subprocess.run(
        ["node", str(ROOT / "rssbuild" / "tex2mml.mjs")],
        input=json.dumps({"items": items, "macros": macros}).encode(),
        capture_output=True,
        cwd=ROOT,
        check=True,
    )
    return json.loads(proc.stdout)


def render_math(fragment: str, dollars: bool = False) -> str:
    """Replace every LaTeX formula in an HTML fragment with MathML. With
    `dollars=False`, `$...$` is left as text (sites that write prices)."""
    protected: list[str] = []

    def protect(m: re.Match) -> str:
        protected.append(m.group(0))
        return f"\x00P{len(protected) - 1}\x00"

    text = _PROTECT_RE.sub(protect, fragment)
    matches = list((_MATH_RE if dollars else _MATH_RE_NO_DOLLAR).finditer(text))

    # Pass 1: assign equation numbers and collect labels.
    labels: dict[str, str] = {}
    plans = []  # (match, tex_body, display, tag)
    counter = 0
    for m in matches:
        if m.group("env"):
            env, star = m.group("env"), m.group("star")
            body = _clean_tex(m.group("envbody"))
            # align, gather, eqnarray...: one number per row; equation and multline: one in all.
            tags = []
            for row in [body] if env in ("equation", "multline") else _rows(body):
                explicit = _TAG_RE.search(row)
                if explicit:
                    row_tag = explicit.group(1)
                elif star or _NONUM_RE.search(row):
                    row_tag = None
                else:
                    counter += 1
                    row_tag = str(counter)
                if row_tag:
                    tags.append(row_tag)
                    for lab in _LABEL_RE.findall(row):
                        labels[lab] = row_tag
            # KaTeX takes one \tag per display: the block shows the range of its rows.
            tag = f"{tags[0]}–{tags[-1]}" if len(tags) > 1 and all(t.isdigit() for t in tags) else ", ".join(tags) or None
            body = _TAG_RE.sub("", _LABEL_RE.sub("", body))
            body = _NONUM_RE.sub("", body)
            if env in ("align", "eqnarray", "alignat", "flalign"):
                body = r"\begin{aligned}" + body + r"\end{aligned}"
            elif env in ("gather", "multline"):
                body = r"\begin{gathered}" + body + r"\end{gathered}"
            plans.append((m, body, True, tag))
        elif m.group("dd") is not None or m.group("br") is not None:
            body = _clean_tex(m.group("dd") if m.group("dd") is not None else m.group("br"))
            plans.append((m, body, True, None))
        else:
            body = _clean_tex(m.group("pr") if m.group("pr") is not None else m.group("d"))
            plans.append((m, body, False, None))

    def resolve_refs(tex: str) -> str:
        def rep(r: re.Match) -> str:
            num = labels.get(r.group(2), "?")
            return rf"\text{{({num})}}" if r.group(1) == "eqref" else rf"\text{{{num}}}"

        return _REF_RE.sub(rep, tex)

    items = []
    macros: dict[str, str] = {}
    for _, body, display, tag in plans:
        tex = _brace_scripts(_escape_text_underscores(_extract_macros(resolve_refs(body), macros)))
        if display:
            # Inside KaTeX's tag table, cells default to text style (small ∑ limits).
            tex = r"\displaystyle " + tex
        if tag:
            tex += rf" \tag{{{tag}}}"
        items.append({"tex": tex, "display": display})
    rendered = _render_batch(items, macros)

    # Pass 2: splice MathML back in (from the end so offsets stay valid).
    out = text
    for (m, _body, display, _tag), mml in reversed(list(zip(plans, rendered, strict=True))):
        if mml is None:
            repl = html.escape(m.group(0))  # leave the source visible
        elif display:
            repl = f'<div class="math-display" style="overflow-x:auto;overflow-y:hidden">{mml}</div>'
        else:
            repl = mml
        out = out[: m.start()] + repl + out[m.end() :]

    # Display math is a block now; the <br> around it only adds blank lines.
    out = re.sub(r'<br\s*/?>\s*(<div class="math-display")', r"\1", out, flags=re.I)
    out = re.sub(r'(<div class="math-display"[^>]*><math.*?</math></div>)\s*<br\s*/?>', r"\1", out, flags=re.I | re.S)

    return re.sub(r"\x00P(\d+)\x00", lambda r: protected[int(r.group(1))], out)
