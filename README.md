<div align="center">

<img src="assets/logo.svg" width="128" alt="Inkflow logo">

# Inkflow 墨流

**Long-form writing worth reading closely, as full-text Chinese feeds in your reader**

AI labs, researchers' blogs, GPU engineering, podcast transcripts and investment memos: fetched in full, math pre-rendered, translated into Chinese, updated daily.

[![build feeds](https://github.com/wianger/inkflow/actions/workflows/build.yml/badge.svg)](https://github.com/wianger/inkflow/actions/workflows/build.yml)
![feeds](https://img.shields.io/badge/feeds-37-c8372d)
![python](https://img.shields.io/badge/python-3.11+-3776ab)
[![license](https://img.shields.io/badge/license-MIT-2b2b2b)](LICENSE)

[Subscribe page](https://wianger.github.io/inkflow/) ·
[All feeds (OPML)](https://wianger.github.io/inkflow/feeds.opml) ·
[Feeds](#-feeds) ·
[Deploy your own](#-deploy-your-own) ·
[中文](README.zh-CN.md)

</div>

---

## ✨ Features

- **Full text**: when a feed only has summaries, the article page is fetched; sites without a feed are crawled from their sitemap or index pages.
- **Chinese translation**: English articles are translated with DeepSeek. The title is in Chinese; the original title opens the article, linked to the source. Code, math and charts never go to the model.
- **Math**: LaTeX is rendered to MathML at build time with KaTeX, so it shows without MathJax in the reader and stays crisp in dark mode.
- **Charts**: OpenAI's Vega-Lite charts are rendered to SVG; Epoch AI's charts are exported as vector graphics with translated labels; other script-drawn figures are captured with a headless browser.
- **Quality filter**: paywalled previews, abstract-only paper pages, product launches, job posts and event notices are left out. Only original full-text writing stays.
- **No server**: GitHub Actions builds daily, GitHub Pages hosts. Only new articles are processed, so translation costs little.
- **Reading**: ships a NetNewsWire theme, 铅字 ("Letterpress"): PingFang for Chinese, Times for Latin text, STIX Two Math for formulas.

## 📡 Feeds

**Subscribe to everything**: download [`feeds.opml`](https://wianger.github.io/inkflow/feeds.opml) and import it in NetNewsWire (iPhone: Settings → Import Subscriptions; Mac: File → Import Subscriptions). Feeds land in folders by the groups below. Or add single feeds from the "Feed" column.

<!-- feeds:start -->

### AI labs

| Source | What | Feed |
|---|---|---|
| [Anthropic Research](https://www.anthropic.com/research) | Research and engineering posts (no official feed) | [`anthropic-research.xml`](https://wianger.github.io/inkflow/anthropic-research.xml) |
| [OpenAI Research](https://openai.com/research/index/) | Research posts, interactive charts rebuilt as SVG | [`openai-research.xml`](https://wianger.github.io/inkflow/openai-research.xml) |
| [Google DeepMind Blog](https://deepmind.google/blog/) | Research posts, without product launches | [`deepmind.xml`](https://wianger.github.io/inkflow/deepmind.xml) |
| [Thinking Machines · Connectionism](https://thinkingmachines.ai/blog/) | Connectionism research blog (no official feed) | [`thinking-machines.xml`](https://wianger.github.io/inkflow/thinking-machines.xml) |
| [Epoch AI](https://epoch.ai/) | AI compute and trends, charts as vector graphics | [`epoch-ai.xml`](https://wianger.github.io/inkflow/epoch-ai.xml) |
| [Transformer Circuits](https://transformer-circuits.pub/) | Anthropic interpretability papers in full | [`transformer-circuits.xml`](https://wianger.github.io/inkflow/transformer-circuits.xml) |
| [Hazy Research](https://hazyresearch.stanford.edu/blog) | Stanford Hazy Research (no official feed) | [`hazy-research.xml`](https://wianger.github.io/inkflow/hazy-research.xml) |
| [AI Futures Project](https://blog.ai-futures.org/) | AI timelines forecasts and policy research from the AI 2027 team | [`ai-futures-project.xml`](https://wianger.github.io/inkflow/ai-futures-project.xml) |

### Researchers' blogs

| Source | What | Feed |
|---|---|---|
| [科学空间\|Scientific Spaces](https://spaces.ac.cn/) | Su Jianlin, in Chinese, math pre-rendered | [`kexue.xml`](https://wianger.github.io/inkflow/kexue.xml) |
| [Lil'Log](https://lilianweng.github.io/) | Lilian Weng's long-form surveys | [`lilianweng.xml`](https://wianger.github.io/inkflow/lilianweng.xml) |
| [Sander Dieleman](https://sander.ai/) | Diffusion and generative models | [`sander-dieleman.xml`](https://wianger.github.io/inkflow/sander-dieleman.xml) |
| [Francis Bach · Machine Learning Research Blog](https://francisbach.com/) | Machine learning theory and optimization | [`francis-bach.xml`](https://wianger.github.io/inkflow/francis-bach.xml) |
| [Gregory Gundersen](https://gregorygundersen.com/) | Statistics and ML derivations | [`gregory-gundersen.xml`](https://wianger.github.io/inkflow/gregory-gundersen.xml) |
| [Andrej Karpathy](https://karpathy.bearblog.dev/) | Karpathy's blog | [`karpathy.xml`](https://wianger.github.io/inkflow/karpathy.xml) |
| [陶哲轩 · What's new](https://terrytao.wordpress.com/) | Mathematics research and notes, without notices | [`terence-tao.xml`](https://wianger.github.io/inkflow/terence-tao.xml) |
| [Ahead of AI](https://magazine.sebastianraschka.com/) | Sebastian Raschka on LLM research | [`ahead-of-ai.xml`](https://wianger.github.io/inkflow/ahead-of-ai.xml) |
| [Interconnects](https://www.interconnects.ai/) | Nathan Lambert on post-training and open models | [`interconnects.xml`](https://wianger.github.io/inkflow/interconnects.xml) |

### GPUs and accelerators

| Source | What | Feed |
|---|---|---|
| [Chips and Cheese](https://chipsandcheese.com/) | CPU / GPU microarchitecture deep dives and interviews | [`chips-and-cheese.xml`](https://wianger.github.io/inkflow/chips-and-cheese.xml) |
| [NVIDIA Technical Blog · GPU 编程](https://developer.nvidia.com/blog/) | Only CUDA, CUTLASS, NVFP4 and other GPU programming posts | [`nvidia-technical-blog.xml`](https://wianger.github.io/inkflow/nvidia-technical-blog.xml) |
| [Colfax Research](https://research.colfax-intl.com/) | CUTLASS and FlashAttention kernel optimization | [`colfax-research.xml`](https://wianger.github.io/inkflow/colfax-research.xml) |
| [Tri Dao](https://tridao.me/blog/) | FlashAttention, Mamba and hardware-aware algorithms | [`tri-dao.xml`](https://wianger.github.io/inkflow/tri-dao.xml) |
| [gau-nernst's blog](https://gau-nernst.github.io/) | Hands-on Blackwell kernels (tcgen05, TMA) | [`gau-nernst.xml`](https://wianger.github.io/inkflow/gau-nernst.xml) |
| [vLLM Blog](https://vllm.ai/blog) | vLLM inference engine: speculative decoding, disaggregated serving, KV cache, kernels | [`vllm-blog.xml`](https://wianger.github.io/inkflow/vllm-blog.xml) |
| [LMSYS Org Blog](https://www.lmsys.org/blog/) | SGLang and Miles: serving optimizations, RL infrastructure | [`lmsys.xml`](https://wianger.github.io/inkflow/lmsys.xml) |

### Podcast transcripts

| Source | What | Feed |
|---|---|---|
| [Dwarkesh Podcast](https://www.dwarkesh.com/) | Long interviews on AI, history and science | [`dwarkesh.xml`](https://wianger.github.io/inkflow/dwarkesh.xml) |
| [Conversations with Tyler](https://conversationswithtyler.com/) | Tyler Cowen's interviews | [`conversations-with-tyler.xml`](https://wianger.github.io/inkflow/conversations-with-tyler.xml) |
| [80,000 Hours Podcast](https://80000hours.org/podcast/) | The world's most pressing problems and careers | [`80000-hours.xml`](https://wianger.github.io/inkflow/80000-hours.xml) |

### Investing

| Source | What | Feed |
|---|---|---|
| [Howard Marks · Memos](https://www.oaktreecapital.com/insights/memos) | Oaktree memos (no official feed) | [`howard-marks.xml`](https://wianger.github.io/inkflow/howard-marks.xml) |
| [Musings on Markets](https://aswathdamodaran.blogspot.com/) | Aswath Damodaran on valuation | [`damodaran.xml`](https://wianger.github.io/inkflow/damodaran.xml) |
| [Morgan Housel](https://www.collaborativefund.com/blog/authors/morgan/) | The psychology of money | [`morgan-housel.xml`](https://wianger.github.io/inkflow/morgan-housel.xml) |
| [Of Dollars And Data](https://ofdollarsanddata.com/) | Nick Maggiulli, personal finance with data | [`of-dollars-and-data.xml`](https://wianger.github.io/inkflow/of-dollars-and-data.xml) |
| [A Wealth of Common Sense](https://awealthofcommonsense.com/) | Ben Carlson on market history | [`a-wealth-of-common-sense.xml`](https://wianger.github.io/inkflow/a-wealth-of-common-sense.xml) |
| [Cliff's Perspectives · AQR](https://www.aqr.com/Insights/Perspectives) | Cliff Asness on factor investing (advanced) | [`aqr-perspectives.xml`](https://wianger.github.io/inkflow/aqr-perspectives.xml) |
| [Verdad Research](https://verdadcap.com/archive) | Quantitative value research (advanced) | [`verdad.xml`](https://wianger.github.io/inkflow/verdad.xml) |
| [Alpha Architect](https://alphaarchitect.com/blog/) | Factor research, explained (advanced) | [`alpha-architect.xml`](https://wianger.github.io/inkflow/alpha-architect.xml) |
| [Elm Wealth](https://elmwealth.com/) | Position sizing and decisions (advanced) | [`elm-wealth.xml`](https://wianger.github.io/inkflow/elm-wealth.xml) |
| [Behavioural Investment](https://behaviouralinvestment.com/) | Joe Wiggins on behavioural finance (advanced) | [`behavioural-investment.xml`](https://wianger.github.io/inkflow/behavioural-investment.xml) |

<!-- feeds:end -->

<details>
<summary><b>Coverage and filtering rules</b></summary>

**Coverage**: each source starts from its latest articles and keeps accumulating. Feeds have no size limit: every article ever published stays in its feed.

**Original full text only**:
- Abstract-plus-PDF paper pages and system cards are left out (OpenAI, Anthropic).
- Paid Substack posts carry only their opening in RSS and are left out.
- Product launches, job posts, book and event notices, sponsored posts and media reposts are filtered by per-source title rules (`reject` in `rssbuild/sites.py`); articles with too little text are left out (`min_chars`, measured on the original before translating, so nothing is translated in vain).
- The NVIDIA blog is filtered by post category (`category`), keeping GPU programming and performance.
- The vLLM and LMSYS blogs skip day-0 model support notes, version release announcements, event recaps and partnership announcements.
- Articles dropped by a title rule are deleted from the cache; after the rule is relaxed, those still among the feed's newest items are fetched and translated again. Articles left out for being too short or empty keep a record with the reason; after lowering `min_chars`, bump the site's `rev` to reconsider them.

**Not included**: SemiAnalysis is almost entirely paywalled. `*.substack.com` addresses such as Irrational Analysis and More Than Moore refuse GitHub Actions. Sites behind a login (Xueqiu, Zhihu) are not fetched.

</details>

## ⚙️ How it works

```mermaid
flowchart LR
    A[Source RSS / sitemap / index pages] --> B[Fetch full text]
    B --> C[Strip page chrome<br/>fix links and lazy images]
    C --> D[Math: KaTeX → MathML<br/>Charts: SVG / snapshots]
    D --> E[DeepSeek translation<br/>code, math, charts kept out]
    E --> F[(data/articles cache)]
    F --> G[Atom feeds + OPML]
    G --> H[GitHub Pages]
```

- **Schedule**: GitHub Actions runs daily at 08:17 Beijing time, with a fallback run at 14:47. Pushes and manual `build feeds` runs trigger it too.
- **Incremental**: processed articles are cached in `data/articles/<feed>/`, one JSON file per article, committed back by Actions. Only new articles are fetched and translated.
- **Retries**: an article that fails to fetch or translate is retried after 1, 2, 4, 8, then every 14 days. Only network errors, 429 and 5xx are retried within a run. An article that is left out (title rule, empty page, too short) is recorded with the reason and never retried; bumping the site's `rev` reconsiders it. If one site is unreachable, only that site is skipped.
- **Build report**: each run's page on GitHub Actions lists, per feed, the articles added and the ones that failed, and the translation model that answered.

<details>
<summary><b>How the hard parts are handled</b></summary>

- **Math**: MathJax-style `\( \)` and `$$ $$` are rendered to MathML at build time, including Scientific Spaces' auto-numbering, `\eqref` references and the author's macros. KaTeX MathML already in a page is kept. Terence Tao's blog renders formulas as images (`latex.php`) whose alt text is the LaTeX source; they are turned back into formulas. Distill-style `<d-math>` (Transformer Circuits) is converted as well.
- **OpenAI's interactive charts**: drawn with Vega-Lite in the browser. The chart specs are pulled from the page data and rendered to static SVG with the site's palette; wide charts scroll sideways on phones. Videos show as a poster linking to the player.
- **Script-drawn figures**: a headless Chromium opens the article and waits for the figures. Epoch AI's charts are single SVGs and are exported as vector graphics, with inlined styles, dark ink that follows the reader's theme and labels translated into Chinese. Other figures (e.g. Transformer Circuits' D3 figures) are captured one by one (AVIF, margins trimmed) with a link to the original. Snapshots are published with the site; ones no longer referenced are deleted.
- **Translation**: the model never sees HTML. Each paragraph, list item or table cell becomes one text segment; inline formatting becomes numbered markers (`<t3>link text</t3>`) and code, math and images empty ones (`<t4/>`). Segments go out as a JSON array in parallel batches, with a glossary per feed group. Every reply is checked (same markers, nested the same way, Chinese where the source was English prose); failed segments are retried one by one, and if any still fails, the whole article fails and is retried later. A half-translated article is never published.
- **Publish only translated articles**: readers usually keep the first version they see, so an untranslated article stays in the cache until its translation is done.

</details>

## 📱 Reader setup

### NetNewsWire: the 铅字 theme

| | Chinese | Latin | Math |
|---|---|---|---|
| **铅字** | PingFang (system) | Times New Roman (system) | STIX Two Math (self-hosted) |

Open the [subscribe page](https://wianger.github.io/inkflow/) in Safari on your iPhone, tap "安装『铅字』", then pick it under Settings → Article Theme in NetNewsWire.

- Body fonts are system fonts, so nothing is downloaded while reading.
- The Latin font is limited to Latin characters with `unicode-range`, so curly quotes and dashes stay full-width in PingFang.
- Dark mode supported; wide formulas scroll sideways.

### Fluent Reader

Fluent Reader has no custom themes ([issue #335](https://github.com/yang991178/fluent-reader/issues/335)). Open any article, choose **⋯ → Font → Times New Roman**; Chinese falls back to the system font (PingFang on macOS, Microsoft YaHei on Windows). Fluent Reader is Chromium-based and shows MathML directly.

## 🚀 Deploy your own

1. Fork this repository.
2. Add `DEEPSEEK_API_KEY` under Settings → Secrets and variables → Actions.
3. Run `build feeds` once from the Actions tab; it creates the `gh-pages` branch.
4. Under Settings → Pages, set Source to **Deploy from a branch**, branch `gh-pages`, folder `/ (root)`.
5. Open `https://<user>.github.io/<repo>/` and import the OPML or pick feeds.
6. (Recommended) GitHub's scheduled runs are often hours late and now and then skipped. Create a daily job at 08:20 (Asia/Shanghai) on [cron-job.org](https://cron-job.org/) to start the build; the workflow's two schedules stay as a fallback. A run with nothing new costs almost nothing.
   - URL: `https://api.github.com/repos/<user>/<repo>/actions/workflows/build.yml/dispatches`
   - Method: `POST`, body: `{"ref":"main"}`
   - Headers: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`

   Use a fine-grained GitHub token limited to this repository, with `Actions: Read and write`.

## 🛠 Development

Requires Python 3.14+, [uv](https://docs.astral.sh/uv/) and Node.js 24.

```bash
npm ci                                       # KaTeX (math), Vega (charts)
uv run playwright install chromium           # headless browser for figures
DEEPSEEK_API_KEY=sk-... uv run build.py      # update caches and write public/
uv run build.py --no-fetch                   # regenerate feeds from the cache only
uv run build.py --only lilianweng            # update one feed
uv run build.py --dry-run lilianweng -n 5    # try a feed: no translation, nothing saved
uv run build.py --readme                     # regenerate the feed tables in both READMEs
uv run pytest                                # tests
uv run ruff check . && uv run ruff format .  # lint and format
uv run ty check                              # type check
```

| Variable | Meaning | Default |
|---|---|---|
| `DEEPSEEK_API_KEY` | API key for translation; without it nothing is translated | — |
| `DEEPSEEK_MODEL` | Translation model | `deepseek-flash` |
| `MAX_NEW` | Max new articles per feed per run | `40` |
| `FEED_BASE_URL` | Public URL of feeds, fonts and snapshots | `http://localhost:8000` |

To reprocess a site's articles (say, after changing its cleanup rules), bump its `rev` in `rssbuild/sites.py`; for a single article, delete its file under `data/articles/<feed>/`.

### Adding a feed

Every feed is one entry in `FEEDS` in `rssbuild/sites.py`:

```python
feed("tri-dao", "Tri Dao", "https://tridao.me/blog/", GPUS,          # file name, title, home page, group
     "FlashAttention、Mamba 与硬件友好的算法",                           # one line in Chinese (subscribe page)
     "FlashAttention, Mamba and hardware-aware algorithms",           # one line in English (README)
     Site("Tri Dao", "https://tridao.me/feed.xml", math=True, dollars=True)),  # author, feed URL, options
```

| `Site` option | Effect |
|---|---|
| `lister` | Without a feed: a function listing the articles, e.g. `list_page(index, link_prefix)` |
| `selector` / `extract` | Take the body from the article page: the largest `selector` match, or a custom function |
| `fetch` | A site-specific function returning the finished body (OpenAI) |
| `date` | Where the page writes its date, when it has no date markup |
| `accept` / `category` / `reject` | Filter by link, feed category, title |
| `min_chars` | Leave out articles with less text (original, before translating) |
| `drop` / `cut` | Remove page components; cut from a given paragraph on (e.g. legal disclaimers) |
| `math` / `dollars` | Render LaTeX; `dollars` also reads `$...$` as math (off for sites that write prices) |
| `snapshot` / `snapshot_svg` | Script-drawn figures via headless browser: screenshot, or export SVG |
| `limit` | Only look at the newest N listed (`None`: all) |
| `translate` | `False` for sources already in Chinese |
| `rev` | Bump to reprocess this site's cached articles |

Try it with `uv run build.py --dry-run <name>`: it lists what passes the filters and shows, per article, the length, formulas, images, code blocks and any TeX left unrendered. Then run `uv run build.py --readme` to add it to the tables here (a test fails if you forget).

### Layout

```
build.py              entry point: update feeds → Atom, OPML, theme, subscribe page, build report
rssbuild/
  sites.py            every feed, the fetch → clean → translate pipeline, listers
  openai.py           OpenAI Research: page parsing, Vega chart rebuilding
  snapshots.py        headless browser: figure snapshots and SVG export
  mathml.py           LaTeX → MathML (numbering, references, macros)
  translate.py        DeepSeek translation (segments, markers, validation, glossaries)
  common.py           article cache, fetching, HTML cleanup, Atom output, build report
  dom.py              HTML tree helpers (selectolax)
  tex2mml.mjs         KaTeX batch renderer (called by mathml.py)
  vega2svg.mjs        Vega-Lite → SVG (called by openai.py)
theme/                NetNewsWire theme 铅字
fonts/                self-hosted fonts (published with Pages)
assets/               logo
data/articles/        article cache, one JSON file per article (committed by Actions)
data/snapshots/       figure snapshots (committed by Actions)
tests/                unit tests
```

## 🙏 Acknowledgements

[KaTeX](https://katex.org/) · [Vega](https://vega.github.io/) · [Playwright](https://playwright.dev/) · [selectolax](https://github.com/rushter/selectolax) · [niquests](https://github.com/jawah/niquests) · [DeepSeek](https://www.deepseek.com/) · [NetNewsWire](https://netnewswire.com/) · [STIX Two](https://www.stixfonts.org/) · [uv](https://docs.astral.sh/uv/)

And thanks to every author who keeps writing long-form.

## 📄 License

- Code: [MIT](LICENSE).
- Fonts: STIX Two Math, SIL Open Font License 1.1 (see `fonts/`).
- Articles: the articles in the feeds and their translations belong to their original authors, for personal reading only; please don't redistribute or use them commercially. If you are an author and want your work removed, please open an issue.
