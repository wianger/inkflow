"""English -> Simplified Chinese translation of article HTML via the DeepSeek API.

The model never sees markup. Each block of text (a paragraph, list item, table
cell, ...) becomes one segment; inline formatting inside it is reduced to
numbered markers (<t3>link text</t3>), and things that must not be translated
(code, formulas, images, footnote marks) to empty markers (<t4/>). Segments go
out as a JSON array and come back as one; every segment is checked (same
markers, nested the same way, Chinese where there was English prose) before it
replaces the original. A segment that still fails after retries fails the whole
article, so a half-English article is never cached as translated.
"""

from __future__ import annotations

import html
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

import niquests

from . import dom
from .common import REPORT
from .dom import Node

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
BATCH_CHARS = 4000
BATCH_ITEMS = 40
CONCURRENCY = 6


class TranslationError(RuntimeError):
    pass


# --- prompts ------------------------------------------------------------------------

BASE_PROMPT = """你是专业译者，把英文长文翻译成简体中文。
输入是 JSON：{"segments": [...]}，每一项是一段文字。输出同样格式的 JSON：{"segments": [...]}，项数和顺序必须与输入完全一致，每项是对应段落的译文。
规则：
1. 段落里的 <t数字>…</t数字> 和 <t数字/> 是格式标记，必须原样保留在译文中对应的位置（可按中文语序调整位置），不增不减，不改数字。
2. URL、文件名、命令、代码标识符、API 名称原样保留；人名、机构名、产品名、模型名保留英文原样。
3. 译文通顺自然，符合中文写作习惯，不逐词直译；只输出 JSON。"""

# Terms per feed group (see sites.GROUPS).
GLOSSARIES = {
    "AI 实验室": "术语：agent → 智能体，harness → harness（不译），eval → 评估，context engineering → 上下文工程，"
    "prompt → 提示词，alignment → 对齐，interpretability → 可解释性，reward hacking → 奖励投机。"
    "Claude、Claude Code、Opus、Sonnet、MCP、Agent Skills、Anthropic、OpenAI、Gemini 等保留原样。",
    "研究者博客": "术语：agent → 智能体，eval → 评估，prompt → 提示词，diffusion model → 扩散模型，"
    "score function → 得分函数，reinforcement learning → 强化学习，fine-tuning → 微调。",
    "GPU 与加速器": "术语：kernel → 内核，warp → warp（不译），tensor core → Tensor Core，shared memory → 共享内存，"
    "throughput → 吞吐量，latency → 延迟，prefill → 预填充，decode → 解码，speculative decoding → 投机解码，"
    "disaggregated serving → 分离式服务（PD 分离），KV cache → KV 缓存。PTX、CUDA、TMA、SM 等保留原样。",
    "播客文字稿": "这是播客对话的文字稿：译成自然的中文口语，保留说话人名字原样，保留语气，不要书面化。",
    "投资": "术语：drawdown → 回撤，factor → 因子，value/momentum → 价值/动量，equity → 股票（或权益），"
    "bond → 债券，yield → 收益率，valuation → 估值，intrinsic value → 内在价值，"
    "risk premium → 风险溢价，position sizing → 仓位管理，expected return → 预期收益。",
}

TITLE_PROMPT = """把下面的英文文章标题翻译成简体中文，只输出译文。
人名、机构名、产品名、模型名和缩写保留英文原样，不要意译。"""

LABELS_PROMPT = """输入是 JSON：{"segments": [...]}，每一项是图表里的标签、图例或坐标轴标题。
输出同样格式的 JSON，项数和顺序不变，每项是译文。专有名词、产品名、型号、单位和数字保持原样（如 Nvidia、TPU v7、GB300、Q2 2025）；
无需翻译的项原样输出。只输出 JSON。"""


# --- API ----------------------------------------------------------------------------


def _chat(content: str, system: str, json_mode: bool) -> str:
    """One chat completion. Only what may pass on its own is retried: network
    errors, 429, 5xx and malformed replies; a 4xx (bad key, bad request) fails at once."""
    key = os.environ["DEEPSEEK_API_KEY"]
    last: Exception | None = None
    for attempt in range(4):
        try:
            body = {
                "model": MODEL,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                "temperature": 0.7,
                "stream": False,
            }
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            r = niquests.post(API_URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=300)
            status = r.status_code or 0
            if 400 <= status < 500 and status != 429:
                raise TranslationError(f"DeepSeek request failed: HTTP {status}: {(r.text or '')[:200]}")
            r.raise_for_status()
            data = r.json()
            if data.get("model"):
                REPORT.model(data["model"])
            return data["choices"][0]["message"]["content"].strip()
        except TranslationError:
            raise
        except Exception as e:
            last = e
            time.sleep(5 * (attempt + 1))
    raise TranslationError(f"DeepSeek request failed: {last}")


def _translate_batch(segments: list[str], system: str) -> list[str]:
    out = _chat(json.dumps({"segments": segments}, ensure_ascii=False), system, json_mode=True)
    out = re.sub(r"^```(?:json)?\s*|\s*```$", "", out)
    got = json.loads(out).get("segments")
    if not isinstance(got, list) or len(got) != len(segments) or not all(isinstance(g, str) for g in got):
        raise TranslationError("reply does not have one string per segment")
    return got


def translate_strings(strings: list[str], system: str, valid=lambda src, zh: True, rejected=None) -> list[str | None]:
    """Translate in batches. A batch that fails (or has invalid segments) is
    retried; its bad segments are then tried one at a time. None marks a
    segment that never came back valid; `rejected` collects the last invalid
    reply for each (for error messages)."""
    batches, cur, size = [], [], 0
    for i, s in enumerate(strings):
        if cur and (size + len(s) > BATCH_CHARS or len(cur) >= BATCH_ITEMS):
            batches.append(cur)
            cur, size = [], 0
        cur.append(i)
        size += len(s)
    if cur:
        batches.append(cur)

    result: list[str | None] = [None] * len(strings)

    def run(idx: list[int]) -> None:
        todo = list(idx)
        for attempt in range(3):
            if not todo:
                return
            group = todo if attempt < 2 else None
            jobs = [todo] if group else [[i] for i in todo]  # last round: one segment at a time
            todo = []
            for job in jobs:
                try:
                    got = _translate_batch([strings[i] for i in job], system)
                except Exception:
                    todo += job
                    continue
                for i, zh in zip(job, got, strict=True):
                    if valid(strings[i], zh):
                        result[i] = zh
                    else:
                        todo.append(i)
                        if rejected is not None:
                            rejected[i] = zh

    with ThreadPoolExecutor(CONCURRENCY) as pool:
        list(pool.map(run, batches))
    return result


# --- HTML <-> segments ----------------------------------------------------------------

# Inline formatting: kept as numbered markers around translated text.
_INLINE = {
    "a",
    "em",
    "strong",
    "b",
    "i",
    "u",
    "s",
    "span",
    "mark",
    "small",
    "abbr",
    "cite",
    "q",
    "del",
    "ins",
    "font",
    "time",
    "label",
    "dfn",
}
# Kept as they are, inside or outside text: never translated.
_OPAQUE = {
    "code",
    "kbd",
    "samp",
    "var",
    "math",
    "svg",
    "img",
    "br",
    "sup",
    "sub",
    "wbr",
    "video",
    "audio",
    "picture",
    "canvas",
    "input",
    "inkflow-keep",
}
# Subtrees never translated at all.
_SKIP = {"pre", "script", "style", "math", "svg", "code", "template", "noscript"}
_SKIP_CSS = ", ".join(sorted(_SKIP))
_OPAQUE_CSS = ", ".join(sorted(_OPAQUE))
_LETTERS = re.compile(r"[A-Za-z]{2,}")
_CJK = re.compile(r"[一-鿿]")
_SPACES = re.compile(r"[ \t\n\r\f]+")  # not \s: that would eat &nbsp;
_MARK = re.compile(r"<(/?)t(\d+)\s*(/?)>")


def _is_text(node: Node) -> bool:
    return node.is_text_node or node.is_comment_node


def _is_inline(node: Node) -> bool:
    return _is_text(node) or node.tag in _INLINE or node.tag in _OPAQUE


def _has_block(node: Node) -> bool:
    """Whether a block element sits inside `node` (opaque parts not counted)."""
    for c in dom.elements(node):
        if c.tag not in _OPAQUE and (not _is_inline(c) or _has_block(c)):
            return True
    return False


def _prose(nodes) -> str:
    """The translatable text of some nodes: opaque parts (code, formulas, charts) left out."""
    out = []
    for c in nodes:
        if c.is_comment_node:
            continue
        if c.is_text_node:
            out.append(c.text())
        elif c.tag not in _OPAQUE and c.tag not in _SKIP:
            out.append(_prose(dom.children(c)))
    return "".join(out)


def _open_tag(node: Node) -> str:
    attrs = "".join(f' {k}="{html.escape(v or "", quote=True)}"' for k, v in node.attributes.items())
    return f"<{node.tag}{attrs}>"


class _Segment:
    """A run of inline content (text, links, emphasis, code...) translated as one."""

    def __init__(self, run: list[Node]):
        self.run = run
        self.marks: list[str] = []  # marker number -> opening tag (inline) or whole markup (opaque)
        self.closing: list[str] = []
        self.opaque: list[bool] = []
        # Whitespace at the ends of a run, between blocks, shows nowhere.
        self.source = re.sub(" {2,}", " ", self._encode(run)).strip(" ")

    def _encode(self, nodes: list[Node]) -> str:
        parts = []
        for c in nodes:
            if c.is_comment_node:
                continue
            if c.is_text_node:  # HTML collapses whitespace anyway (code is set aside)
                parts.append(html.escape(_SPACES.sub(" ", c.text()), quote=False))
                continue
            if c.tag in _INLINE and not c.text().strip() and c.css_first(_OPAQUE_CSS) is None:
                parts.append(" ")  # formatting around nothing but (non-breaking) spaces: no marker
                continue
            n = len(self.marks)
            if c.tag in _INLINE and c.css_first(_SKIP_CSS) is None:
                self.marks.append(_open_tag(c))
                self.closing.append(f"</{c.tag}>")
                self.opaque.append(False)
                parts.append(f"<t{n}>{self._encode(dom.children(c))}</t{n}>")
            else:
                self.marks.append(c.html or "")
                self.closing.append("")
                self.opaque.append(True)
                parts.append(f"<t{n}/>")
        return "".join(parts)

    def flat_source(self) -> str:
        """The source without the inline-formatting markers (only code, formulas
        and images stay marked): the last resort when the model keeps
        mangling the markers. That paragraph loses its links and emphasis."""
        return re.sub(r"</?t(\d+)>", lambda m: "" if not self.opaque[int(m.group(1))] else m.group(0), self.source)

    def valid(self, zh: str, flat: bool = False) -> bool:
        stack, seen = [], set()
        expected = {n for n, o in enumerate(self.opaque) if o or not flat}
        for m in _MARK.finditer(zh):
            closing, n, void = m.group(1), int(m.group(2)), m.group(3)
            if n not in expected or (void and not self.opaque[n]) or (not void and self.opaque[n]):
                return False
            if closing:
                if not stack or stack.pop() != n:
                    return False
            else:
                if n in seen:
                    return False
                seen.add(n)
                if not void:
                    stack.append(n)
        if stack or seen != expected:
            return False
        # English prose must come back as Chinese. Names, references and paper
        # titles may stay in English, which the model signals by returning them
        # (nearly) unchanged; a reply in different English is a failure.
        words = _LETTERS.findall(html.unescape(_MARK.sub(" ", self.source)))
        if len(words) < 6 or _CJK.search(zh):
            return True
        kept = _LETTERS.findall(html.unescape(_MARK.sub(" ", zh)))
        return SequenceMatcher(None, words, kept, autojunk=False).ratio() >= 0.9

    def markup(self, zh: str) -> str:
        """The translation as HTML: markers back to the original tags (validated)."""

        def tag(m: re.Match) -> str:
            closing, n, void = m.group(1), int(m.group(2)), m.group(3)
            return self.marks[n] if void else (self.closing[n] if closing else self.marks[n])

        out, pos = [], 0
        for m in _MARK.finditer(zh):
            out.append(html.escape(html.unescape(zh[pos : m.start()]), quote=False))
            out.append(tag(m))
            pos = m.end()
        out.append(html.escape(html.unescape(zh[pos:]), quote=False))
        return "".join(out)

    def apply(self, zh: str) -> None:
        dom.insert_html_before(self.run[0], self.markup(zh))
        for c in self.run:
            c.decompose()


def _segments(root: Node) -> list[_Segment]:
    """Every run of inline content that has English text, in document order."""
    out: list[_Segment] = []

    def flush(run: list[Node]) -> None:
        if _LETTERS.search(_prose(run)):
            out.append(_Segment(run))

    def walk(el: Node) -> None:
        run: list[Node] = []
        for c in dom.children(el):
            if _is_inline(c) and (_is_text(c) or c.tag in _OPAQUE or not _has_block(c)):
                run.append(c)
                continue
            if run:
                flush(run)
                run = []
            if not _is_text(c) and c.tag not in _SKIP:
                walk(c)
        if run:
            flush(run)

    walk(root)
    return out


_KEEP = re.compile(r"<(pre|math|svg)\b.*?</\1>", re.S)


def segment_sources(fragment: str) -> list[str]:
    """What the model would be sent for an HTML fragment (for checks and tests)."""
    return [s.source for s in _segments(dom.body(_KEEP.sub("<inkflow-keep></inkflow-keep>", fragment)))]


def translate_html(fragment: str, glossary: str = "") -> str:
    # Code, formulas and charts are set aside untouched (exact bytes).
    kept: list[str] = []

    def keep(m: re.Match) -> str:
        kept.append(m.group(0))
        return f'<inkflow-keep n="{len(kept) - 1}"></inkflow-keep>'

    root = dom.body(_KEEP.sub(keep, fragment))
    segs = _segments(root)
    if not segs:
        return fragment
    system = BASE_PROMPT + ("\n" + glossary if glossary else "")
    by_source = {}
    for s in segs:
        by_source.setdefault(s.source, s)
    sources = list(by_source)
    result = translate_strings(sources, system, valid=lambda src, zh: by_source[src].valid(zh))
    zh_of = {src: zh for src, zh in zip(sources, result, strict=True) if zh is not None}
    missing = [by_source[src] for src in sources if src not in zh_of]
    if missing:  # last resort: without the formatting markers
        flat = [s.flat_source() for s in missing]
        rejected: dict[int, str] = {}
        got = translate_strings(
            flat, system, valid=lambda src, zh: missing[flat.index(src)].valid(zh, flat=True), rejected=rejected
        )
        for i, (s, zh) in enumerate(zip(missing, got, strict=True)):
            if zh is None:
                n = sum(g is None for g in got)
                raise TranslationError(
                    f"{n} of {len(sources)} segments could not be translated, e.g. "
                    f"{flat[i][:100]!r} -> {rejected.get(i, '(no reply)')[:100]!r}"
                )
            zh_of[s.source] = zh
    for s in segs:
        s.apply(zh_of[s.source])
    out = root.inner_html or ""
    return re.sub(r'<inkflow-keep n="(\d+)"></inkflow-keep>', lambda m: kept[int(m.group(1))], out)


def translate_title(title: str) -> str:
    zh = _chat(title, TITLE_PROMPT, json_mode=False).strip().strip('《》"“”')
    if not zh:
        raise TranslationError("empty title translation")
    return zh


def translate_article(title: str, fragment: str, glossary: str = "") -> tuple[str, str]:
    return translate_title(title), translate_html(fragment, glossary)


def translate_labels(labels: list[str]) -> dict[str, str]:
    """Short chart labels -> Chinese. Labels that don't come back stay in English."""
    got = translate_strings(labels, LABELS_PROMPT)
    return {src: zh for src, zh in zip(labels, got, strict=True) if zh}
