"""Text lines and subject masks for `prep`.

macOS: Apple Vision through osascript (no compiler, ~2 s).  Windows / Linux, or
`--ocr onnx --subject onnx` anywhere: RapidOCR (PP-OCR models ship in the wheel) and
the ISNet subject model (178 MB, downloaded once).  Packages install on first use.
"""
from __future__ import annotations

import importlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import ROOT, pip_install  # noqa: E402  (shared data folder + mirror-aware pip)

ISNET = ("isnet-general-use.onnx", 178648008, [
    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
    "https://hf-mirror.com/tomjackson2023/rembg/resolve/main/isnet-general-use.onnx",
    "https://ghfast.top/https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
])
MODEL_DIRS = [ROOT / "models", Path.home() / ".cache" / "psd-layer-split" / "models"]


def log(message: str) -> None:
    print(f"[prep] {message}", file=sys.stderr, flush=True)


def resolve(choice: str) -> str:
    if choice != "auto":
        return choice
    return "vision" if sys.platform == "darwin" else "onnx"


def analyze(image: Path, mask_dir: Path, ocr: str = "auto", subject: str = "auto"):
    """Return (lines, subject_mask_files, notes); lines are {text, box:[x0,y0,x1,y1], score}."""
    ocr, subject = resolve(ocr), resolve(subject)
    if subject == "vision" and int((platform.mac_ver()[0] or "0").split(".")[0]) < 14:
        subject = "onnx"  # Vision subject masks need macOS 14+
    rgb = np.asarray(Image.open(image).convert("RGB"))
    lines, masks, notes = [], [], []
    if "vision" in (ocr, subject):
        try:
            v_lines, v_masks = mac_vision(image, mask_dir, rgb.shape, subject == "vision")
            if ocr == "vision":
                lines = v_lines
            masks = v_masks
        except Exception as exc:  # old macOS, sandbox without osascript ...
            notes.append(f"Vision unavailable ({exc}); used ONNX models")
            ocr = "onnx" if ocr == "vision" else ocr
            subject = "onnx" if subject == "vision" else subject
    if ocr == "onnx":
        lines = onnx_ocr(rgb)
    if subject == "onnx":
        masks = onnx_subject(rgb, mask_dir)
    return lines, masks, notes


def mac_vision(image: Path, mask_dir: Path, shape, want_subject: bool):
    h, w = shape[:2]
    for old in mask_dir.glob("subject_*.png"):
        old.unlink()
    cmd = ["osascript", "-l", "JavaScript", str(HERE / "mac_vision.js"), str(image.resolve()),
           str(mask_dir.resolve()), "1" if want_subject else "0"]
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
    if out.returncode:
        raise RuntimeError((out.stderr or out.stdout).strip()[:300])
    data = json.loads(out.stdout)
    lines = []
    for r in data["ocr"]:
        x0, x1 = round(r["x"] * w), round((r["x"] + r["w"]) * w)
        y0, y1 = round((1 - r["y"] - r["h"]) * h), round((1 - r["y"]) * h)
        lines.append({"text": r["text"], "box": [x0, y0, x1, y1], "score": round(float(r["score"]), 2)})
    names = ["subject_all.png"] + [f"subject_{i}.png" for i in range(data["subjects"])] if data["subjects"] else []
    return lines, [mask_dir / n for n in names]


def ensure_onnx() -> None:
    try:
        import onnxruntime  # noqa: F401
        import rapidocr  # noqa: F401
        return
    except ImportError:
        pass
    log("installing OCR / subject packages (first run only)")
    ok = pip_install(sys.executable, ["-r", str(HERE / "requirements-onnx.txt")])
    ok = ok and pip_install(sys.executable, ["--no-deps", "rapidocr>=3.4,<4"])
    if not ok:
        raise SystemExit("could not install onnxruntime / rapidocr; check the network")
    importlib.invalidate_caches()


def onnx_ocr(rgb: np.ndarray) -> list[dict]:
    ensure_onnx()
    from rapidocr import RapidOCR
    result = RapidOCR(params={"Global.log_level": "error"})(rgb[:, :, ::-1].copy())
    lines = []
    if result.boxes is None:
        return lines
    for quad, text, score in zip(result.boxes, result.txts, result.scores):
        quad = np.asarray(quad)
        x0, y0 = np.floor(quad.min(axis=0)).astype(int)
        x1, y1 = np.ceil(quad.max(axis=0)).astype(int)
        lines.append({"text": text, "box": [int(x0), int(y0), int(x1), int(y1)], "score": round(float(score), 2)})
    return lines


def ensure_model(name: str, size: int, urls: list[str]) -> Path:
    for folder in MODEL_DIRS:
        if (folder / name).is_file() and (folder / name).stat().st_size == size:
            return folder / name
    target = MODEL_DIRS[0] / name
    target.parent.mkdir(parents=True, exist_ok=True)
    for url in urls:
        try:
            log(f"downloading {name} ({size >> 20} MB) from {url.split('/')[2]} ...")
            from run import fetch
            fetch(url, target, timeout=60)
            if target.stat().st_size == size:
                return target
            target.unlink()
        except Exception as exc:
            log(f"download failed: {exc}")
    raise SystemExit(f"could not download {name}; put it in {MODEL_DIRS[0]} by hand")


def onnx_subject(rgb: np.ndarray, mask_dir: Path) -> list[Path]:
    ensure_onnx()
    import cv2
    import onnxruntime as ort
    sess = ort.InferenceSession(str(ensure_model(*ISNET)), providers=["CPUExecutionProvider"])
    h, w = rgb.shape[:2]
    x = cv2.resize(rgb, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 - 0.5
    m = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
    m = (m - m.min()) / max(float(m.max() - m.min()), 1e-6)
    m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
    mask_dir.mkdir(parents=True, exist_ok=True)
    path = mask_dir / "subject_all.png"
    Image.fromarray(np.clip(refine_mask(rgb, m) * 255, 0, 255).astype(np.uint8)).save(path)
    return [path]


def refine_mask(rgb: np.ndarray, m: np.ndarray) -> np.ndarray:
    """ISNet is unsure on flat clothing and likes bold text. GrabCut settles the unsure band by colour,
    then stray blobs are dropped and pinholes filled (~0.3 s)."""
    import cv2
    h, w = m.shape
    s = min(1.0, 640 / max(h, w))
    small = cv2.resize(rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    ms = cv2.resize(m, small.shape[1::-1], interpolation=cv2.INTER_AREA)
    gc = np.full(ms.shape, cv2.GC_PR_BGD, np.uint8)
    gc[ms > 0.5] = cv2.GC_PR_FGD
    gc[ms > 0.9] = cv2.GC_FGD
    gc[ms < 0.1] = cv2.GC_BGD
    if not (gc == cv2.GC_FGD).any() or not (gc == cv2.GC_BGD).any():
        return m
    models = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(np.ascontiguousarray(small[:, :, ::-1]), gc, None, *models, 4, cv2.GC_INIT_WITH_MASK)
    fg = ((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)).astype(np.uint8)
    n, lbl, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if n > 1:
        keep = np.zeros(n, bool)
        keep[1:] = st[1:, 4] >= 0.1 * st[1:, 4].max()
        fg = keep[lbl].astype(np.uint8)
    n, lbl, st, _ = cv2.connectedComponentsWithStats(1 - fg, connectivity=4)
    for i in range(1, n):  # holes that do not reach the border and are small
        x, y, bw, bh, area = st[i]
        if x > 0 and y > 0 and x + bw < fg.shape[1] and y + bh < fg.shape[0] and area < 0.005 * fg.sum():
            fg[lbl == i] = 1
    up = cv2.resize(fg.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR) > 0.5
    return cv2.GaussianBlur(up.astype(np.float32), (0, 0), 1.2)
