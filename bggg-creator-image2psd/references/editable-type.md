# 可编辑文字

在 Skill 目录内安装文字导出依赖。Python 环境需有 Pillow、NumPy 和 fonttools，文字描述由 Node.js 写入。初次运行 `npm ci --prefix scripts --ignore-scripts`。装有 Fontconfig 时，导出器可按名称查询本机字库。也可传入 `font_path` 和字体集合中的 `font_index`。

在 macOS 上，可在项目目录缓存以下识别程序（首次编译需要 Command Line Tools）。将旋转元数据归一化后的参考图交给 Vision，输出的坐标从左上角起算。

```sh
clang -fobjc-arc -framework Foundation -framework Vision -framework ImageIO -framework CoreGraphics scripts/recognize_text.m -o "$PROJECT/recognize_text"
"$PROJECT/recognize_text" "$PROJECT/original_reference.png" > "$PROJECT/text-regions.json"
```

对照参考图校正识别结果，尤其是品牌拼写、标点和包装小字。将每行或每段排版文案写为一个 `type: "text"` 图层。先在其底图或所属商品层清除原字，再将文字插入对应深度。前景遮住后排包装时，后排文字也要位于前景之下。难以辨认的文字保留原像素并在交付中点明。

```json
{"type":"text","name":"功效标题","text":"持久保湿","ink_box":[61,1119,125,28],"font_size":30,"font":"PingFang SC","color":"#ffffff"}
```

`ink_box` 是单行可见字形的左、上、宽、高，适合还原现有设计。普通段落使用 `x`、`y`、`max_width`、`line_spacing` 和 `align`。单行混色可用 `color_spans`（每项含 `text`、`color`，拼接后等于整行）；倾斜标签可传 `angle`（逆时针角度）。未指定字体或指定字体缺字时，选择覆盖该行文字的本机字体，并把真实 PostScript 名写入 PSD。没有覆盖整行的字体时，按文字系统拆行内字组并分别选择本机字体。不要猜测看不清的字，也不要将正常识别的字退回图片。

导出后对照真实文字层的内容、字体、颜色与层序。用文字工具在副本中修改一处并保存回读，检查原位置没有旧字残影。若只能确认文件结构或软件识别到了 T 图层，交付说明写明验证范围。
