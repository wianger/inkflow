"""English -> Simplified Chinese HTML translation via the DeepSeek API."""

from __future__ import annotations

import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

API_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com") + "/chat/completions"
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
CHUNK_CHARS = 6000
CONCURRENCY = 6

SYSTEM_PROMPT = """你是专业的技术翻译，负责把 AI/软件工程博客从英文翻译成简体中文。
输入是一段 HTML 片段。要求：
1. 只翻译人类可读的文本，原样保留所有 HTML 标签、属性和结构（包括 <pre-placeholder .../> 这类占位标签），不要增删标签。
2. <code> 中的内容、URL、文件名、命令、API 名称不翻译。
3. 产品与专有名词保留英文原样：Claude、Claude Code、Opus、Sonnet、MCP、Agent Skills、Managed Agents、Anthropic 等。
   术语统一：agent → 智能体，harness → harness（不译），eval → 评估，context engineering → 上下文工程，prompt → 提示词。
4. 译文要通顺自然，符合中文技术写作习惯，不要逐词直译。
5. 只输出翻译后的 HTML，不要任何解释，不要用 ``` 包裹。"""


def _chat(content: str, system: str = SYSTEM_PROMPT) -> str:
    key = os.environ["DEEPSEEK_API_KEY"]
    last: Exception | None = None
    for attempt in range(4):
        try:
            r = requests.post(
                API_URL,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": MODEL,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                    "temperature": 0.7,  # lower than DeepSeek's 1.3 default for translation, to keep HTML intact
                    "stream": False,
                },
                timeout=300,
            )
            r.raise_for_status()
            out = r.json()["choices"][0]["message"]["content"].strip()
            return re.sub(r"^```(?:html)?\s*|\s*```$", "", out)
        except Exception as e:
            last = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"DeepSeek request failed: {last}")


def _chunks(nodes: list[str]) -> list[list[str]]:
    groups, cur, size = [], [], 0
    for n in nodes:
        if cur and size + len(n) > CHUNK_CHARS:
            groups.append(cur)
            cur, size = [], 0
        cur.append(n)
        size += len(n)
    if cur:
        groups.append(cur)
    return groups


def translate_article(title: str, html: str, log=print) -> tuple[str, str]:
    # Keep code blocks, formulas, chart markup and embedded figures out of the model.
    pres: list[str] = []

    def stash(m: re.Match) -> str:
        pres.append(m.group(0))
        return f'<pre-placeholder id="{len(pres) - 1}"/>'

    html = re.sub(r"<(pre|math|svg|iframe)\b.*?</\1>", stash, html, flags=re.S)
    soup = BeautifulSoup(html, "html.parser")
    nodes = [str(n) for n in soup.contents if str(n).strip()]

    groups = _chunks(nodes)
    log(f"  translating {len(groups)} chunks")

    def work(group: list[str]) -> str:
        src = "\n".join(group)
        try:
            zh = _chat(src)
        except Exception as e:
            log(f"  chunk failed ({e}); keeping original text")
            return src
        # Sanity check: every placeholder must survive, else keep the original.
        want = re.findall(r'<pre-placeholder id="\d+"\s*/?>', src)
        if any(re.sub(r"\s*/?>$", "", p) not in zh for p in want):
            log("  placeholder lost; keeping original text for this chunk")
            return src
        return zh

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        out = "\n".join(pool.map(work, groups))
    out = re.sub(r'<pre-placeholder id="(\d+)"\s*/?>(?:</pre-placeholder>)?', lambda m: pres[int(m.group(1))], out)

    return translate_title(title), out


TITLE_PROMPT = """把下面的英文技术博客标题翻译成简体中文，只输出译文。
产品名与专有名词保持英文原样，不要意译：Claude、Claude Code、Opus、Sonnet、MCP、Agent Skills、Managed Agents、BrowseComp、Anthropic 等。
术语参考：agent → 智能体，harness → harness（不译），eval → 评估，context engineering → 上下文工程。"""


LABELS_PROMPT = """把下面每一行（图表里的标签、图例、坐标轴标题）翻译成简体中文，每行一个译文，行数和顺序保持不变，只输出译文。
专有名词、产品名、型号、单位和数字保持原样（如 Nvidia、TPU v7、GB300、H100、Q2 2025）；已经无需翻译的行原样输出。"""


def translate_labels(labels: list[str]) -> dict[str, str]:
    """Short chart labels -> Chinese, one request per ~80 labels. Labels whose
    translation doesn't come back line-for-line stay in English."""
    out: dict[str, str] = {}
    for i in range(0, len(labels), 80):
        batch = labels[i : i + 80]
        try:
            lines = [l.strip() for l in _chat("\n".join(batch), system=LABELS_PROMPT).splitlines() if l.strip()]
        except Exception:
            continue
        if len(lines) == len(batch):
            out.update(zip(batch, lines))
    return out


def translate_title(title: str) -> str:
    return _chat(title, system=TITLE_PROMPT).strip().strip("《》\"“”")
