# bggg-creator-image2psd

中文 | [English](./README_EN.md)

`bggg-creator-image2psd` 是一个 Agent skill，用来把一张或多张栅格图片整理成可编辑的分层 PSD。它适合海报拆层、产品场景拆图、AI 生图元素组装、白底转透明、颜色聚类拆层，以及“把图片拆成若干个 Photoshop 可移动图层”的工作流。

任何能跑命令、能看图的 Agent 都能用（Claude Code、Codex、Gemini CLI / Antigravity、Trae、Qoder、Cursor、Windsurf、Kiro、Grok 等），macOS / Windows / Linux 通用。内置纯 Python PSD writer，不依赖 Photoshop、ImageMagick、Wand 或 `psd-tools`。

## 能做什么

- 单张海报一键拆层：背景自动补齐、主体抠出、卡片/胶囊/色块独立成层、纯色大字和线稿单独成层、文字变成 Photoshop 原生文字层（自动匹配本机字体、字号、颜色），按版块放进图层组。一张海报从拿到图到交付约 3 分钟。
- 把多张图片或可编辑文字层组装成 PSD，保留图层名和透明通道，导出合成预览 PNG 和全画布透明 PNG 图层。
- 把单张平面图按颜色聚类拆成多个图层。
- 每次任务自动使用 `projects/YYYYMMDD_slug/` 保存源图、过程图、PSD、预览和检查图。

## 安装

克隆后运行安装脚本，它会把本 skill 链接到本机已安装的各个 Agent 的 skills 目录（Grok 写一个桥接文件）：

```bash
git clone https://github.com/binggandata/bggg-skills.git
python3 bggg-skills/bggg-creator-image2psd/install.py --setup
```

Windows（PowerShell）：

```powershell
git clone https://github.com/binggandata/bggg-skills.git
py -3 bggg-skills\bggg-creator-image2psd\install.py --setup
```

- `--setup` 顺便把依赖装好：Python 包装进独立环境（macOS/Linux `~/.local/share/bggg-skills`，Windows `%LOCALAPPDATA%\bggg-skills`）。不加也行，第一次使用时会自动装。写 PSD 文字层的 ag-psd 已内置在 `scripts/vendor/`，不用 npm。
- `--list` 只看会链接到哪里，`--all` 连同家目录下其他 `~/.<agent>/skills` 目录一起链接，`--to DIR` 指定任意目录，`--remove` 撤销。
- Windows 不能建符号链接时自动改用目录联接（junction），再不行就复制一份。
- 占用空间：macOS 约 130 MB（Python 环境，文字识别和抠图用系统自带的）；Windows/Linux 约 430 MB，多出来的是识别引擎 135 MB 和抠图模型 170 MB，第一次用到时才下载。
- 需要 Python 3.9+。写原生文字层要用 Node.js：电脑上没有时会自动下载官方 Node（约 25 MB，占 120 MB），下载不了才退回像素文字。
- 装好后跑一次自检：`python3 scripts/run.py selfcheck.py`（Windows：`py -3 scripts\run.py selfcheck.py`），它会画一张小海报走完识别、抠图、出 PSD，输出耗时和问题。
- 文字识别和抠图：macOS 用系统 Vision；Windows/Linux 第一次用时自动安装 RapidOCR，下载 ISNet 抠图模型（178 MB，GitHub 失败时自动换国内镜像）。

## 在 Agent 里使用

直接对 Agent 说：

```text
用 bggg-creator-image2psd 把这张海报拆成分层 PSD，文字要能改。
```

Agent 会按 SKILL.md 的快速流程走：`prep`（识别文字、抠主体、出带坐标网格的总览图和 spec 草稿）→ 看图改 spec → `build`（出 PSD、预览、检查图）→ 看检查图返修 → 交付。

```bash
python3 scripts/run.py prep poster.png                          # Windows: py -3 scripts\run.py ...
python3 scripts/run.py build projects/20261210_poster/spec.json
python3 scripts/run.py photoshop projects/20261210_poster/output.psd   # 可选：装了 Photoshop 时用它打开验收
```

多张图可以一次传进去：`run.py prep a.png b.png …`、`run.py build p1/spec.json p2/spec.json …`，会自动并行。

需要先生成元素再组装时，让 Agent 用它自己的生图能力（如 Codex 的 imagegen）出背景、主体、装饰，再用 `assemble` 组装。

## 命令行用法

初始化一个项目目录：

```bash
python3 bggg-creator-image2psd/scripts/init_project.py lifestyle_product \
  --source input.png
```

从 manifest 组装 PSD：

```bash
python3 bggg-creator-image2psd/scripts/run.py assemble \
  --manifest bggg-creator-image2psd/projects/20260503_lifestyle_product/manifest.json
```

直接组装多张图片，第一张作为背景：

```bash
python3 bggg-creator-image2psd/scripts/run.py assemble bg.png logo.png title.png \
  --first-is-background \
  --names "Background,Logo,Title" \
  --output output.psd \
  --save-layers layers
```

把单张平面图按颜色拆层：

```bash
python3 bggg-creator-image2psd/scripts/run.py split-colors poster.png \
  --output poster-color-layers.psd \
  --num-colors 10 \
  --ignore-color white \
  --save-layers poster-color-layers
```

## Manifest 示例

图层顺序是从底到顶。

```json
{
  "canvas": {
    "width": 1200,
    "height": 1600,
    "composite_background": "#ffffff"
  },
  "output": "output.psd",
  "preview": "output.preview.png",
  "save_layers_dir": "psd_full_canvas_layers",
  "zip_layers": "psd_full_canvas_layers.zip",
  "layers": [
    {
      "name": "Background",
      "file": "layer_sources/background.png",
      "fit": "cover",
      "remove_background": "none"
    },
    {
      "name": "Subject",
      "file": "layer_sources/subject.png",
      "remove_background": "white-preserve"
    },
    {
      "name": "Title",
      "type": "text",
      "text": "Event Title",
      "x": 80,
      "y": 120,
      "font_size": 76,
      "color": "#1c1712",
      "max_width": 960
    }
  ]
}
```

## 去底模式

- `none`：保持原图。
- `white`：把白色背景转透明。
- `white-preserve`：白底转透明，同时保留白色/浅色主体结构。
- `corner`：采样四角作为背景色。
- `color`：使用图层配置里的指定背景色。

## 项目输出结构

每次真实任务都会放在：

```text
bggg-creator-image2psd/projects/YYYYMMDD_slug/
├── original_reference.png
├── manifest.json
├── layer_sources/
├── psd_full_canvas_layers/
├── imagegen_assets/
├── diagnostics/
├── output.psd
├── output.preview.png
├── psd_full_canvas_layers.zip
└── process_notes.md
```

运行产物默认被 Git 忽略。开源仓库只保留 `projects/.gitkeep`。

## 注意事项

- Manifest 的 text 图层支持直接改字，并使用本机已安装字体。安装与 OCR 操作见 [可编辑文字](references/editable-type.md)。
- 从单张平面图做语义拆层时，结果一定是近似的；如果要高度可编辑，最好提供或生成独立元素图。
- 如果用户要求相对位置不变，优先输出全画布透明 PNG 图层，Photoshop 中每层放在 `(0, 0)` 即可对齐。

## License

MIT
