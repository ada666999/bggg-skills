# 可编辑文字

文字描述由 Node.js 调用内置的 ag-psd（`scripts/vendor/ag-psd.js`，MIT）写入，不用 npm 安装；没有 Node 时文字退回像素层。字体按名称或角色在本机字库里查找（`scripts/fonts.py`，macOS / Windows / Linux 通用，不需要 Fontconfig），也可传入 `font_path` 和字体集合中的 `font_index`。

快速流程里不用手写文字层：`run.py prep` 识别文字（macOS 用 Vision，Windows/Linux 用 RapidOCR），坐标从左上角起算，写进 `ocr.json` 和 `spec.json`；`run.py build` 按 spec 里每行的 `text` 和 `box` 找到真实字形，量出 `ink_box`，用候选字体逐个渲染比对，选出字体、字号和颜色，同级文字统一字体。下面是手写 manifest 时的格式。

对照参考图校正识别结果，尤其是品牌拼写、标点和包装小字。将每行或每段排版文案写为一个 `type: "text"` 图层。先在其底图或所属商品层清除原字，再将文字插入对应深度。前景遮住后排包装时，后排文字也要位于前景之下。难以辨认的文字保留原像素并在交付中点明。

```json
{"type":"text","name":"功效标题","text":"持久保湿","ink_box":[61,1119,125,28],"font_size":30,"font":"PingFang SC","color":"#ffffff"}
```

`ink_box` 是单行可见字形的左、上、宽、高，适合还原现有设计。普通段落使用 `x`、`y`、`max_width`、`line_spacing` 和 `align`。单行混色可用 `color_spans`（每项含 `text`、`color`，拼接后等于整行）；倾斜标签可传 `angle`（逆时针角度）。未指定字体或指定字体缺字时，选择覆盖该行文字的本机字体，并把真实 PostScript 名写入 PSD。没有覆盖整行的字体时，按文字系统拆行内字组并分别选择本机字体。不要猜测看不清的字，也不要将正常识别的字退回图片。

导出后对照真实文字层的内容、字体、颜色与层序。用文字工具在副本中修改一处并保存回读，检查原位置没有旧字残影。若只能确认文件结构或软件识别到了 T 图层，交付说明写明验证范围。
