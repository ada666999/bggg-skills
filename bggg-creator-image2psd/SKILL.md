---
name: bggg-creator-image2psd
description: >
  把一张或多张图片整理成 PSD 图层文件的创作与转换 skill。当用户需要 image2psd、图片转 PSD、
  多张图片拼成 PSD、海报/设计稿拆成多个图层、白底转透明、颜色聚类拆层、把 Codex/AI 生图结果拆成元素图再合成 PSD、
  或希望输出 layered PSD、可修改文字的 Photoshop 原生文字图层或分层文件时，应该使用此 skill。
  在 Codex 中使用时，默认结合 imagegen skill：先用 Codex 视觉/生图能力理解、补齐或重建元素，再用本 skill 的脚本落地 PSD。
---

# BGGG Creator Image2PSD

用这个 skill 把图片资产和可修改的文案组织成 PSD 图层。核心脚本是 `scripts/image2psd.py`，它不依赖 Photoshop 或 ImageMagick，能独立写出带图层名、透明通道和合成预览的 PSD。

## Codex 适配默认策略

在 Codex 里处理图片转 PSD 时，默认配合 `imagegen` skill 的能力：

- 先用 Codex 的视觉理解能力判断图层结构、主体/背景/文字/装饰的边界、以及哪些区域需要重建背景。
- 如果用户要求从描述生成、补齐缺失元素，或原图没有足够素材可还原背景，可用 `imagegen` 生成项目内资产，再交给本 skill 组装 PSD。补背景先按下文判断遮挡面积和底材纹理。
- 如果用户明确要求“不改变相对位置”“直接在 Photoshop 拼接”，优先保留原图像素：每个图像元素输出为同尺寸全画布透明 PNG，只改变 alpha，不重绘内容。只有背景擦除/补洞可使用 inpaint 或 imagegen 辅助。
- 不要把 imagegen 的默认输出留在 `$CODEX_HOME`。项目要用的图片必须复制到本 skill 的项目目录。

## 项目目录约定

每次处理图片都创建独立项目目录，放在本 skill 文件夹下：

```text
bggg-creator-image2psd/
└── projects/
    └── YYYYMMDD_slug/
        ├── original_reference.png
        ├── manifest.json
        ├── layer_sources/
        ├── psd_full_canvas_layers/
        ├── output.psd
        ├── output.preview.png
        ├── psd_full_canvas_layers.zip
        └── process_notes.md
```

命名规则：

- `YYYYMMDD_slug` 使用当前日期和简短英文/拼音任务名，例如 `20260503_lifestyle_product`.
- `original_reference.png` 是本次处理的源图副本。
- `layer_sources/` 保存用于组装的透明图层源。
- `psd_full_canvas_layers/` 保存 Photoshop 可直接按原位叠放的全画布 PNG 图层。
- `process_notes.md` 记录图层划分、是否使用 imagegen、验证结果和已知限制。

## 可编辑文字

从平面图识别出的标题、正文、数字及可辨认的包装字，默认使用原生 T 图层。对照原图校正文案并清除底层原字。优先匹配本机已安装的原字体，未知或缺字时自动使用覆盖该行的本机字体。保持文字的原位、颜色及遮挡关系。使用 [文字识别、字体回退与导出说明](references/editable-type.md) 生成并验证。

## 快速制作与图层验收

- 对已有原图、主体边界清楚的单张海报，以 2–3 分钟为制作目标。沿用原始尺寸和位置，从原图提取商品和图形，将可辨认的文字排成原生文字层。复用已有蒙版和图层素材，仅补绘移开前景后露出的缺失背景。遇到细发丝、半透明边缘或复杂遮挡，优先保住细节，说明额外耗时。
- 先在原图上找交叠处，按实际遮挡关系把 manifest 从底到顶排列。例如台面在接触阴影下面，阴影在商品下面，挡住商品的花瓣在商品上面。若原图有文字被主体遮住，文字也要放在主体下面。
- 导出后重新打开交付的 **PSD 文件**。优先用 PhotoCraft；用户指定软件时用指定软件。核对图层面板从上到下与 manifest 相反，放大检查关键交叠处、商品边缘和小字，并与原图对照。有背景补绘时，单独显示底图检查纹理、光照连续性以及主体、文字和轮廓残影，再恢复全部图层。用户要求跳过软件验证时尊重其选择。合成预览可能在图层倒置时仍然正确。
- 发现顺序错误时复用素材修正导出，重新打开新文件并通过同一检查；发现画面有误时只返修对应图层。交付说明写明实际使用的软件和检查结果。无法使用图层编辑器时，用独立 PSD 读取器检查真实图层和合成效果，并注明软件内验收尚未完成。

## 分类文件夹与产品边缘

- 拆海报时先根据可移动的对象和版块分类，再给每个素材的 manifest 条目填写 `group`。例如瓶身用 `["护手霜产品"]`，瓶身小字用 `["护手霜产品", "包装文字"]`。导出器自动创建可折叠的 PSD 图层组。整个售后卡片的图标和文字放在同一子组，便于一起移动或隐藏。需要 Node 依赖时在 skill 目录执行 `npm ci --prefix scripts --ignore-scripts`。
- 从底到顶编排，每组的图层尽量连续。若同组名称被有遮挡关系的另一层隔开，按原堆叠顺序创建第二个同名文件夹。旧清单省略 `group` 时沿用平铺导出。
- 产品边缘沿原图的真实轮廓修整。对软管等光滑包装，可沿边缘取控制点并平滑长边，封边、瓶肩、盖口等转折单独保留。制作抗锯齿透明蒙版，用轮廓内侧的同材质颜色消除背景染边。遮在瓶底的草叶单独放到前景，露出后需要的瓶盖表面用相邻干净部位补齐。
- 导出后单独显示瓶身，在深灰和近白两种底色上查看顶部、两侧和底部。再显示包装文字与前景，核对遮挡。单独显示背景时检查原文案整行，包括行间、标点和字外的浅色光晕。可以从 PSD 回读图层合成这些检查视图。

## 快速重建底图

- 渐变天空或浅色纸面上出现文字残影时，取整行上下无字的窄带，按位置插值重建整段亮度和色调，过渡到原图。纯纸面也可以从同一版块的无字边距取样，延续原有纸纹。检查取样带没有相邻行的笔画。花田等复杂纹理使用同景深的干净素材补绘，沿自然纹理融合。
- 小孔洞、纯色或平滑渐变区域可局部 inpaint。主体遮挡范围大，且背景有亚麻、木纹等连续纹理时，优先从原图同一材质的干净区域取样。沿原纹理方向延续细节，参照邻近区域补齐大尺度明暗、布边和褶皱。缩小后补洞再放大的做法只适用于平滑底色。
- 合并前景、文案和需要移除的投影蒙版，覆盖轮廓外的色边与残影。保留其余干净原图，在修补区边缘羽化衔接。底图保留场景光照，跟随商品的接触阴影放在商品下方的独立层或随商品移动的层里。
- 快速返修时复用原来的抠图、文字、蒙版和图层顺序，集中修底图与衔接处。缩小看底图整体有无主体轮廓，必要时按原尺寸检查纹理断层和涂抹块；恢复所有图层后再看合成效果。纹理样本不足、场景结构复杂时，可用 imagegen 补底，并如实说明耗时和近似还原区域。

修复工具依赖 OpenCV、NumPy 和 Pillow。对已裁到目标区域的平滑背景，可执行 `python scripts/repair_layers.py clear-bands sky.png clean.png --band 140 200`。纵坐标从零起算，结束行不包含在内。操作覆盖裁片整行，上下各需六行无字、同材质像素；复杂花纹按上文取样补绘。对已有精确轮廓的透明产品 PNG，可执行 `python scripts/repair_layers.py defringe product.png clean-product.png --depth 3`，保留原透明度并从内侧修边色。两种操作均另存 PNG。

## 工作流

1. 判断任务类型：
   - 多张元素图已经存在：复制到项目目录，用 `assemble`，按图层顺序写 manifest。
   - 只有一张平面图且要保留相对位置：做语义/区域拆层，每层保持原图同尺寸；需要补底时按「快速重建底图」处理被遮挡区域。
   - 只有一张平面图且只要粗拆：用 `split-colors` 按颜色聚类拆层，并说明它不是语义对象拆层。
   - 用户要从描述生成 PSD：先用 Codex imagegen 分别生成背景、主体、文字/装饰等项目资产，再用 `assemble` 合成 PSD。
2. 创建 `projects/YYYYMMDD_slug/`，把源图和所有输出放进去。默认用脚本初始化：

   ```bash
   python3 bggg-creator-image2psd/scripts/init_project.py lifestyle_product \
     --source 用户附件.png \
     --date 20260503
   ```

   如果使用了 imagegen，先把 `$CODEX_HOME` 下的生成结果复制到该项目的 `imagegen_assets/`，再进入拆层或合成流程。
3. 确定画布尺寸。优先沿用源图尺寸；海报类任务需要明确宽高。
4. 处理透明：
   - 背景层用 `remove_background: none`。
   - Logo、文字、装饰图常用 `remove_background: white`。
   - 白帆、白色产品、浅色主体这类容易被白底吞掉的元素用 `remove_background: white-preserve`。
   - 非白色纯底用 `corner` 或 `color`。
5. 运行脚本输出 PSD、预览 PNG、可选的单层 PNG 目录/zip。
6. 按上面的图层验收步骤检查最终 PSD。
7. 写 `process_notes.md`，记录图层、路径、验证和限制。

## 常用命令

从 manifest 合成：

```bash
python3 bggg-creator-image2psd/scripts/image2psd.py assemble \
  --manifest work/manifest.json \
  --output work/output.psd \
  --preview work/output.preview.png \
  --save-layers work/layers \
  --zip-layers work/layers.zip
```

直接把多张图合成，第一张为背景：

```bash
python3 bggg-creator-image2psd/scripts/image2psd.py assemble bg.png title.png logo.png \
  --first-is-background \
  --names "Background,Title,Logo" \
  --output output.psd \
  --save-layers layers
```

把单张平面图按颜色拆成 PSD 图层：

```bash
python3 bggg-creator-image2psd/scripts/image2psd.py split-colors poster.png \
  --output poster-color-layers.psd \
  --num-colors 10 \
  --ignore-color white \
  --save-layers poster-color-layers
```

## Manifest 格式

用 manifest 管理复杂 PSD。图层数组按从底到顶排列。

```json
{
  "canvas": {
    "width": 1122,
    "height": 1402,
    "composite_background": "#ffffff"
  },
  "output": "poster.psd",
  "preview": "poster.preview.png",
  "save_layers_dir": "layers",
  "layers": [
    {
      "name": "Background",
      "file": "assets/background.png",
      "fit": "cover",
      "remove_background": "none"
    },
    {
      "name": "Ship and Waves",
      "file": "assets/ship.png",
      "remove_background": "white-preserve"
    },
    {
      "name": "Title",
      "type": "text",
      "text": "AI Commerce Summit",
      "x": 80,
      "y": 120,
      "font_size": 72,
      "color": "#41270d",
      "max_width": 900
    }
  ]
}
```

图层字段要点：

- `file`/`path`/`src`: 图片路径，manifest 相对路径从 manifest 所在目录解析。
- `type: "text"`: 输出可编辑 PSD 文字层，保留字号、颜色、字体和文字内容。
- `x`, `y`: 图片或文字层左上角偏移。
- `fit`: `none`、`contain`、`cover`、`stretch`。
- `remove_background`: `none`、`white`、`white-preserve`、`corner`、`color`。
- `opacity`: 0 到 1。

## 生图到 PSD

在 Codex 中，默认把 imagegen 当成补强工具，而不是唯一处理方式。把设计拆成独立元素来生成或编辑，而不是只生成一张完整海报：

- 背景：完整画布，通常不去底。
- 主体/产品/人物/船/道具：白底或透明背景，合成时用 `white` 或 `white-preserve` 去底。
- Logo、标题、日程、装饰：尽量单独生成或用 manifest 的 text 层重建。
- 每个元素的提示词要包含画布尺寸、视角、边缘干净、不要阴影污染背景等约束。

如果生图只得到一张完整图，先用 `split-colors` 做可编辑性最低限度拆层，再按用户需求补生关键元素。

## 单图语义拆层经验

复盘成功案例后，单张图转 PSD 优先采用这个顺序：

1. 复制源图到项目目录，保持原始尺寸。
2. 先列出图层清单，按“背景/主体/装饰/文字/阴影或光效”分组。
3. 每个可移动对象输出全画布透明 PNG，位置不裁切，便于 Photoshop 直接叠放。
4. 按「快速重建底图」补齐移开前景后露出的区域。
5. 预览图与原图做像素差异或肉眼对比；发现文字/主体边缘被裁时，优先扩大 mask 框而不是移动图层。
6. 如果源图没有本地文件，先要求用户提供源文件路径；不要用 imagegen 重绘图冒充原始拆层。

## 何时读参考

- 修改核心脚本前，读 `references/implementation-notes.md`。
- 需要追溯外部项目启发时，读 `references/source-projects.md`。
- 不要把 `reference/` 下克隆的外部仓库作为运行依赖；它们只是开发参考。

## 输出要求

交付时至少说明：

- PSD 路径。
- 预览 PNG 路径。
- 图层数量和主要图层名。
- 是否生成了单层 PNG/zip。
- 项目目录路径。
- 实际验证软件、已核对的遮挡关系，以及仍待确认的部分。
