---
name: bggg-creator-image2psd
description: >
  把一张或多张图片整理成 PSD 图层文件的创作与转换 skill。当用户需要 image2psd、图片转 PSD、
  多张图片拼成 PSD、海报/设计稿拆成多个图层、白底转透明、颜色聚类拆层、把 AI 生图结果拆成元素图再合成 PSD、
  或希望输出 layered PSD、可修改文字的 Photoshop 原生文字图层或分层文件时，应该使用此 skill。
  任何能跑命令、能看图的 Agent 都能用（Claude Code、Codex、Gemini/Antigravity、Trae、Cursor 等），
  macOS / Windows / Linux 通用；单张海报拆层走快速流程，目标 3 分钟内交付。
---

# BGGG Creator Image2PSD

把平面图拆成可编辑的分层 PSD：背景补齐、主体抠出、卡片/胶囊等形状独立、大字和线稿单独成层、文字变成 Photoshop 原生文字层（真字体、可改字），并按版块放进图层组。也能把多张素材按 manifest 组装成 PSD。不依赖 Photoshop。

## 怎么运行

所有命令都经由 `scripts/run.py` 启动，它会自己准备环境（第一次约 1 分钟，之后秒开）：

- macOS / Linux：`python3 <skill>/scripts/run.py <命令>`
- Windows：`py -3 <skill>\scripts\run.py <命令>`（没有 `py` 就用 `python`）

`<skill>` 是本 SKILL.md 所在文件夹。需要 Python 3.9+。原生文字层用 Node.js 写，电脑上没有时 run.py 会自动下载官方 Node；下载失败才退回像素文字。新电脑上第一次用，先跑 `run.py selfcheck.py` 自检。文字识别和抠图：macOS 用系统自带的 Vision，Windows/Linux 第一次用时自动装 RapidOCR 并下载抠图模型（178 MB）。可以提前跑 `setup` 一次装好。

## 单张海报快速流程（目标 3 分钟）

时间都花在看图和写 spec 上，脚本本身只要十几秒。**不要读脚本源码，不要自己写 Python 拆图，不要逐个放大元素**：看一次 overview，写一次 spec，看一次 check，最多返修一轮。

1. **prep**：`run.py prep 原图.png`（约 3 秒）。在 `projects/YYYYMMDD_名字/` 下生成：
   - `overview.jpg`：原图加 50 px 坐标网格、带编号的文字识别框（绿色）、主体轮廓（品红）。
   - `spec.json`：草稿，已经列好 背景 / 主体 / 每行文字。
   - `ocr.json`：识别到的文字和坐标。
2. **看 overview.jpg 一次，改 spec.json**。图层按从底到顶排列，每层写 `group` 归入图层组（`"场景01/标签"` 表示子组）：
   - 改错字。删掉误识别的行。漏识别的文字按网格补一个框。识别把两段（如编号和标签）连成一行时，拆成两层。
   - 加形状层：卡片、胶囊标签、色块。框给大概就行，会自动吸附到真实边缘，并自动判断圆角。
   - 判断前后关系。被主体挡住的文字和图形排在主体下面，压在主体上面的排在上面。
3. **build**：`run.py build projects/…/spec.json`（约 10 秒）。它会：
   - 补背景，按层抠图。
   - 自动匹配字体、字号和颜色，并统一同级文字的字体。
   - 写 `output.psd` 和 `output.preview.png`。
   - 出 `check.jpg`（原图 / 结果 / 差异 / 纯背景 + 每行文字原图与结果对照）。
   - 回读 PSD 列出图层树。
4. **看 check.jpg 一次**：
   - 差异图大面积发亮的地方返修。
   - 纯背景里还有残影的地方，补对应的层或扩大框。
   - 文字对照里字重、字宽不对的，给那一行加 `weight` 或 `font`，然后重跑 build（几秒）。
   - `warnings` 里的提示逐条看。
5. **交付**：把 `output.psd`（和预览）复制到用户要的位置，重新打开交付的 PSD 文件验收：
   - 用户指定的软件优先（例如 PhotoCraft），看图层面板顺序、关键交叠处和小字；用户说跳过软件验证就跳过。
   - 装了 Photoshop 时可以跑 `run.py photoshop output.psd`（macOS / Windows），它用 Photoshop 打开并列出图层。
   - 都没有时，build 输出的 `tree` 就是从 PSD 文件回读的真实图层结构。合成预览在图层倒置时也可能是对的，不能单独当验收。

### 多张图一起做（例如 10 张）

1. 一条命令 prep 全部：`run.py prep a.png b.png c.png …`，会并行跑，10 张约 10 秒，输出每张的项目目录。
2. 逐张看 overview.jpg、写 spec.json。主要耗时在这一步，每张约 1–1.5 分钟。同一套模板的系列图：第一张写好后，复制它的 spec，只改字和坐标，后面每张 20–40 秒。
3. 一条命令 build 全部：`run.py build p1/spec.json p2/spec.json …`，会并行跑，10 张约 30–40 秒。
4. 逐张看 check.jpg，只返修差异图明显发亮的几张，返修时只重跑那一张的 build。
5. Photoshop 抽 1–2 张打开验收，其余看 build 回读的图层树。

能开子代理的 Agent（Claude Code、Codex 等）可以把第 2、4 步分给 3–5 个子代理，每个负责几张。

**质量和速度的平衡点**：每张看一次 overview、看一次 check，最多返修一轮。第二轮通常只改善几个像素，不值得多花一倍时间。字体不对时直接写 `font` 或 `weight`，别反复试。

### spec.json 图层种类

坐标一律是原图像素，`box` 为 `[左, 上, 右, 下]`。

| kind | 用途 | 常用字段 |
|---|---|---|
| `background` | 最底的纸面/底色；被上面各层盖住的地方自动补齐 | `fill`: `smooth`（默认，平滑渐变）/ `inpaint`（有纹理）/ `#hex` |
| `color` | 纯色大字、线稿、装饰线、笔刷字、手写字（单一墨色画在底上的东西） | `area`: 一个或多个框；`ink`: `auto`（干净纸面上的单色字/线稿）/ `dark` / `light`（彩色或多色底上的深色、浅色字迹）/ `#hex` |
| `shape` | 卡片、胶囊标签、色块、底框 | `box`；`radius`: `auto` / 数字 / `capsule`；`form`: `ellipse`；`fill`: `ring`（默认）/ `inpaint` |
| `photo` | 卡片里的照片、截图 | `box`；`radius`；洞用照片自身像素补 |
| `subject` | 人物、商品等主体（prep 自动出蒙版） | `mask`；可加 `box` 只保留框内部分 |
| `pixels` | 原样保留的一块像素（文字跨色块变色、复杂图标） | `box`；`snap: false` 默认 |
| `text` | 原生文字层，一层一行 | `text`、`box`；可选 `font`（字体名/文件/`sans`/`serif`/`condensed`/`black`/`geometric`）、`weight`（`regular`/`medium`/`bold`/`black`）、`color`、`tone`（`dark`/`light`，深字还是浅字）、`exact`（用框本身当字框） |

形状、照片默认 `snap: true`（14 px 内吸附边缘），给数字可改范围，`false` 关闭。

### 常见判断

- **人物后面的超大字**：用 `color` 层，排在 `subject` 下面，`area` 圈住字母范围。字母被人挡住的部分留空。
- **文字跨过色块、颜色变了**（如红字压到红条上变白）：用一个 `pixels` 层保留原样，单个文字层表现不了。
- **数字在圆圈里、底色混杂**：`tone: "dark"`，框收紧到圆圈内。
- **白框压在白纸上**：那条边看不见，吸附会保留你给的坐标（输出 `as_given`），不影响画面。
- **笔刷书法标题、倾斜手写字、贴纸字**：字体对不上，用 `color` 层保留原字形（可整体移动、不能改字），`ink` 写 `dark` 或 `light`；底色是多种颜色时不要用 `auto`。
- **线稿花草**：`color` 层圈住所在区域；多种颜色（如黄色花心）再加一个 `color` 层指定 `ink`。
- 主体蒙版吃进了旁边的大字：给 `subject` 加 `box`；主体漏了细线（耳机线），可以单独加一个 `pixels` 或说明限制。

## 多张素材组装 / 颜色拆层

已有元素图时，用 manifest 组装（图层从底到顶，`group` 建图层组，文字层可写 `ink_box` 精确落位）：

```bash
python3 scripts/run.py assemble --manifest work/manifest.json --output work/output.psd --preview work/output.preview.png
python3 scripts/run.py assemble bg.png title.png logo.png --first-is-background --names "Background,Title,Logo" --output out.psd
python3 scripts/run.py split-colors poster.png --output poster-colors.psd --num-colors 10 --ignore-color white
```

图层字段：`file`、`name`、`group`、`x`/`y`、`fit`（`none`/`contain`/`cover`/`stretch`）、`remove_background`（`none`/`white`/`white-preserve`/`corner`/`color`）、`opacity`；文字层 `type: "text"`、`text`、`font_size`、`font`/`font_path`、`color`、`ink_box: [x, y, w, h]`。

需要先生成元素再组装时，用当前 Agent 的生图能力（如 Codex 的 imagegen）分别出背景、主体、装饰，复制进项目目录再组装。生图结果不要留在 Agent 自己的缓存目录。

## 项目目录

每次任务一个文件夹：`projects/YYYYMMDD_slug/`，里面有 `original_reference.png`、`overview.jpg`、`spec.json`、`manifest.json`、`output.psd`、`output.preview.png`、`check.jpg`。build 写完 PSD 会删掉中间图层图（改 spec 重跑会重新生成）；要单独的全画布透明 PNG 和 zip 时加 `--layers-zip`。交付给用户的 PSD 复制到用户指定的位置。

## 质量规则

- 保持原尺寸和原位置，主体与图形取自原图像素，只补被挡住的背景。细发丝、半透明边缘、复杂遮挡优先保细节，并说明额外耗时。
- 图层顺序按真实遮挡：台面在接触阴影下面，阴影在商品下面，挡住商品的花瓣在商品上面，被主体遮住的文字在主体下面。
- 文字默认做原生文字层，对照原图校正文案，原字从底层清掉。优先本机已有的相近字体，缺字自动换能显示这行的字体。详见 [editable-type](references/editable-type.md)。
- 按可移动的对象和版块分组：一个卡片的底、照片、标签、文字放同一组，标签再分子组。
- 底图有平滑渐变时自动补齐。有亚麻、木纹等连续纹理且被遮挡面积大时，`fill: "inpaint"` 只适合小洞；大面积补底需要从同材质干净区域取样，必要时用生图补，并如实说明近似还原的区域。
- 商品边缘沿原图真实轮廓：光滑包装的长边可以平滑，封边、瓶肩、盖口等转折保留；去掉背景染边后在深灰和近白两种底上各看一次。
- 已有透明产品图修边：`run.py repair_layers.py defringe product.png clean.png --depth 3`。平滑底色裁片去字：`run.py repair_layers.py clear-bands sky.png clean.png --band 140 200`。
- 没有源图文件时先向用户要，不要用生图重画一张冒充原图拆层。
- 交付说明写清：PSD 路径、预览路径、图层数和主要图层组、实际验收方式（Photoshop / PSD 回读）、已知限制。

## 何时读参考

- 改核心脚本前读 `references/implementation-notes.md`。
- 追溯外部项目来源读 `references/source-projects.md`。
