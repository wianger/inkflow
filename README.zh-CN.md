<div align="center">

<img src="assets/logo.svg" width="128" alt="墨流 Inkflow logo">

# 墨流 Inkflow

**把值得细读的长文，变成阅读器里的中文全文**

AI 实验室、研究者博客、GPU 技术、播客文字稿和投资备忘录：抓取全文，预渲染公式，翻译成中文，每天自动更新。

[![build feeds](https://github.com/wianger/inkflow/actions/workflows/build.yml/badge.svg)](https://github.com/wianger/inkflow/actions/workflows/build.yml)
![feeds](https://img.shields.io/badge/订阅源-38-c8372d)
![python](https://img.shields.io/badge/python-3.11+-3776ab)
[![license](https://img.shields.io/badge/license-MIT-2b2b2b)](LICENSE)

[订阅页面](https://wianger.github.io/inkflow/) ·
[一次订阅全部（OPML）](https://wianger.github.io/inkflow/feeds.opml) ·
[订阅源列表](#-订阅源) ·
[自己部署](#-部署自己的一份) ·
[English](README.md)

</div>

---

## ✨ 特性

- **全文**：RSS 只有摘要的，抓取文章页；没有 RSS 的，从 sitemap 或列表页收集文章。
- **中文翻译**：英文文章用 DeepSeek 翻译，标题为「中文标题｜English Title」。代码、公式和图表不送给模型，原样保留。
- **公式**：LaTeX 在构建时用 KaTeX 渲染成 MathML，阅读器不用运行 MathJax 也能显示，深色模式下同样清晰。
- **图表**：OpenAI 的 Vega-Lite 图表渲染成 SVG；Epoch AI 的图表导出为矢量图，图内标签也翻译；其他脚本绘制的交互图用无头浏览器截图。
- **质量筛选**：去掉付费预览、只有摘要的论文页、产品发布、招聘和活动公告等，只留原创全文。
- **零服务器**：GitHub Actions 每天构建，GitHub Pages 托管。只处理新文章，翻译费用很低。
- **阅读体验**：附带 NetNewsWire 主题「铅字」，中文用苹方，西文用 Times，公式用 STIX Two Math。

## 📡 订阅源

**一次订阅全部**：下载 [`feeds.opml`](https://wianger.github.io/inkflow/feeds.opml)，在 NetNewsWire 中导入（iPhone：设置 → 导入订阅；Mac：文件 → 导入订阅）。订阅源会按下面的分组放进文件夹。也可以只订阅单个源：把下表「订阅」一列的链接添加到阅读器。

### AI 实验室

| 订阅源 | 内容 | 订阅 |
|---|---|---|
| [Anthropic Research](https://www.anthropic.com/research) | 研究与工程文章（官方无 RSS） | [`anthropic-research.xml`](https://wianger.github.io/inkflow/anthropic-research.xml) |
| [OpenAI Research](https://openai.com/research/index/) | 研究文章，交互图表还原为 SVG | [`openai-research.xml`](https://wianger.github.io/inkflow/openai-research.xml) |
| [Google DeepMind Blog](https://deepmind.google/blog/) | 研究文章，不含 Gemini 等产品发布 | [`deepmind.xml`](https://wianger.github.io/inkflow/deepmind.xml) |
| [Thinking Machines](https://thinkingmachines.ai/blog/) | Connectionism 研究博客（官方无 RSS） | [`thinking-machines.xml`](https://wianger.github.io/inkflow/thinking-machines.xml) |
| [Epoch AI](https://epoch.ai/) | AI 算力与趋势研究，图表为矢量图 | [`epoch-ai.xml`](https://wianger.github.io/inkflow/epoch-ai.xml) |
| [Transformer Circuits](https://transformer-circuits.pub/) | Anthropic 可解释性论文全文 | [`transformer-circuits.xml`](https://wianger.github.io/inkflow/transformer-circuits.xml) |
| [Hazy Research](https://hazyresearch.stanford.edu/blog) | 斯坦福 Hazy Research（官方无 RSS） | [`hazy-research.xml`](https://wianger.github.io/inkflow/hazy-research.xml) |
| [AI Futures Project](https://blog.ai-futures.org/) | 《AI 2027》团队的 AI 时间线预测与政策研究 | [`ai-futures-project.xml`](https://wianger.github.io/inkflow/ai-futures-project.xml) |

### 研究者博客

| 订阅源 | 内容 | 订阅 |
|---|---|---|
| [科学空间](https://spaces.ac.cn/) | 苏剑林，中文原文，公式预渲染 | [`kexue.xml`](https://wianger.github.io/inkflow/kexue.xml) |
| [Lil'Log](https://lilianweng.github.io/) | Lilian Weng 的长篇综述 | [`lilianweng.xml`](https://wianger.github.io/inkflow/lilianweng.xml) |
| [Sander Dieleman](https://sander.ai/) | 扩散模型与生成模型 | [`sander-dieleman.xml`](https://wianger.github.io/inkflow/sander-dieleman.xml) |
| [Francis Bach](https://francisbach.com/) | 机器学习理论与优化 | [`francis-bach.xml`](https://wianger.github.io/inkflow/francis-bach.xml) |
| [Gregory Gundersen](https://gregorygundersen.com/) | 统计与机器学习推导 | [`gregory-gundersen.xml`](https://wianger.github.io/inkflow/gregory-gundersen.xml) |
| [Andrej Karpathy](https://karpathy.bearblog.dev/) | Karpathy 的博客 | [`karpathy.xml`](https://wianger.github.io/inkflow/karpathy.xml) |
| [陶哲轩 · What's new](https://terrytao.wordpress.com/) | 数学研究与讲义，不含公告类短帖 | [`terence-tao.xml`](https://wianger.github.io/inkflow/terence-tao.xml) |
| [Ahead of AI](https://magazine.sebastianraschka.com/) | Sebastian Raschka 的 LLM 研究通讯 | [`ahead-of-ai.xml`](https://wianger.github.io/inkflow/ahead-of-ai.xml) |
| [Interconnects](https://www.interconnects.ai/) | Nathan Lambert 谈后训练与开源模型 | [`interconnects.xml`](https://wianger.github.io/inkflow/interconnects.xml) |
| [Horace He](https://www.thonking.ai/) | 从第一性原理理解深度学习系统 | [`horace-he.xml`](https://wianger.github.io/inkflow/horace-he.xml) |

### GPU 与加速器

| 订阅源 | 内容 | 订阅 |
|---|---|---|
| [Chips and Cheese](https://chipsandcheese.com/) | CPU / GPU 微架构深度评测与架构师访谈 | [`chips-and-cheese.xml`](https://wianger.github.io/inkflow/chips-and-cheese.xml) |
| [NVIDIA Technical Blog](https://developer.nvidia.com/blog/) | 只收 CUDA、CUTLASS、NVFP4 等 GPU 编程与性能文章 | [`nvidia-technical-blog.xml`](https://wianger.github.io/inkflow/nvidia-technical-blog.xml) |
| [Colfax Research](https://research.colfax-intl.com/) | CUTLASS 与 FlashAttention 内核优化 | [`colfax-research.xml`](https://wianger.github.io/inkflow/colfax-research.xml) |
| [Tri Dao](https://tridao.me/blog/) | FlashAttention、Mamba 与硬件友好的算法 | [`tri-dao.xml`](https://wianger.github.io/inkflow/tri-dao.xml) |
| [gau-nernst](https://gau-nernst.github.io/) | Blackwell 内核实战（tcgen05、TMA） | [`gau-nernst.xml`](https://wianger.github.io/inkflow/gau-nernst.xml) |
| [vLLM Blog](https://vllm.ai/blog) | vLLM 推理引擎：投机解码、PD 分离、KV 缓存、内核 | [`vllm-blog.xml`](https://wianger.github.io/inkflow/vllm-blog.xml) |
| [LMSYS Org](https://www.lmsys.org/blog/) | SGLang 与 Miles：推理服务优化、强化学习基础设施 | [`lmsys.xml`](https://wianger.github.io/inkflow/lmsys.xml) |

### 播客文字稿

| 订阅源 | 内容 | 订阅 |
|---|---|---|
| [Dwarkesh Podcast](https://www.dwarkesh.com/) | AI、历史与科学的长访谈 | [`dwarkesh.xml`](https://wianger.github.io/inkflow/dwarkesh.xml) |
| [Conversations with Tyler](https://conversationswithtyler.com/) | Tyler Cowen 的访谈 | [`conversations-with-tyler.xml`](https://wianger.github.io/inkflow/conversations-with-tyler.xml) |
| [80,000 Hours Podcast](https://80000hours.org/podcast/) | 重要问题与职业选择 | [`80000-hours.xml`](https://wianger.github.io/inkflow/80000-hours.xml) |

### 投资

| 订阅源 | 内容 | 订阅 |
|---|---|---|
| [Howard Marks · Memos](https://www.oaktreecapital.com/insights/memos) | 橡树资本备忘录（官方无 RSS） | [`howard-marks.xml`](https://wianger.github.io/inkflow/howard-marks.xml) |
| [Musings on Markets](https://aswathdamodaran.blogspot.com/) | Aswath Damodaran 谈估值 | [`damodaran.xml`](https://wianger.github.io/inkflow/damodaran.xml) |
| [Morgan Housel](https://www.collaborativefund.com/blog/authors/morgan/) | 金钱心理学 | [`morgan-housel.xml`](https://wianger.github.io/inkflow/morgan-housel.xml) |
| [Of Dollars And Data](https://ofdollarsanddata.com/) | Nick Maggiulli，用数据谈理财 | [`of-dollars-and-data.xml`](https://wianger.github.io/inkflow/of-dollars-and-data.xml) |
| [A Wealth of Common Sense](https://awealthofcommonsense.com/) | Ben Carlson，市场历史与常识 | [`a-wealth-of-common-sense.xml`](https://wianger.github.io/inkflow/a-wealth-of-common-sense.xml) |
| [Cliff's Perspectives · AQR](https://www.aqr.com/Insights/Perspectives) | Cliff Asness 谈因子投资（进阶） | [`aqr-perspectives.xml`](https://wianger.github.io/inkflow/aqr-perspectives.xml) |
| [Verdad Research](https://verdadcap.com/archive) | 量化价值研究（进阶） | [`verdad.xml`](https://wianger.github.io/inkflow/verdad.xml) |
| [Alpha Architect](https://alphaarchitect.com/blog/) | 因子与学术研究解读（进阶） | [`alpha-architect.xml`](https://wianger.github.io/inkflow/alpha-architect.xml) |
| [Elm Wealth](https://elmwealth.com/) | 仓位与决策（进阶） | [`elm-wealth.xml`](https://wianger.github.io/inkflow/elm-wealth.xml) |
| [Behavioural Investment](https://behaviouralinvestment.com/) | Joe Wiggins 谈行为金融（进阶） | [`behavioural-investment.xml`](https://wianger.github.io/inkflow/behavioural-investment.xml) |

<details>
<summary><b>收录范围与筛选规则</b></summary>

**收录范围**：每个源从最新若干篇开始（多数为 10 篇；Transformer Circuits 和两档播客为 6 篇；Anthropic、OpenAI、Thinking Machines 为全部文章），之后持续累积。订阅源里默认保留最新 30 篇。

**只收原创全文**：
- 只有摘要加 PDF 链接的论文页、System Card 不收（OpenAI、Anthropic）。
- Substack 付费文章在 RSS 里只有开头，不收。
- 产品发布、招聘、新书和活动公告、赞助帖、媒体采访转载，按各源的标题规则过滤（`rssbuild/sites.py` 中的 `reject`）。正文太短的条目也不收（`min_chars`）。
- NVIDIA 技术博客按文章分类筛选（`category`），只留 GPU 编程与性能相关的文章。
- vLLM 和 LMSYS 博客去掉新模型 Day-0 适配公告、活动回顾和合作发布。
- 过滤掉的条目仍在缓存里，放宽规则就能恢复。

**未收录的**：SemiAnalysis 几乎全是付费文章。Irrational Analysis、More Than Moore 这类 `*.substack.com` 地址拒绝 GitHub Actions 访问。雪球、知乎等需要登录的站点不抓取。

</details>

## ⚙️ 工作原理

```mermaid
flowchart LR
    A[原站 RSS / sitemap / 列表页] --> B[抓取全文]
    B --> C[清理页面组件<br/>补全链接与懒加载图片]
    C --> D[公式：KaTeX → MathML<br/>图表：SVG / 截图]
    D --> E[DeepSeek 翻译<br/>代码、公式、图表不送模型]
    E --> F[(data/*.json 缓存)]
    F --> G[Atom 订阅源 + OPML]
    G --> H[GitHub Pages]
```

- **定时运行**：GitHub Actions 每天北京时间 8:17 运行，14:47 再运行一次作为保险。推送代码或手动运行 `build feeds` 也会触发。
- **增量处理**：处理过的文章缓存在 `data/*.json`，由 Actions 提交回仓库。只有新文章才会抓取和翻译。
- **失败重试**：抓取或翻译失败的文章不写入缓存，下次运行时重试。某个站点暂时无法访问时，只跳过这个站点，其他订阅源照常更新。

<details>
<summary><b>各个难点怎么处理</b></summary>

- **公式**：MathJax 写法的 `\( \)`、`$$ $$` 在构建时渲染为 MathML。科学空间的自动编号、`\eqref` 引用和作者自定义宏都已处理。页面里已有的 KaTeX MathML 原样保留。陶哲轩博客的公式是图片（`latex.php`），图片的 alt 就是 LaTeX 源码，这里转回公式。Distill 风格的 `<d-math>`（Transformer Circuits）也一并转换。
- **OpenAI 的交互图表**：官网用 Vega-Lite 在浏览器里绘制。这里从页面数据中取出图表定义，用 Vega 渲染成静态 SVG，配色还原官网主题；宽图在手机上可以左右滑动。视频显示为封面图，点击跳转播放。
- **脚本绘制的图**：构建时用无头 Chromium 打开原文，等图画完再处理。Epoch AI 的图是单个 SVG，直接导出为矢量图：内联样式，深灰色跟随阅读器主题，图内标签翻译成中文。其他图（如 Transformer Circuits 的 D3 图）逐张截图（WebP，裁掉空白边），图下附原文链接。截图随网页发布，不再被引用的旧截图会自动删除。
- **翻译**：按段落分块并发翻译。代码块、公式和图表先换成占位符，翻译后再放回；占位符缺失的块保留原文。
- **只发布译好的文章**：阅读器通常只保留第一次看到的版本，所以未翻译的文章会先留在缓存里，等翻译完成才写进订阅源。

</details>

## 📱 阅读器设置

### NetNewsWire：「铅字」主题

| | 中文 | 西文 | 公式 |
|---|---|---|---|
| **铅字** | 苹方（系统自带） | Times New Roman（系统自带） | STIX Two Math（自托管） |

用 iPhone 的 Safari 打开 [订阅页面](https://wianger.github.io/inkflow/)，点「安装『铅字』」，然后在 NetNewsWire 的 设置 → 文章主题 中选择。

- 正文字体都是系统自带，阅读时不用从网络下载字体。
- 西文字体用 `unicode-range` 限定在西文字符，弯引号、破折号等仍由苹方显示，保持全角。
- 支持深色模式；放不下的宽公式可以左右滑动。

### Fluent Reader

Fluent Reader 不支持自定义主题（[issue #335](https://github.com/yang991178/fluent-reader/issues/335)）。打开任意文章，点工具栏的 **⋯ → 字体**，选择 **Times New Roman**；中文会回退到系统字体（macOS 为苹方，Windows 为微软雅黑）。Fluent Reader 基于 Chromium，可以直接显示 MathML。

## 🚀 部署自己的一份

1. Fork 本仓库。
2. 在 Settings → Secrets and variables → Actions 中添加 `DEEPSEEK_API_KEY`。
3. 在 Settings → Pages 中，把 Source 设为 **GitHub Actions**。
4. 在 Actions 页手动运行一次 `build feeds`。
5. 打开 `https://<用户名>.github.io/<仓库名>/`，导入 OPML 或订阅需要的源。

## 🛠 本地开发

需要 Python 3.11+、[uv](https://docs.astral.sh/uv/) 和 Node.js 22。

```bash
npm ci                                       # KaTeX（公式）、Vega（图表）
uv run playwright install chromium           # 截图用的无头浏览器
DEEPSEEK_API_KEY=sk-... uv run build.py      # 更新缓存并生成 public/
uv run build.py --no-fetch                   # 只用缓存重新生成订阅源
uv run build.py --only lilianweng            # 只处理一个源（名称见 build.py 的 SOURCES）
uv run python -m unittest discover -s tests  # 运行测试
```

| 环境变量 | 说明 | 默认值 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 翻译用的 API key；不设置则不翻译 | — |
| `DEEPSEEK_MODEL` | 翻译模型 | `deepseek-chat` |
| `MAX_NEW` | 每个源每次最多处理的新文章数 | `40` |
| `FEED_BASE_URL` | 订阅源、字体和截图的公开地址 | `http://localhost:8000` |

想重新处理某个站点的文章（比如改了清理规则），把它在 `rssbuild/sites.py` 中的 `rev` 加一；只处理单篇，就从 `data/*.json` 删掉对应条目。

### 添加订阅源

大多数博客和播客只需在 `rssbuild/sites.py` 的 `FEEDS` 里加一项：

```python
feed("tri-dao", "Tri Dao", "https://tridao.me/blog/",          # 文件名、订阅源标题、原站首页
     Site("Tri Dao", "https://tridao.me/feed.xml", math=True)),  # 作者、RSS 地址、选项
```

| `Site` 选项 | 作用 |
|---|---|
| `selector` | RSS 只有摘要时，从文章页的这个 CSS 选择器取正文 |
| `lister` | 没有 RSS 时，用 `list_page(...)` 从列表页收集文章 |
| `accept` / `category` / `reject` | 按链接、RSS 分类、标题筛选文章 |
| `min_chars` | 正文少于这个字数的不收 |
| `drop` / `cut` | 去掉页面组件；从某段文字起截断（如法律声明） |
| `math` | 渲染 LaTeX 公式 |
| `snapshot` / `snapshot_svg` | 用无头浏览器处理脚本绘制的图：截图，或导出 SVG |
| `limit` | 只看最新的若干篇 |
| `translate` | 中文原文设为 `False` |
| `rev` | 加一即重新处理该站已缓存的文章 |

然后把文件名加进 `build.py` 的 `GROUPS`，订阅页面和 OPML 会把它放进对应分组。结构特殊的站点（如 OpenAI、Anthropic）在 `rssbuild/` 下单独写模块，提供 `NAME`、`TITLE`、`SITE` 和 `update()`，再登记到 `build.py` 的 `SOURCES`。

### 目录结构

```
build.py              入口：更新各源 → 生成订阅源、OPML、主题包和订阅页面
rssbuild/
  sites.py            通用站点：博客、播客文字稿、投资备忘录（每站一个订阅源）
  kexue.py            科学空间
  anthropic.py        Anthropic Research
  openai.py           OpenAI Research（含 Vega 图表还原）
  rssfeed.py          「RSS 全文 + 翻译」源（Ahead of AI）
  snapshots.py        无头浏览器：交互图截图与 SVG 导出
  mathml.py           LaTeX → MathML（编号、引用、宏）
  translate.py        DeepSeek 翻译（分块、并发、占位保护）
  common.py           抓取、HTML 清理、Atom 输出
  tex2mml.mjs         KaTeX 批量渲染（被 mathml.py 调用）
  vega2svg.mjs        Vega-Lite → SVG（被 openai.py 调用）
theme/                NetNewsWire 主题「铅字」
fonts/                自托管字体（随 Pages 发布）
assets/               Logo
data/                 文章缓存与截图（Actions 自动提交）
tests/                单元测试
```

## 🙏 致谢

[KaTeX](https://katex.org/) · [Vega](https://vega.github.io/) · [Playwright](https://playwright.dev/) · [DeepSeek](https://www.deepseek.com/) · [NetNewsWire](https://netnewswire.com/) · [STIX Two](https://www.stixfonts.org/) · [uv](https://docs.astral.sh/uv/)

感谢所有坚持写长文的作者。

## 📄 许可

- 代码：[MIT](LICENSE)。
- 字体：STIX Two Math，SIL Open Font License 1.1（见 `fonts/`）。
- 文章：订阅源中的文章及译文版权归原作者所有，仅供个人阅读，请勿再分发或商用。如果你是原作者并希望移除，请提 issue。
