<div align="center">

# 📰 全文 RSS

**把只有摘要、没有 RSS、只有英文的技术博客，变成能在阅读器里直接读的中文全文订阅源**

全文抓取 · LaTeX → MathML 公式预渲染 · DeepSeek 中文翻译 · 每日自动更新 · NetNewsWire 主题

[订阅页面](https://wianger.github.io/rss/) ·
[订阅源](#-订阅源) ·
[工作原理](#️-工作原理) ·
[阅读器设置](#-阅读器设置) ·
[本地开发](#-本地开发)

</div>

---

## 📡 订阅源

| 订阅源 | 原站 | 处理方式 | 地址 |
|---|---|---|---|
| **科学空间** | [spaces.ac.cn](https://spaces.ac.cn/) | 原 RSS 只有摘要 → 抓取全文；公式预渲染为 MathML | [`kexue.xml`](https://wianger.github.io/rss/kexue.xml) |
| **Anthropic Research** | [anthropic.com/research](https://www.anthropic.com/research) | 官方无 RSS → 抓取全部文章（含 Engineering）并翻译 | [`anthropic-research.xml`](https://wianger.github.io/rss/anthropic-research.xml) |
| **OpenAI Research** | [openai.com/research](https://openai.com/research/index/) | 官方 RSS 只有摘要 → 抓取全文并翻译 | [`openai-research.xml`](https://wianger.github.io/rss/openai-research.xml) |
| **Ahead of AI** | [magazine.sebastianraschka.com](https://magazine.sebastianraschka.com/) | RSS 自带全文 → 清理 Substack 组件并翻译 | [`ahead-of-ai.xml`](https://wianger.github.io/rss/ahead-of-ai.xml) |
| **YouTube** | [3Blue1Brown](https://www.youtube.com/@3blue1brown) 等频道 | 多个频道合并为一个源 → 嵌入播放器，翻译标题和简介 | [`youtube.xml`](https://wianger.github.io/rss/youtube.xml) |

<details>
<summary><b>各订阅源的细节</b></summary>

- **科学空间**
  - 原站 RSS 只有约 700 字摘要，这里改为抓取完整正文。
  - 公式在服务端用 KaTeX 渲染成 MathML，阅读器不用跑 MathJax 也能显示。自动编号、`\eqref` 引用、作者的 `\newcommand` 全局宏都已处理。
  - 收录范围：原站 RSS 中的文章，之后的新文章持续累积；订阅源里保留最新 30 篇。
- **Anthropic Research**
  - 从 sitemap 和 `/research`、`/engineering` 列表页收集 `/research/*` 下的全部文章，排除 `/research/team/*`。
  - 订阅源包含全部文章。没有正文、只链接到论文 PDF 的页面会被跳过。
- **OpenAI Research**
  - 用官方 research / publication / conclusion / milestone / release 这几个 sitemap 筛选 News RSS 中的条目。
  - 官网直连受阻时，通过 [Jina Reader](https://github.com/jina-ai/reader) 获取正文。
  - 只收录全文：抓取失败的文章不会用摘要代替，下次运行时重试。
  - 文中的交互图表（Vega-Lite）在官网由浏览器脚本绘制，抓到的页面里往往只有占位。这里从页面数据中取出图表定义，用 Vega 渲染成静态 SVG，配色还原官网主题。图表保持最小宽度，在手机上可左右滑动。文中视频（Vimeo）显示为封面图，点击跳转播放。实在无法还原的图会附原文链接。
- **Ahead of AI**
  - Substack 的 RSS 自带全文，这里去掉订阅框、按钮等页面组件后再翻译。
  - 从现有 RSS 的 20 篇开始，之后持续累积。
- **YouTube**
  - 多个频道合并在一个订阅源里，频道名显示为作者。目前收录：3Blue1Brown、Marques Brownlee、Clear English with Eric、Linus Tech Tips、Foyege、許藍方博士 Dr. Gracie、Two Minute Papers、Dwarkesh Patel。标题已含中文的视频不翻译。
  - YouTube 的频道 RSS 只有封面和简介。这里在文章里嵌入播放器（youtube-nocookie），在 NetNewsWire 里可以直接播放；Shorts 按竖屏比例显示。
  - 每个频道从 RSS 的最近 15 个视频开始，之后持续累积；订阅源里保留最新 100 个。
  - 添加频道：在 `rssbuild/youtube.py` 的 `CHANNELS` 里加一行「频道名: 频道 ID」。

英文文章的标题格式为「中文标题｜English Title」。代码块、公式和图表不会发给翻译模型，原样保留。

</details>

## ⚙️ 工作原理

```mermaid
flowchart LR
    A[原站 RSS / sitemap / 列表页] --> B[抓取全文]
    B --> C[清理页面组件<br/>补全相对链接]
    C --> D{有公式?}
    D -- 是 --> E[KaTeX → MathML]
    D -- 否 --> F
    E --> F{英文?}
    F -- 是 --> G[DeepSeek 翻译<br/>代码 / 公式 / 图表不送模型]
    F -- 否 --> H
    G --> H[(data/*.json 缓存)]
    H --> I[Atom 订阅源]
    I --> J[GitHub Pages]
```

- **定时运行**：GitHub Actions 每天北京时间 8:17 运行，14:47 再运行一次作为保险（GitHub 的定时任务偶尔会被跳过）；推送代码或在 Actions 页手动运行 `build feeds` 也会触发。
- **增量处理**：处理过的文章缓存在 `data/*.json`，并由 Actions 自动提交回仓库。只有新文章才会抓取和翻译，翻译费用很低。
- **失败重试**：抓取或翻译失败的文章不会写入缓存，下次运行时自动重试。

## 📱 阅读器设置

### NetNewsWire：「铅字」主题

| | 中文 | 西文 | 公式 |
|---|---|---|---|
| **铅字** | 苹方（系统自带） | Times New Roman（系统自带） | STIX Two Math（自托管） |

**安装**：用 iPhone 的 Safari 打开 [订阅页面](https://wianger.github.io/rss/)，点「安装『铅字』」，然后在 NetNewsWire 的 设置 → 文章主题 中选择它。

- 正文字体都是系统自带，阅读时不需要从网络下载字体。
- 西文字体用 `unicode-range` 限定在西文字符，弯引号、破折号等仍由苹方显示，保持全角。
- 支持深色模式；放不下的宽公式可以左右滑动。

### Fluent Reader

Fluent Reader 不支持自定义主题（见 [issue #335](https://github.com/yang991178/fluent-reader/issues/335)），文章页只能调字体和字号：

1. 打开任意文章，点工具栏的 **⋯ → 字体**，选择 **Times New Roman**。
2. 中文会自动回退到系统中文字体：macOS 上是苹方，Windows 上是微软雅黑。效果接近「铅字」主题。
3. Fluent Reader 基于 Chromium，可以直接显示 MathML 公式。

## 🛠 本地开发

```bash
npm ci                                       # KaTeX（公式渲染）、Vega（图表渲染）
DEEPSEEK_API_KEY=sk-... uv run build.py      # 更新缓存并生成 public/
uv run build.py --no-fetch                   # 只用缓存重新生成订阅源
uv run build.py --only kexue                 # 只处理一个源：kexue / anthropic / openai / ahead-of-ai / youtube
uv run python -m unittest discover -s tests  # 运行测试
```

| 环境变量 | 说明 | 默认值 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 翻译用的 API key；不设置则不翻译 | — |
| `DEEPSEEK_MODEL` | 翻译模型 | `deepseek-chat` |
| `MAX_NEW` | 每个源每次最多处理的新文章数 | `40` |
| `FEED_BASE_URL` | 订阅源和字体的公开地址 | `http://localhost:8000` |

想重新处理某篇文章（比如改了公式渲染或翻译提示词），从 `data/*.json` 中删掉对应条目再运行即可。

### 添加新的源

在 `rssbuild/` 下写一个模块，提供 `NAME`、`TITLE`、`SITE` 和 `update(cache, ...)`，然后在 `build.py` 的 `SOURCES` 中登记。

- 如果原站 RSS 已经带全文，可以直接复用 `rssbuild/rssfeed.py` 里的 `RSSSource`。
- 公式渲染用 `render_math()`，翻译用 `translate_article()`。

### 目录结构

```
build.py              入口：更新各源 → 生成订阅源、主题包和订阅页面
rssbuild/
  kexue.py            科学空间
  anthropic.py        Anthropic Research
  openai.py           OpenAI Research
  rssfeed.py          通用的「RSS 全文 + 翻译」源（Ahead of AI）
  youtube.py          YouTube 频道合集（嵌入播放器 + 翻译简介）
  mathml.py           LaTeX → MathML（编号、引用、宏）
  translate.py        DeepSeek 翻译（分块、并发、占位保护）
  common.py           抓取、HTML 清理、Atom 输出
tex2mml.mjs           KaTeX 批量渲染（被 mathml.py 调用）
vega2svg.mjs          Vega-Lite 图表渲染为 SVG（被 openai.py 调用）
theme/                NetNewsWire 主题：common/ 为公共样式与模板，qianzi/ 为字体定义
fonts/                自托管字体（随 Pages 发布）
data/                 文章缓存（Actions 自动提交）
tests/                单元测试
```

## 🚀 部署到自己的仓库

1. 在仓库的 Settings → Secrets and variables → Actions 中添加 `DEEPSEEK_API_KEY`。
2. 在 Settings → Pages 中，把 Source 设为 **GitHub Actions**。
3. 在 Actions 页手动运行一次 `build feeds`。
4. 打开 `https://<用户名>.github.io/<仓库名>/`，订阅需要的源。

## 📄 许可

- 字体：STIX Two Math — SIL Open Font License 1.1（见 `fonts/`）。
- 订阅源中的文章版权归原作者所有。本项目仅供个人阅读，请勿再分发。
