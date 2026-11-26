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

一次订阅全部：下载 [`feeds.opml`](https://wianger.github.io/rss/feeds.opml)，在 NetNewsWire 中导入（iPhone：设置 → 导入订阅；Mac：文件 → 导入订阅）。

| 订阅源 | 原站 | 处理方式 | 地址 |
|---|---|---|---|
| **科学空间** | [spaces.ac.cn](https://spaces.ac.cn/) | 原 RSS 只有摘要 → 抓取全文；公式预渲染为 MathML | [`kexue.xml`](https://wianger.github.io/rss/kexue.xml) |
| **Anthropic Research** | [anthropic.com/research](https://www.anthropic.com/research) | 官方无 RSS → 抓取全部文章（含 Engineering）并翻译 | [`anthropic-research.xml`](https://wianger.github.io/rss/anthropic-research.xml) |
| **OpenAI Research** | [openai.com/research](https://openai.com/research/index/) | 官方 RSS 只有摘要 → 抓取全文并翻译 | [`openai-research.xml`](https://wianger.github.io/rss/openai-research.xml) |
| **Ahead of AI** | [magazine.sebastianraschka.com](https://magazine.sebastianraschka.com/) | RSS 自带全文 → 清理 Substack 组件并翻译 | [`ahead-of-ai.xml`](https://wianger.github.io/rss/ahead-of-ai.xml) |
| **Lil'Log** | [lilianweng.github.io](https://lilianweng.github.io/) | RSS 只有摘要 → 抓取全文；公式预渲染并翻译 | [`lilianweng.xml`](https://wianger.github.io/rss/lilianweng.xml) |
| **Sander Dieleman** | [sander.ai](https://sander.ai/) | RSS 自带全文 → 公式预渲染并翻译 | [`sander-dieleman.xml`](https://wianger.github.io/rss/sander-dieleman.xml) |
| **Francis Bach** | [francisbach.com](https://francisbach.com/) | RSS 自带全文 → 公式预渲染并翻译 | [`francis-bach.xml`](https://wianger.github.io/rss/francis-bach.xml) |
| **Gregory Gundersen** | [gregorygundersen.com](https://gregorygundersen.com/) | RSS 自带全文（含 MathML）→ 翻译 | [`gregory-gundersen.xml`](https://wianger.github.io/rss/gregory-gundersen.xml) |
| **Andrej Karpathy** | [karpathy.bearblog.dev](https://karpathy.bearblog.dev/) | RSS 自带全文 → 翻译 | [`karpathy.xml`](https://wianger.github.io/rss/karpathy.xml) |
| **Thinking Machines** | [thinkingmachines.ai/blog](https://thinkingmachines.ai/blog/) | 官方无 RSS → 抓取全部文章并翻译 | [`thinking-machines.xml`](https://wianger.github.io/rss/thinking-machines.xml) |
| **Google DeepMind Blog** | [deepmind.google/blog](https://deepmind.google/blog/) | RSS 只有摘要 → 抓取全文并翻译 | [`deepmind.xml`](https://wianger.github.io/rss/deepmind.xml) |
| **Epoch AI** | [epoch.ai](https://epoch.ai/) | RSS 只有摘要 → 抓取全文并翻译 | [`epoch-ai.xml`](https://wianger.github.io/rss/epoch-ai.xml) |
| **Transformer Circuits** | [transformer-circuits.pub](https://transformer-circuits.pub/) | RSS 只有摘要 → 抓取论文全文；公式预渲染并翻译 | [`transformer-circuits.xml`](https://wianger.github.io/rss/transformer-circuits.xml) |
| **Hazy Research** | [hazyresearch.stanford.edu](https://hazyresearch.stanford.edu/blog) | 官方无 RSS → 抓取全文并翻译 | [`hazy-research.xml`](https://wianger.github.io/rss/hazy-research.xml) |
| **Horace He** | [thonking.ai](https://www.thonking.ai/) | RSS 自带全文 → 翻译 | [`horace-he.xml`](https://wianger.github.io/rss/horace-he.xml) |
| **Chips and Cheese** | [chipsandcheese.com](https://chipsandcheese.com/) | RSS 自带全文 → 翻译 | [`chips-and-cheese.xml`](https://wianger.github.io/rss/chips-and-cheese.xml) |
| **NVIDIA Technical Blog · GPU 编程** | [developer.nvidia.com/blog](https://developer.nvidia.com/blog/) | RSS 只有摘要 → 按分类只收 GPU 编程与性能文章，抓取全文并翻译 | [`nvidia-technical-blog.xml`](https://wianger.github.io/rss/nvidia-technical-blog.xml) |
| **Colfax Research** | [research.colfax-intl.com](https://research.colfax-intl.com/) | RSS 只有摘要 → 抓取全文；公式保留并翻译 | [`colfax-research.xml`](https://wianger.github.io/rss/colfax-research.xml) |
| **Tri Dao** | [tridao.me/blog](https://tridao.me/blog/) | RSS 自带全文 → 公式保留并翻译 | [`tri-dao.xml`](https://wianger.github.io/rss/tri-dao.xml) |
| **gau-nernst's blog** | [gau-nernst.github.io](https://gau-nernst.github.io/) | RSS 只有摘要 → 抓取全文并翻译 | [`gau-nernst.xml`](https://wianger.github.io/rss/gau-nernst.xml) |
| **Irrational Analysis** | [irrationalanalysis.substack.com](https://irrationalanalysis.substack.com/) | RSS 自带全文 → 清理 Substack 组件并翻译 | [`irrational-analysis.xml`](https://wianger.github.io/rss/irrational-analysis.xml) |
| **More Than Moore · Ian Cutress** | [morethanmoore.substack.com](https://morethanmoore.substack.com/) | RSS 自带全文 → 清理 Substack 组件并翻译 | [`more-than-moore.xml`](https://wianger.github.io/rss/more-than-moore.xml) |
| **陶哲轩 · What's new** | [terrytao.wordpress.com](https://terrytao.wordpress.com/) | RSS 自带全文 → 公式图片转 MathML 并翻译 | [`terence-tao.xml`](https://wianger.github.io/rss/terence-tao.xml) |
| **Interconnects** | [interconnects.ai](https://www.interconnects.ai/) | RSS 自带全文 → 清理 Substack 组件并翻译 | [`interconnects.xml`](https://wianger.github.io/rss/interconnects.xml) |
| **Dwarkesh Podcast** | [dwarkesh.com](https://www.dwarkesh.com/) | RSS 自带完整文字稿 → 翻译 | [`dwarkesh.xml`](https://wianger.github.io/rss/dwarkesh.xml) |
| **Conversations with Tyler** | [conversationswithtyler.com](https://conversationswithtyler.com/) | RSS 只有简介 → 抓取节目页文字稿并翻译 | [`conversations-with-tyler.xml`](https://wianger.github.io/rss/conversations-with-tyler.xml) |
| **80,000 Hours Podcast** | [80000hours.org/podcast](https://80000hours.org/podcast/) | RSS 只有简介 → 抓取节目页文字稿并翻译 | [`80000-hours.xml`](https://wianger.github.io/rss/80000-hours.xml) |
| **Howard Marks · Memos** | [oaktreecapital.com](https://www.oaktreecapital.com/insights/memos) | 官方无 RSS → 抓取备忘录全文并翻译 | [`howard-marks.xml`](https://wianger.github.io/rss/howard-marks.xml) |
| **Musings on Markets** | [aswathdamodaran.blogspot.com](https://aswathdamodaran.blogspot.com/) | RSS 自带全文 → 翻译 | [`damodaran.xml`](https://wianger.github.io/rss/damodaran.xml) |
| **Morgan Housel** | [collaborativefund.com](https://www.collaborativefund.com/blog/authors/morgan/) | 无个人 RSS → 抓取作者页文章并翻译 | [`morgan-housel.xml`](https://wianger.github.io/rss/morgan-housel.xml) |
| **Of Dollars And Data** | [ofdollarsanddata.com](https://ofdollarsanddata.com/) | RSS 自带全文 → 翻译 | [`of-dollars-and-data.xml`](https://wianger.github.io/rss/of-dollars-and-data.xml) |
| **A Wealth of Common Sense** | [awealthofcommonsense.com](https://awealthofcommonsense.com/) | RSS 只有摘要 → 抓取全文并翻译 | [`a-wealth-of-common-sense.xml`](https://wianger.github.io/rss/a-wealth-of-common-sense.xml) |
| **Cliff's Perspectives · AQR** | [aqr.com](https://www.aqr.com/Insights/Perspectives) | 官方无 RSS → 抓取全文并翻译 | [`aqr-perspectives.xml`](https://wianger.github.io/rss/aqr-perspectives.xml) |
| **Verdad Research** | [verdadcap.com](https://verdadcap.com/archive) | RSS 自带全文 → 翻译 | [`verdad.xml`](https://wianger.github.io/rss/verdad.xml) |
| **Alpha Architect** | [alphaarchitect.com](https://alphaarchitect.com/blog/) | RSS 自带全文 → 翻译 | [`alpha-architect.xml`](https://wianger.github.io/rss/alpha-architect.xml) |
| **Elm Wealth** | [elmwealth.com](https://elmwealth.com/) | RSS 自带全文 → 翻译 | [`elm-wealth.xml`](https://wianger.github.io/rss/elm-wealth.xml) |
| **Behavioural Investment** | [behaviouralinvestment.com](https://behaviouralinvestment.com/) | RSS 自带全文 → 翻译 | [`behavioural-investment.xml`](https://wianger.github.io/rss/behavioural-investment.xml) |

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
- **个人与实验室博客**（Lil'Log、Sander Dieleman、Francis Bach、Gregory Gundersen、Andrej Karpathy、Thinking Machines、陶哲轩、Interconnects）
  - 每个博客一个订阅源，从最新 10 篇开始（Thinking Machines 为全部文章），之后持续累积。
  - MathJax 公式渲染为 MathML；页面里已有的 MathML（Thinking Machines 的 KaTeX、Gundersen）原样保留。
  - 陶哲轩的博客把公式渲染成图片（`latex.php`），图片的 alt 就是 LaTeX 源码，这里转回公式再渲染。
- **AI 实验室**（DeepMind、Epoch AI、Transformer Circuits、Hazy Research）
  - RSS 只有摘要或没有 RSS，从文章页抓全文。
  - **交互图表**：Transformer Circuits（D3）和 Epoch AI 的图由网页脚本绘制。构建时用无头 Chromium 打开原文，等图画完后处理：Epoch AI 的图是单个 SVG，直接导出为矢量图（内联样式，深灰色跟随阅读器主题、深色模式可读，图内标签翻译成中文）；其他图逐张截图（WebP，裁掉空白边）。图注保留为文字并翻译，图下附「查看交互版」链接。截图存在 `data/snapshots/`，随网页发布；重新渲染后不再被引用的旧文件会自动删除（`rssbuild/snapshots.py`）。DeepMind 只收研究文章，过滤掉 Gemini、Genie 等产品发布。Transformer Circuits 每篇论文很长，从最新 6 篇开始；公式（`<d-math>`）预渲染。
- **GPU 与加速器**（Chips and Cheese、NVIDIA Technical Blog、Colfax Research、Tri Dao、gau-nernst、Irrational Analysis、More Than Moore）
  - 芯片微架构评测（Chips and Cheese），CUDA / CUTLASS / Tensor Core 内核优化（NVIDIA、Colfax、Tri Dao、gau-nernst），半导体产业与公司分析（Irrational Analysis、Ian Cutress）。每个一个订阅源，从最新 10 篇开始。
  - NVIDIA 技术博客大部分是产品和平台宣传，这里只收带 CUDA、CUTLASS、cuBLAS、NVFP4、推理性能等分类的文章（`category`），再按标题去掉 Kubernetes、Agent、机器人、游戏、MLPerf 等。More Than Moore 去掉展会快讯。
  - SemiAnalysis 几乎全是付费文章，RSS 里只有开头，未收录。
- **播客文字稿**（Dwarkesh Podcast、Conversations with Tyler、80,000 Hours Podcast）
  - 每档节目一个订阅源。Dwarkesh 从最新 10 期开始，另两档从最新 6 期开始。
- **投资**（Howard Marks、Aswath Damodaran、Morgan Housel、Nick Maggiulli、Ben Carlson）
  - 每人一个订阅源，从最新 10 篇开始。Howard Marks 的备忘录去掉了文末的法律声明；Ben Carlson 去掉赞助和播客帖，Elm Wealth 去掉媒体采访转载。
  - 进阶：Cliff Asness（AQR）、Verdad、Alpha Architect（因子与量化研究）、Elm Wealth（仓位与决策）、Joe Wiggins（行为金融）。
- 添加博客或播客：在 `rssbuild/sites.py` 的 `FEEDS` 里加一行 `feed(...)`。

**质量筛选**：只收有全文、原创的文章。
- 只有摘要加 PDF 链接的论文页和 System Card 不放进订阅源（OpenAI、Anthropic）。
- Substack 付费文章在 RSS 里只有开头，这类不收。
- 产品发布、招聘、新书和活动公告、赞助和媒体采访转载，按各源的标题规则过滤（见 `rssbuild/sites.py` 的 `reject`、`min_chars`）。
- 过滤掉的条目仍留在缓存里，改规则即可恢复。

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
uv run playwright install chromium           # 交互图表截图用的浏览器
DEEPSEEK_API_KEY=sk-... uv run build.py      # 更新缓存并生成 public/
uv run build.py --no-fetch                   # 只用缓存重新生成订阅源
uv run build.py --only kexue                 # 只处理一个源：kexue / anthropic / openai / ahead-of-ai / lilianweng / terence-tao / dwarkesh / …（见 `rssbuild/sites.py`）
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
  sites.py            全文博客与播客文字稿（每个站点一个订阅源）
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
