# 全文 RSS：科学空间、Anthropic Research、Ahead of AI

用 GitHub Actions 每 4 小时生成一次全文 Atom 源，并发布到 GitHub Pages：

| 源 | 做了什么 |
|---|---|
| `kexue.xml` | 科学空间原 RSS 只有摘要 → 抓取全文；LaTeX 用 KaTeX 预渲染成 **MathML**（阅读器无需 MathJax），自动编号、`\eqref` 引用、作者的 `\newcommand` 宏都已处理 |
| `anthropic-research.xml` | 官方无 RSS → 从 sitemap + `/research` 列表页收集 `anthropic.com/research/*` 下全部文章（含 Engineering，排除 `/research/team/*`），用 **DeepSeek** 翻译成中文（代码块不送翻译，原样保留）；源中包含全部文章 |
| `ahead-of-ai.xml` | Sebastian Raschka 的 Substack，RSS 自带全文 → 清理 Substack 组件后翻译成中文（从现有 RSS 的 20 篇开始累积） |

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

## NetNewsWire 主题

`theme/common/` 是公共样式与模板，`theme/<名称>/fonts.css` 只定义字体；构建时拼接打包为 `public/<名称>.nnwtheme.zip`。
主题包不能内置字体，自托管字体放在 `fonts/`、随 Pages 发布，`fonts.css` 里的 `__FONT_BASE__` 在构建时替换成站点地址。

| 主题 | 中文 | 西文 | 公式 |
|---|---|---|---|
| 铅字 `qianzi` | 系统宋体 Songti SC，兜底思源宋体（Google Fonts） | Latin Modern Roman | Latin Modern Math |
| 墨楷 `mokai` | 系统楷体 Kaiti SC / STKaiti，兜底霞鹜文楷（jsDelivr） | Times New Roman（系统自带，`local()`） | STIX Two Math |

西文字体用 `unicode-range` 限定在西文字符，弯引号、破折号等仍由中文字体显示，保持全角。
在手机上打开 `https://<用户名>.github.io/<仓库名>/`，点「安装」链接（`netnewswire://theme/add?url=…`），然后在 设置 → 文章主题 中选择。

字体许可：Latin Modern — GUST Font License；STIX Two — SIL OFL 1.1（见 `fonts/`）。
