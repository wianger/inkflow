# 全文 RSS：科学空间 + Anthropic Research（中文）

用 GitHub Actions 每 4 小时生成一次全文 Atom 源，并发布到 GitHub Pages：

| 源 | 做了什么 |
|---|---|
| `kexue.xml` | 科学空间原 RSS 只有摘要 → 抓取全文；LaTeX 用 KaTeX 预渲染成 **MathML**（阅读器无需 MathJax），自动编号、`\eqref` 引用、作者的 `\newcommand` 宏都已处理 |
| `anthropic-research.xml` | 官方无 RSS → 从 sitemap + `/research` 列表页收集 `anthropic.com/research/*` 下全部文章（含 Engineering，排除 `/research/team/*`），用 **DeepSeek** 翻译成中文（代码块不送翻译，原样保留）；源中包含全部文章 |

已处理的文章缓存在 `data/*.json`（由 Actions 自动提交），只有新文章才会抓取和翻译。

## 部署

1. 仓库 Settings → Secrets and variables → Actions：添加 `DEEPSEEK_API_KEY`
2. Settings → Pages → Source 选 **GitHub Actions**
3. Actions 页手动运行一次 `build feeds`
4. 在阅读器中订阅 `https://<用户名>.github.io/<仓库名>/kexue.xml` 和 `.../anthropic-research.xml`

## 本地运行

```bash
npm ci
DEEPSEEK_API_KEY=sk-... uv run build.py      # 更新缓存并生成 public/
uv run build.py --no-fetch                   # 只用缓存重新生成源
uv run build.py --only kexue                 # 只处理一个源
```

环境变量：`DEEPSEEK_MODEL`（默认 `deepseek-chat`）、`MAX_NEW`（每次最多新增翻译篇数，默认 40）、`FEED_BASE_URL`。

想重新处理某篇文章（比如改了公式渲染或提示词）：从 `data/*.json` 中删掉对应条目再运行。

## 添加新的源

参照 `rssbuild/kexue.py` / `rssbuild/anthropic.py` 写一个模块（`NAME`、`TITLE`、`SITE`、`update(cache)`），在 `build.py` 里登记即可。`render_math()` 和 `translate_article()` 可以直接复用。

## NetNewsWire 主题「铅字」

`theme/Qianzi.nnwtheme`：中文宋体（系统 Songti SC，没有则按需加载思源宋体 Noto Serif SC），西文与公式用 Latin Modern（`fonts/`，GUST Font License），1.85 倍行距，宽公式可横向滑动，支持深色模式。
主题包不能内置字体，所以字体随 Pages 一起发布，样式表里的 `__FONT_BASE__` 在构建时替换成站点地址。
构建时打包到 `public/Qianzi.nnwtheme.zip`。在手机上打开 `https://<用户名>.github.io/<仓库名>/`，点「安装」链接（`netnewswire://theme/add?url=…`）即可导入，然后在 设置 → 文章主题 中选择它。
