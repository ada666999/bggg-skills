# bggg-creator-image2psd

[中文](./README.md) | English

`bggg-creator-image2psd` is an agent skill for turning one or more raster images into a layered PSD: poster decomposition, product-scene cutouts, AI-generated element assembly, white-background removal, color-cluster splitting, and Photoshop-ready layer export.

It works in any agent that can run commands and look at images (Claude Code, Codex, Gemini CLI / Antigravity, Trae, Qoder, Cursor, Windsurf, Kiro, Grok, ...) on macOS, Windows and Linux. The bundled PSD writer is pure Python and does not require Photoshop, ImageMagick, Wand, or `psd-tools`.

## What It Does

- One flat poster to a layered PSD: the background is rebuilt, the subject cut out, cards / pills / panels become shape layers, big flat letters and line art get their own layers, and text becomes native Photoshop type (installed fonts, size and color matched), grouped by section. About 3 minutes per poster from image to delivery.
- Assemble multiple images or editable type layers into one PSD with names, alpha, a flattened preview and full-canvas PNG layers.
- Split a flat image into color-cluster layers.
- Keep every run in `projects/YYYYMMDD_slug/`.

## Install

Clone, then run the installer. It links the skill into the skills folder of every agent installed on this computer (and writes a bridge file for Grok):

```bash
git clone https://github.com/binggandata/bggg-skills.git
python3 bggg-skills/bggg-creator-image2psd/install.py --setup
```

Windows (PowerShell):

```powershell
git clone https://github.com/binggandata/bggg-skills.git
py -3 bggg-skills\bggg-creator-image2psd\install.py --setup
```

- `--setup` installs the dependencies right away: Python packages into a private environment (`~/.local/share/bggg-skills` on macOS/Linux, `%LOCALAPPDATA%\bggg-skills` on Windows). Without it, the first run installs them. The ag-psd writer for type layers is bundled in `scripts/vendor/`, no npm needed.
- `--list` shows the targets, `--all` also covers every other `~/.<agent>/skills` folder in your home, `--to DIR` adds any folder, `--remove` undoes it.
- On Windows, if symlinks are not allowed the installer uses a directory junction, and copies the folder as a last resort.
- Disk use: about 130 MB on macOS (the Python environment; OCR and masks come from the system); about 430 MB on Windows/Linux, adding the OCR runtime (135 MB) and the subject model (170 MB), downloaded on first use.
- Needs Python 3.9+. Native type layers use Node.js; without it on PATH, the official Node binary is downloaded once (about 25 MB, 120 MB on disk), and only if that fails is text exported as pixels.
- After installing, run the self check: `python3 scripts/run.py selfcheck.py` (Windows: `py -3 scripts\run.py selfcheck.py`). It draws a small poster, runs OCR, subject mask and PSD export, and reports timings and problems.
- Text recognition and subject masks: Apple Vision on macOS; on Windows/Linux RapidOCR is installed on first use and the ISNet model (178 MB) is downloaded, with mirror fallbacks.

## Using It From An Agent

Ask your agent:

```text
Use bggg-creator-image2psd to turn this poster into a layered PSD with editable text.
```

The agent follows the fast path in SKILL.md: `prep` (OCR, subject mask, a gridded overview and a draft spec) → edit the spec → `build` (PSD, preview, check sheet) → fix what the check sheet shows → deliver.

```bash
python3 scripts/run.py prep poster.png                          # Windows: py -3 scripts\run.py ...
python3 scripts/run.py build projects/20261210_poster/spec.json
python3 scripts/run.py photoshop projects/20261210_poster/output.psd   # optional: open in Photoshop and list layers
```

Several images at once: `run.py prep a.png b.png …` and `run.py build p1/spec.json p2/spec.json …` run them side by side.

To generate elements first, let the agent use its own image generation (for example Codex imagegen), then assemble them with `assemble`.

## Command-Line Usage

Initialize a project folder:

```bash
python3 bggg-creator-image2psd/scripts/init_project.py lifestyle_product \
  --source input.png
```

Assemble layers from a manifest:

```bash
python3 bggg-creator-image2psd/scripts/run.py assemble \
  --manifest bggg-creator-image2psd/projects/20260503_lifestyle_product/manifest.json
```

Assemble positional images directly:

```bash
python3 bggg-creator-image2psd/scripts/run.py assemble bg.png logo.png title.png \
  --first-is-background \
  --names "Background,Logo,Title" \
  --output output.psd \
  --save-layers layers
```

Split one flat image into color layers:

```bash
python3 bggg-creator-image2psd/scripts/run.py split-colors poster.png \
  --output poster-color-layers.psd \
  --num-colors 10 \
  --ignore-color white \
  --save-layers poster-color-layers
```

## Manifest Example

Layer order is bottom-to-top.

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

## Background Removal Modes

- `none`: keep the image as-is.
- `white`: convert white background to alpha.
- `white-preserve`: white-to-alpha plus a soft structure mask for pale foregrounds.
- `corner`: sample the four corners as the background color.
- `color`: use an explicit `color` field in the layer spec.

## Project Output Layout

Each real task should live under:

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

Generated project outputs are ignored by Git by default. Keep only `.gitkeep` in `projects/`.

## Notes

- Manifest text layers are native PSD type layers with local font fallback. The type writer (ag-psd) is bundled in `scripts/vendor/`; only Node.js is needed.
- Semantic decomposition from a single flat image is inherently approximate. For exact editability, generate or provide separate source elements whenever possible.
- If a user asks to preserve exact relative position, use full-canvas transparent PNG layers so Photoshop can stack every layer at `(0, 0)`.

## License

MIT
