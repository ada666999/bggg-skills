#!/usr/bin/env python3
"""Fast path: one flat image -> layered PSD with editable type, driven by a short spec.

    prep      IMAGE [--out DIR] [--name SLUG] [--ocr auto|vision|onnx|none] [--subject ...]
    build     PROJECT/spec.json [--layers-zip]
    verify    PSD                 layer tree read back from the file
    photoshop PSD                 open in Photoshop (macOS / Windows) and list its layers
    setup     [--onnx]            install everything ahead of time

Start it through run.py so the environment is prepared on macOS, Windows and Linux.
Spec boxes are [left, top, right, bottom] in source pixels; layers go bottom -> top.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fonts  # noqa: E402
from init_project import slugify, unique_project_dir  # noqa: E402

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

KINDS = {"background", "shape", "photo", "pixels", "subject", "color", "text"}


def emit(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def load_rgb(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB")).astype(np.float32)


def save_rgba(path: Path, rgb: np.ndarray, alpha: np.ndarray) -> None:
    pixels = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), np.clip(alpha * 255, 0, 255).astype(np.uint8)])
    Image.fromarray(pixels).save(path, compress_level=1)  # 4 uint8 channels = RGBA on every Pillow version


def label_font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def dilate(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0:
        return mask.astype(bool)
    return cv2.dilate(mask.astype(np.uint8), np.ones((2 * px + 1, 2 * px + 1), np.uint8)).astype(bool)


def odd(n: int) -> int:
    return n if n % 2 else n + 1


def hex_color(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in rgb)


def parse_hex(value: str) -> np.ndarray:
    value = value.lstrip("#")
    return np.array([int(value[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


# ---------------------------------------------------------------- prep

def cmd_prep(a) -> None:
    t0 = time.time()
    src = Path(a.image).expanduser().resolve()
    img = ImageOps.exif_transpose(Image.open(src))
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        img = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img.alpha_composite(rgba)
    img = img.convert("RGB")
    if a.out:
        out = Path(a.out).expanduser().resolve()
    else:
        out = unique_project_dir(datetime.now().strftime("%Y%m%d"), slugify(a.name or src.stem))
    (out / "masks").mkdir(parents=True, exist_ok=True)
    ref = out / "original_reference.png"
    img.save(ref)
    lines, masks, notes = [], [], []
    if a.ocr != "none" or a.subject != "none":
        import backends
        lines, masks, notes = backends.analyze(ref, out / "masks", a.ocr, a.subject)
    lines.sort(key=lambda r: (r["box"][1], r["box"][0]))
    (out / "ocr.json").write_text(json.dumps(lines, ensure_ascii=False, indent=1), "utf-8")
    draw_overview(img, lines, masks[:1], out / "overview.jpg")
    layers = [{"name": "背景", "kind": "background"}]
    if masks:
        layers.append({"name": "主体", "kind": "subject", "mask": masks[0].relative_to(out).as_posix()})
    for n, line in enumerate(lines, 1):
        layers.append({"name": line["text"][:16], "kind": "text", "text": line["text"], "box": line["box"],
                       "ocr": n})
    spec = {"image": "original_reference.png", "layers": layers}
    (out / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), "utf-8")
    emit({"project": str(out), "overview": str(out / "overview.jpg"), "spec": str(out / "spec.json"),
          "size": list(img.size), "text_lines": len(lines), "subject_masks": [m.name for m in masks],
          "notes": notes, "seconds": round(time.time() - t0, 1),
          "next": "look at overview.jpg, edit spec.json (bottom -> top), then run: build " + str(out / "spec.json")})


def draw_overview(img: Image.Image, lines, masks, path: Path) -> None:
    w, h = img.size
    s = min(1.0, 1600 / max(w, h))
    ov = img.resize((round(w * s), round(h * s)), Image.Resampling.LANCZOS) if s < 1 else img.copy()
    ov = Image.blend(ov, Image.new("RGB", ov.size, "white"), 0.3)
    d = ImageDraw.Draw(ov, "RGBA")
    small, big = label_font(12), label_font(14)
    for v in range(50, max(w, h), 50):
        strong = v % 100 == 0
        color = (0, 110, 255, 110 if strong else 45)
        if v < w:
            d.line([(v * s, 0), (v * s, ov.height)], fill=color)
        if v < h:
            d.line([(0, v * s), (ov.width, v * s)], fill=color)
    for v in range(100, max(w, h), 100):
        for x, y, text in ((v, 0, str(v)), (v, h - 16 / s, str(v)), (0, v, str(v)), (w - 34 / s, v, str(v))):
            if (x == v and v < w) or (y == v and v < h):
                d.text((x * s + 2, y * s + 1), text, fill=(0, 80, 220, 255), font=small)
        if v % 300 == 0:
            for u in range(300, max(w, h), 300):
                if v < w and u < h:
                    d.text((v * s + 2, u * s + 1), f"{v},{u}", fill=(0, 80, 220, 200), font=small)
    for m in masks:
        mask = np.asarray(Image.open(m).convert("L").resize(ov.size)) > 127
        contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            if len(c) > 2:
                d.line([tuple(p[0]) for p in c] + [tuple(c[0][0])], fill=(230, 0, 200, 230), width=2)
    for n, line in enumerate(lines, 1):
        x0, y0, x1, y1 = (v * s for v in line["box"])
        d.rectangle([x0, y0, x1, y1], outline=(0, 170, 60, 255), width=2)
        tag = str(n)
        d.rectangle([x0, y0 - 15, x0 + 8 * len(tag) + 4, y0], fill=(0, 170, 60, 230))
        d.text((x0 + 2, y0 - 15), tag, fill="white", font=big)
    ov.save(path, quality=88)


# ---------------------------------------------------------------- geometry

class Edges:
    """Colour steps between neighbouring rows (h) and columns (v)."""

    def __init__(self, img: np.ndarray):
        self.h = np.zeros(img.shape[:2], np.float32)
        self.v = np.zeros(img.shape[:2], np.float32)
        self.h[1:] = np.abs(img[1:] - img[:-1]).max(axis=2)
        self.v[:, 1:] = np.abs(img[:, 1:] - img[:, :-1]).max(axis=2)


def snap(edges: Edges, box, reach: int, capsule: bool = False):
    """Move each side of an approximate box onto the strongest straight edge nearby."""
    x0, y0, x1, y1 = box
    hh, ww = edges.h.shape
    mx, my = max(4, (x1 - x0) // 6), max(4, (y1 - y0) // 6)
    if capsule:  # round ends: rows are straight between the caps, columns only touch at the middle
        mx, my = max(4, (y1 - y0) // 2), max(1, int((y1 - y0) * 0.4))

    def row(y):  # low percentile: a straight edge runs along the whole side, a letter's edge does not
        return float(np.percentile(edges.h[y, x0 + mx:x1 - mx], 30)) if 0 < y < hh and x1 - mx > x0 + mx else 0.0

    def col(x):
        return float(np.percentile(edges.v[y0 + my:y1 - my, x], 30)) if 0 < x < ww and y1 - my > y0 + my else 0.0

    def side(pos, fn, outward):
        scores = {p: fn(p) for p in range(pos - reach, pos + reach + 1)}
        top = max(scores.values())
        if top < 10 or top < 1.6 * float(np.median(list(scores.values()))):
            return pos, False
        strong = sorted(p for p, v in scores.items() if v >= max(10.0, 0.25 * top))
        groups = [[strong[0]]]  # a rim or outline is a few edges close together
        for p in strong[1:]:
            if p - groups[-1][-1] <= 8:
                groups[-1].append(p)
            else:
                groups.append([p])
        near = min(groups, key=lambda g: (min(abs(p - pos) for p in g), -max(scores[p] for p in g)))
        # nearest group to the given side, then its outermost edge (borders belong to the shape)
        return (min(near) if outward < 0 else max(near)), True

    (ny0, a), (ny1, b) = side(y0, row, -1), side(y1, row, 1)
    (nx0, c), (nx1, d) = side(x0, col, -1), side(x1, col, 1)
    return [nx0, ny0, nx1, ny1], [n for n, ok in zip(("left", "top", "right", "bottom"), (c, a, d, b)) if not ok]


def corner_radius(edges: Edges, img: np.ndarray, box) -> float:
    x0, y0, x1, y1 = box
    rmax = min(x1 - x0, y1 - y0) // 2
    if rmax < 3:
        return 0.0
    hh, ww = edges.h.shape
    rows = {"t": edges.h[y0], "b": edges.h[min(y1, hh - 1)]}
    cols = {"l": edges.v[:, x0], "r": edges.v[:, min(x1, ww - 1)]}
    ref = {k: float(np.percentile(v[x0:x1], 75)) for k, v in rows.items()}
    ref.update({k: float(np.percentile(v[y0:y1], 75)) for k, v in cols.items()})
    xs = {"l": range(x0, x0 + rmax), "r": range(x1 - 1, x1 - 1 - rmax, -1)}
    ys = {"t": range(y0, y0 + rmax), "b": range(y1 - 1, y1 - 1 - rmax, -1)}
    found = []
    for rk in "tb":
        for ck in "lr":
            if ref[rk] < 8 or ref[ck] < 8:
                continue  # one side is invisible (same colour as what is around it): nothing to measure
            a = next((k for k, c in enumerate(xs[ck]) if rows[rk][c] >= 0.5 * ref[rk]), None)
            b = next((k for k, r in enumerate(ys[rk]) if cols[ck][r] >= 0.5 * ref[ck]), None)
            if a is None or b is None or abs(a - b) > max(2, 0.3 * max(a, b)):
                continue
            e = (a + b) / 2  # the arc meets the straight edge ~sqrt(r) before r
            r = 0.0 if e < 1 else min(float(rmax), ((1 + math.sqrt(1 + 4 * e)) / 2) ** 2)
            if r >= 2:  # a real round corner shows the outside colour in its cut-out
                cy, cx = (y0, 1) if rk == "t" else (y1 - 1, -1), (x0, 1) if ck == "l" else (x1 - 1, -1)
                (py, dy), (px, dx) = cy, cx

                def at(oy, ox):
                    return img[int(np.clip(py + dy * oy, 0, hh - 1)), int(np.clip(px + dx * ox, 0, ww - 1))]
                cut = at(0.15 * r, 0.15 * r)
                outside = min(np.abs(cut - at(-2, r)).sum(), np.abs(cut - at(r, -2)).sum())
                inside = min(np.abs(cut - at(2, r + 2)).sum(), np.abs(cut - at(r + 2, 2)).sum())
                if outside >= inside:
                    r = 0.0
            found.append(r)
    return float(np.median(found)) if found else 0.0


def shape_mask(hw, box, radius: float, form: str) -> np.ndarray:
    hh, ww = hw
    x0, y0, x1, y1 = box
    X0, Y0, X1, Y1 = max(0, x0 - 2), max(0, y0 - 2), min(ww, x1 + 2), min(hh, y1 + 2)
    k = 4
    im = Image.new("L", ((X1 - X0) * k, (Y1 - Y0) * k), 0)
    rect = [(x0 - X0) * k, (y0 - Y0) * k, (x1 - X0) * k - 1, (y1 - Y0) * k - 1]
    draw = ImageDraw.Draw(im)
    if form == "ellipse":
        draw.ellipse(rect, fill=255)
    else:
        draw.rounded_rectangle(rect, radius=max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2)) * k, fill=255)
    out = np.zeros(hw, np.float32)
    out[Y0:Y1, X0:X1] = np.asarray(im.resize((X1 - X0, Y1 - Y0), Image.Resampling.LANCZOS), np.float32) / 255
    return out


def boxes_mask(hw, boxes) -> np.ndarray:
    out = np.zeros(hw, np.float32)
    for x0, y0, x1, y1 in boxes:
        out[max(0, y0):y1, max(0, x0):x1] = 1
    return out


# ---------------------------------------------------------------- text

def glyph_mask(img: np.ndarray, box, top_limit: int, bottom_limit: int, tone: str = "auto"):
    """Ink of one text line: loose mask (to erase), outline mask (to match fonts), box [x, y, w, h], colour."""
    hh, ww = img.shape[:2]
    x0, y0, x1, y1 = box
    h = max(4, y1 - y0)
    pad, vpad = max(3, h // 5), max(2, h // 8)
    X0, X1 = max(0, x0 - pad), min(ww, x1 + pad)
    Y0, Y1 = max(0, top_limit, y0 - vpad), min(hh, bottom_limit, y1 + vpad)
    roi = img[Y0:Y1, X0:X1]
    lum = roi.mean(axis=2)
    ground = float(np.median(lum))  # letters rarely cover half of their padded box: the median is the ground
    dark = ground - float(np.percentile(lum, 3)) >= float(np.percentile(lum, 97)) - ground
    if tone in ("dark", "light"):
        dark = tone == "dark"
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (odd(max(5, int(h * 0.35))),) * 2)
    u8 = np.clip(roi, 0, 255).astype(np.uint8)
    if dark:
        diff = (cv2.morphologyEx(u8, cv2.MORPH_CLOSE, kernel).astype(np.float32) - roi).max(axis=2)
    else:
        diff = (roi - cv2.morphologyEx(u8, cv2.MORPH_OPEN, kernel).astype(np.float32)).max(axis=2)
    thr = max(28.0, 0.35 * float(np.percentile(diff, 99.5)))
    m = diff > thr
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    inside = np.zeros(m.shape, bool)
    inside[max(0, y0 - Y0):max(0, y1 - Y0), max(0, x0 - X0):max(0, x1 - X0)] = True
    keep = np.zeros(n, bool)
    for i in range(1, n):
        x, y, w, hgt, area = st[i]
        if area < max(3, h * h // 900):
            continue
        edge = x == 0 or y == 0 or x + w == m.shape[1] or y + hgt == m.shape[0]
        keep[i] = not edge or (lbl[inside] == i).sum() >= 0.5 * area  # neighbours poking into the window
    m = keep[lbl]
    full, strong = np.zeros((hh, ww), bool), np.zeros((hh, ww), bool)
    if not m.any():
        return full, strong, [x0, y0, x1 - x0, y1 - y0], "#000000"
    full[Y0:Y1, X0:X1] = m
    level = float(np.percentile(diff[m], 90))  # full-ink contrast; the outline sits at half of it
    core = m & (diff >= max(thr, 0.5 * level))
    strong[Y0:Y1, X0:X1] = core
    ys, xs = np.nonzero(core)
    ink = [int(X0 + xs.min()), int(Y0 + ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]
    solid = m & (diff >= max(thr, 0.75 * level))
    return full, strong, ink, hex_color(np.median(roi[solid], axis=0))


def render_glyphs(face, text: str, size: int = 96):
    font = ImageFont.truetype(face.path, size, index=face.index)
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    im = Image.new("L", (right - left + 2, bottom - top + 2), 0)
    ImageDraw.Draw(im).text((1 - left, 1 - top), text, font=font, fill=255, anchor="ls")
    return np.asarray(im, np.float32) / 255, right - left, bottom - top


def font_candidates(text: str, font: str | None, weight: str | None):
    roles_cjk = [("sans", w) for w in ("regular", "medium", "bold", "black")] + \
                [("serif", w) for w in ("regular", "bold", "black")]
    roles_latin = [("sans", "regular"), ("sans", "medium"), ("sans", "bold"), ("black", "black"),
                   ("geometric", "regular"), ("geometric", "medium"), ("geometric", "bold"),
                   ("condensed", "regular"), ("condensed", "bold"), ("condensed", "black"),
                   ("serif", "regular"), ("serif", "bold")]
    if font and font not in {"auto", "sans", "serif", "condensed", "black", "geometric"}:
        face = fonts.lookup(font, text, weight or "regular")
        return [face] if face else []
    pool = roles_cjk if fonts.is_cjk(text) else roles_latin
    if font and font != "auto":
        pool = [(r, w) for r, w in pool if r == font] or [(font, weight or "regular")]
    if weight:
        pool = [(r, w) for r, w in pool if w == weight] or [(pool[0][0], weight)]
    faces = []
    for role, w in pool:
        face = fonts.pick(text, role, w)
        if face and face not in faces:
            faces.append(face)
    return faces


def font_scores(outline: np.ndarray, ink, text: str, font: str | None, weight: str | None) -> dict:
    """Score every candidate face by how well its rendering overlaps the original glyph outlines."""
    x, y, w, h = ink
    target = outline[y:y + h, x:x + w].astype(np.float32)
    size = (max(8, round(w * 40 / max(h, 1))), 40)
    target = cv2.GaussianBlur(cv2.resize(target, size, interpolation=cv2.INTER_AREA), (0, 0), 0.8)
    scores = {}
    for n, face in enumerate(font_candidates(text, font, weight)):
        try:
            _, rw, rh = render_glyphs(face, text)
            if rw <= 0 or rh <= 0:
                continue
            rendered, _, _ = render_glyphs(face, text, max(6, round(96 * h / rh)))  # same pixel size as the original
        except OSError:
            continue
        on = rendered >= 0.5
        if not on.any():
            continue
        ys, xs = np.nonzero(on)
        on = on[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float32)
        r = cv2.GaussianBlur(cv2.resize(on, size, interpolation=cv2.INTER_AREA), (0, 0), 0.8)
        iou = float(np.minimum(r, target).sum() / max(np.maximum(r, target).sum(), 1e-6))
        aspect = abs(math.log((rw / rh) / (w / h)))
        # natural width tells width classes apart, IoU tells weights apart; slight bias to plainer candidates
        scores[face] = (iou - 0.8 * aspect - 0.02 * n, rw, rh)
    return scores


def choose_fonts(text_items) -> None:
    """Best face per line, then one face per type tier (same script, colour and near-equal height),
    chosen by the tier's summed score so repeated headings, labels and numbers stay consistent."""
    for it in text_items:
        s = it["spec"]
        it["scores"] = font_scores(it["outline"], it["ink"], s["text"], s.get("font"), s.get("weight"))
        if it["scores"]:
            it["face"] = max(it["scores"], key=lambda f: it["scores"][f][0])
    free = sorted((it for it in text_items if it["scores"] and not (it["spec"].get("font") or it["spec"].get("weight"))),
                  key=lambda t: t["ink"][3])
    tiers = []
    for it in free:
        rgb = parse_hex(it["color"])
        tier = next((t for t in tiers if fonts.is_cjk(t[0]["spec"]["text"]) == fonts.is_cjk(it["spec"]["text"])
                     and it["ink"][3] <= 1.12 * t[0]["ink"][3]
                     and np.abs(parse_hex(t[0]["color"]) - rgb).sum() <= 60), None)
        tier.append(it) if tier else tiers.append([it])
    for tier in tiers:
        common = set.intersection(*(set(t["scores"]) for t in tier))
        if len(tier) > 1 and common:
            face = max(common, key=lambda f: sum(t["scores"][f][0] for t in tier))
            for t in tier:
                t["face"] = face


# ---------------------------------------------------------------- fills

def poly_terms(x, y, ww, hh, deg):
    x = x / ww * 2 - 1
    y = y / hh * 2 - 1
    return np.stack([x ** i * y ** j for i in range(deg + 1) for j in range(deg + 1 - i)], -1).astype(np.float32)


def smooth_model(img: np.ndarray, known: np.ndarray, deg: int) -> np.ndarray:
    hh, ww = known.shape
    step = 4
    ys, xs = np.nonzero(known[::step, ::step])
    if len(xs) < 50:
        return np.broadcast_to(np.median(img[known], axis=0) if known.any() else img.mean((0, 1)), img.shape).copy()
    X = poly_terms(xs * step, ys * step, ww, hh, deg)
    Y = img[::step, ::step][ys, xs]
    keep = np.ones(len(X), bool)
    for n in range(4):  # robust: big letters, text and lines must not drag the surface
        coef = np.linalg.lstsq(X[keep], Y[keep], rcond=None)[0]
        res = np.abs(X @ coef - Y).max(axis=1)
        if n == 0:
            keep = res <= np.percentile(res, 55)
        else:
            keep = res < max(6.0, 3.0 * float(np.median(res[keep])))
    gy, gx = np.mgrid[0:hh:step, 0:ww:step]
    model = (poly_terms(gx, gy, ww, hh, deg) @ coef).reshape(gy.shape + (3,))
    return cv2.resize(model, (ww, hh), interpolation=cv2.INTER_LINEAR)


def feather(hole: np.ndarray, sigma: float = 1.5) -> np.ndarray:
    soft = cv2.GaussianBlur(dilate(hole, 2).astype(np.float32), (0, 0), sigma)
    return np.maximum(soft, hole.astype(np.float32))[..., None]


def fill_ring(img, hole, support):
    """Each hole takes the median colour right around it (flat shapes, pills, cards)."""
    hh, ww = hole.shape
    out = img.copy()
    core = support & ~dilate(hole, 1)
    n, lbl, st, _ = cv2.connectedComponentsWithStats(dilate(hole, 4).astype(np.uint8), connectivity=8)
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        X0, Y0, X1, Y1 = max(0, x - 8), max(0, y - 8), min(ww, x + w + 8), min(hh, y + h + 8)
        comp = lbl[Y0:Y1, X0:X1] == i
        ring = dilate(comp, 4) & ~comp & core[Y0:Y1, X0:X1]
        if ring.sum() >= 5:
            color = np.median(img[Y0:Y1, X0:X1][ring], axis=0)
        else:
            color = np.median(img[core], axis=0) if core.any() else img[hole].mean(axis=0)
        out[Y0:Y1, X0:X1][dilate(comp & hole[Y0:Y1, X0:X1], 3) & support[Y0:Y1, X0:X1]] = color
    soft = feather(hole, 1.0)
    return img * (1 - soft) + out * soft


def fill_inpaint(img, hole, support):
    """Texture-aware fill that borrows only from the layer's own visible pixels."""
    ys, xs = np.nonzero(support)
    hh, ww = hole.shape
    Y0, Y1, X0, X1 = max(0, ys.min() - 6), min(hh, ys.max() + 7), max(0, xs.min() - 6), min(ww, xs.max() + 7)
    roi = np.clip(img[Y0:Y1, X0:X1], 0, 255).astype(np.uint8)
    unknown = (hole | ~support)[Y0:Y1, X0:X1]
    if unknown.all():
        return img
    count = int(unknown.sum())
    if count > 250_000:  # big holes: inpaint small, scale up (smooth but fast)
        s = math.sqrt(250_000 / count)
        size = (max(8, int(roi.shape[1] * s)), max(8, int(roi.shape[0] * s)))
        small = cv2.inpaint(cv2.resize(roi, size, interpolation=cv2.INTER_AREA),
                            cv2.resize(unknown.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST), 5,
                            cv2.INPAINT_TELEA)
        filled = cv2.resize(small, roi.shape[1::-1], interpolation=cv2.INTER_CUBIC)
    else:
        filled = cv2.inpaint(roi, unknown.astype(np.uint8), 7, cv2.INPAINT_TELEA)
    out = img.copy()
    target = hole[Y0:Y1, X0:X1]
    out[Y0:Y1, X0:X1][target] = filled[target]
    return out


def do_fill(img, hole, alpha, method: str):
    support = alpha > 0.01
    hole = hole & support
    if not hole.any() or method == "keep":
        return img
    if method.startswith("#"):
        out = img.copy()
        out[hole] = parse_hex(method)
        return out
    if method == "ring":
        return fill_ring(img, hole, support)
    if method == "inpaint":
        return fill_inpaint(img, hole, support)
    known = (alpha > 0.99) & ~dilate(hole, 2)
    model = smooth_model(img, known, 5 if support.all() else 3)
    soft = feather(hole, 2.0)
    return img * (1 - soft) + model * soft


def two_tone(img, sample, ink=None):
    """Paper and ink colours of a flat-colour area. The paper is the tone that owns the image border."""
    px = img[sample]
    px = px[:: max(1, len(px) // 40000)].astype(np.float32)
    if ink is None:
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
        _, labels, centers = cv2.kmeans(px, 2, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        frame = np.concatenate([img[:4].reshape(-1, 3), img[-4:].reshape(-1, 3),
                                img[:, :4].reshape(-1, 3), img[:, -4:].reshape(-1, 3)])
        near = np.argmin(((frame[:, None, :] - centers[None]) ** 2).sum(axis=2), axis=1)
        paper = centers[int(np.bincount(near, minlength=2).argmax())]
        dev = np.abs(px - paper).max(axis=1)  # ink = the tone farthest from paper (thin line art included)
        return paper, np.median(px[dev >= 0.6 * float(np.percentile(dev, 99.5))], axis=0)
    far = np.abs(px - ink).max(axis=1) > 60
    return (np.median(px[far], axis=0) if far.any() else np.full(3, 255.0, np.float32)), ink


def extreme_tone(img, sample, tone):
    """Ink of dark or light strokes on a busy ground: the median colour of the 2% darkest / lightest pixels."""
    px = img[sample].astype(np.float32)
    lum = px.mean(axis=1)
    if tone == "dark":
        return np.median(px[lum <= np.percentile(lum, 2)], axis=0)
    return np.median(px[lum >= np.percentile(lum, 98)], axis=0)


def unmix(img, below, ink, area):
    """Alpha of a flat ink colour laid over `below`, plus the exact colour that recomposes img."""
    d = ink[None, None, :] - below
    a = np.clip(((img - below) * d).sum(axis=2) / ((d * d).sum(axis=2) + 1e-6), 0, 1)
    resid = np.abs(img - (below + a[..., None] * d)).max(axis=2)
    a[resid > 45] = 0
    a *= area
    a[a < 0.06] = 0
    color = below + (img - below) / np.maximum(a[..., None], 1e-3)
    return a, np.where(a[..., None] > 0, np.clip(color, 0, 255), ink[None, None, :])


# ---------------------------------------------------------------- build

def kind_of(spec: dict) -> str:
    kind = spec.get("kind") or ("text" if "text" in spec else "")
    if kind not in KINDS:
        raise SystemExit(f"layer {spec.get('name')!r}: kind must be one of {sorted(KINDS)}")
    return kind


def group_of(spec: dict) -> list[str]:
    g = spec.get("group") or []
    parts = g.split("/") if isinstance(g, str) else g
    return [str(p).strip() for p in parts if str(p).strip()]


def corners(v) -> list[int]:
    if not (isinstance(v, (list, tuple)) and len(v) == 4):
        raise SystemExit(f"box must be [left, top, right, bottom], got {v!r}")
    x0, y0, x1, y1 = (int(round(float(t))) for t in v)
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def cmd_build(a) -> None:
    clock = time.time()
    timings = {}
    spec_path = Path(a.spec).expanduser().resolve()
    proj = spec_path.parent
    spec = json.loads(spec_path.read_text("utf-8"))
    img = load_rgb(proj / spec.get("image", "original_reference.png"))
    hh, ww = img.shape[:2]
    edges = Edges(img)
    warnings: list[str] = []
    items = []
    raw = spec["layers"]
    text_boxes = [(i, corners(s["box"])) for i, s in enumerate(raw) if kind_of(s) == "text"]

    for i, s in enumerate(raw):
        kind = kind_of(s)
        it = {"spec": s, "kind": kind, "name": str(s.get("name") or f"{kind} {i + 1}"), "group": group_of(s),
              "cover": None}
        if kind in ("shape", "photo", "pixels"):
            box = corners(s["box"])
            reach = s.get("snap", kind != "pixels")
            r = s.get("radius", "auto" if kind != "pixels" else 0)
            kept = []
            if reach:
                box, kept = snap(edges, box, 14 if reach is True else int(reach), r in ("capsule", "pill"))
                if len(kept) > 2:
                    warnings.append(f"{it['name']}: 找不到清晰的边，框按给的坐标用了，看 check.jpg 确认")
            if r in ("capsule", "pill"):
                r = min(box[2] - box[0], box[3] - box[1]) / 2
            elif r == "auto":
                r = corner_radius(edges, img, box)
            it.update(box=box, radius=round(float(r), 1), kept=kept,
                      alpha=shape_mask((hh, ww), box, float(r), s.get("form", "rect")))
            it["cover"] = it["alpha"] > 0.5
        elif kind == "subject":
            mask = Image.open(proj / s.get("mask", "masks/subject_all.png")).convert("L").resize((ww, hh))
            alpha = np.asarray(mask, np.float32) / 255
            if "box" in s:
                alpha *= boxes_mask((hh, ww), [corners(s["box"])])
            it["alpha"] = alpha
            it["cover"] = dilate(alpha > 0.1, 2)
        elif kind == "color":
            areas = s.get("area") or [[0, 0, ww, hh]]
            areas = [areas] if isinstance(areas[0], (int, float)) else areas
            it["area"] = boxes_mask((hh, ww), [corners(b) for b in areas])
        elif kind == "text":
            box = corners(s["box"])
            top, bottom = 0, hh
            for j, other in text_boxes:  # keep stacked lines out of each other's search window
                if j != i and other[0] < box[2] and box[0] < other[2]:
                    if other[3] <= (box[1] + box[3]) / 2:
                        top = max(top, other[3])
                    elif other[1] >= (box[1] + box[3]) / 2:
                        bottom = min(bottom, other[1])
            glyphs, outline, ink, color = glyph_mask(img, box, top, bottom, s.get("tone", "auto"))
            if s.get("exact"):
                ink = [box[0], box[1], box[2] - box[0], box[3] - box[1]]
            it.update(glyphs=glyphs, outline=outline, ink=ink, color=s.get("color") or color)
            it["cover"] = dilate(glyphs, 2)
        items.append(it)
    timings["parse"] = round(time.time() - clock, 1)

    def covers_above(skip_color: bool):
        out, run = [None] * len(items), np.zeros((hh, ww), bool)
        for i in range(len(items) - 1, -1, -1):
            out[i] = run.copy()
            c = items[i]["cover"]
            if c is not None and not (skip_color and items[i]["kind"] == "color"):
                run |= c
        return out

    colors = [it for it in items if it["kind"] == "color"]
    if colors:  # rough paper first, so colour layers know what is ink and what is paper
        above = covers_above(True)
        everything = np.zeros((hh, ww), bool)
        for it in items:
            if it["cover"] is not None:
                everything |= it["cover"]
        free = ~dilate(everything, 3)
        inks = []
        for idx, it in enumerate(items):
            if it["kind"] != "color":
                continue
            ink = it["spec"].get("ink", "auto")
            sample = (it["area"] > 0) & free & ~above[idx]
            sample = sample if sample.any() else it["area"] > 0
            if ink in ("dark", "light"):
                ink_rgb, paper_rgb = extreme_tone(img, sample, ink), np.median(img[sample], axis=0)
            else:
                paper_rgb, ink_rgb = two_tone(img, sample, None if ink == "auto" else parse_hex(ink))
            it["ink"] = ink_rgb.astype(np.float32)
            inks.append((it, paper_rgb))
        # paper surface from pixels that are nearer the paper tone than any ink
        paper_like = free.copy()
        for it, paper_rgb in inks:
            near_ink = np.abs(img - it["ink"]).sum(axis=2) < np.abs(img - paper_rgb).sum(axis=2)
            paper_like &= ~(near_ink & (it["area"] > 0))
        paper0 = smooth_model(img, paper_like, 5)
        for it, paper_rgb in inks:
            idx = items.index(it)
            a0, _ = unmix(img, paper0, it["ink"], it["area"] * ~above[idx])
            it["cover"] = dilate(a0 > 0.08, 1)
            if it["spec"].get("ink", "auto") != "auto":  # busy grounds: also anything nearer the ink than the ground
                near = np.abs(img - it["ink"]).sum(axis=2) < 0.5 * float(np.abs(it["ink"] - paper_rgb).sum())
                it["cover"] |= dilate(near & (it["area"] > 0) & ~above[idx], 2)
    above = covers_above(False)
    timings["covers"] = round(time.time() - clock, 1)

    src_dir = proj / "layer_sources"
    if src_dir.exists():
        shutil.rmtree(src_dir)
    src_dir.mkdir()
    comp = np.full_like(img, 255.0)
    manifest_layers, text_items, background_rgb = [], [], None
    for idx, it in enumerate(items):
        kind, s = it["kind"], it["spec"]
        if kind == "text":
            text_items.append(it)
            manifest_layers.append(it)
            continue
        if kind == "background":
            alpha = np.ones((hh, ww), np.float32)
            rgb = do_fill(img, above[idx], alpha, s.get("fill", "smooth"))
            background_rgb = rgb
        elif kind in ("shape", "photo"):
            alpha = it["alpha"]
            rgb = do_fill(img, above[idx], alpha, s.get("fill", "ring" if kind == "shape" else "inpaint"))
        elif kind == "color":
            hidden = above[idx]
            alpha, rgb = unmix(img, comp, it["ink"], it["area"] * ~hidden)
            seam = hidden & dilate(alpha > 0.5, 6) & (it["area"] > 0)
            if seam.any():
                grown = cv2.inpaint(np.clip(alpha * 255, 0, 255).astype(np.uint8), hidden.astype(np.uint8), 3,
                                    cv2.INPAINT_TELEA).astype(np.float32) / 255
                alpha = np.where(seam, grown, alpha)
                rgb = np.where(seam[..., None], it["ink"][None, None, :], rgb)
        else:  # pixels, subject
            alpha, rgb = it["alpha"], img.copy()
        if kind in ("shape", "photo", "pixels", "subject"):
            edge = (alpha > 0.15) & (alpha < 0.95)  # un-blend antialiased rims from what lies below
            a3 = alpha[..., None]
            rgb = np.where(edge[..., None], np.clip((img - (1 - a3) * comp) / np.maximum(a3, 1e-3), 0, 255), rgb)
        file = src_dir / f"{idx:02d}_{kind}.png"
        save_rgba(file, rgb, alpha)
        it["file"] = file
        comp = comp * (1 - alpha[..., None]) + rgb * alpha[..., None]
        manifest_layers.append(it)
    timings["layers"] = round(time.time() - clock, 1)

    choose_fonts(text_items)
    entries = []
    for it in manifest_layers:
        if it["kind"] != "text":
            entries.append({"name": it["name"], "file": it["file"].relative_to(proj).as_posix(),
                            "remove_background": "none", "group": it["group"]})
            continue
        s = it["spec"]
        x, y, w, h = it["ink"]
        if "face" not in it:
            warnings.append(f"{it['name']}: 本机没有能显示这行字的字体，跳过")
            continue
        face = it["face"]
        _, rw, rh = it["scores"][face]
        size = 96 * h / max(rh, 1)
        stretch = (w / max(rw * size / 96, 1))
        if abs(stretch - 1) > 0.12:
            warnings.append(f"{it['name']}: 字宽和原图差 {round((stretch - 1) * 100)}%（{face.ps}），"
                            "可换 font/weight 或确认识别框")
        entries.append({"type": "text", "name": it["name"], "text": s["text"], "ink_box": [x, y, w, h],
                        "font_size": max(1, round(size)), "font_path": face.path, "font_index": face.index,
                        "color": it["color"], "group": it["group"]})
    manifest = {"canvas": {"width": ww, "height": hh, "composite_background": "#ffffff"}, "layers": entries}
    (proj / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    timings["fonts"] = round(time.time() - clock, 1)

    import image2psd
    out_psd, preview = proj / "output.psd", proj / "output.preview.png"
    ns = argparse.Namespace(manifest=str(proj / "manifest.json"), output=str(out_psd), preview=str(preview),
                            save_layers=str(proj / "psd_full_canvas_layers") if a.layers_zip else None,
                            zip_layers=str(proj / "psd_full_canvas_layers.zip") if a.layers_zip else None,
                            images=[], names=None, canvas=None, first_is_background=False, fit="cover",
                            remove_background="none", tolerance=8.0, feather=45.0, composite_background="#ffffff")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        image2psd.command_assemble(ns)
    export = json.loads(buf.getvalue())
    timings["psd"] = round(time.time() - clock, 1)

    result = load_rgb(preview)
    diff = np.abs(result - img).max(axis=2)
    check = proj / "check.jpg"
    check_sheet(img, result, diff, background_rgb, text_items, check)
    tree = readback(out_psd)
    shutil.rmtree(src_dir)  # the layers live in the PSD now; build recreates them from spec.json
    timings["total"] = round(time.time() - clock, 1)
    emit({"psd": str(out_psd), "preview": str(preview), "check": str(check),
          "layers": export.get("layer_count"), "text_layers": export.get("text_layer_count", 0),
          "diff_mean": round(float(diff.mean()), 2), "diff_over_40_pct": round(float((diff > 40).mean() * 100), 2),
          "shapes": {"/".join(it["group"] + [it["name"]]): {"box": it["box"], "radius": it["radius"],
                                                             **({"as_given": it["kept"]} if it["kept"] else {})}
                     for it in items if "box" in it},
          "fonts": {"/".join(it["group"] + [it["name"]]): it["face"].ps for it in text_items if "face" in it},
          "warnings": warnings + ([export["warning"]] if export.get("warning") else []),
          "tree": tree, "seconds": timings})


def check_sheet(img, result, diff, background, text_items, path: Path) -> None:
    hh, ww = img.shape[:2]
    th = 560
    tw = round(ww * th / hh)
    panels = [img, result, np.repeat(np.clip(diff * 3, 0, 255)[..., None], 3, axis=2),
              background if background is not None else np.full_like(img, 255.0)]
    labels = ["original", "result", "diff x3", "background only"]
    cols = 2
    pairs = [it for it in text_items if it["ink"][2] > 0]
    pair_h, pair_w = 46, 2 * 330 + 30
    rows = math.ceil(len(pairs) / cols)
    sheet = Image.new("RGB", (max(4 * (tw + 8), cols * (pair_w + 10)), th + 28 + rows * (pair_h + 8) + 10), "white")
    d = ImageDraw.Draw(sheet)
    f = label_font(15)
    for n, (panel, label) in enumerate(zip(panels, labels)):
        im = Image.fromarray(np.clip(panel, 0, 255).astype(np.uint8)).resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(im, (n * (tw + 8), 22))
        d.text((n * (tw + 8) + 4, 2), label, fill="black", font=f)
    for n, it in enumerate(pairs):
        x, y, w, h = it["ink"]
        box = (max(0, x - 6), max(0, y - 6), min(ww, x + w + 6), min(hh, y + h + 6))
        ox, oy = (n % cols) * (pair_w + 10), th + 30 + (n // cols) * (pair_h + 8)
        d.text((ox, oy + 14), str(n + 1), fill=(200, 0, 0), font=f)
        for k, src in enumerate((img, result)):
            crop = Image.fromarray(np.clip(src, 0, 255).astype(np.uint8)).crop(box)
            scale = min(pair_h / crop.height, 330 / crop.width)
            crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))))
            sheet.paste(crop, (ox + 24 + k * 335, oy))
    sheet.save(path, quality=85)


def node_ready() -> bool:
    return bool(shutil.which("node")) and (HERE / "vendor" / "ag-psd.js").is_file()


def readback(psd: Path) -> list[str]:
    """Layer tree as Photoshop shows it (top first), read back from the saved file."""
    if not node_ready():
        return ["(Node.js 不可用，跳过回读)"]
    out = subprocess.run(["node", str(HERE / "read_psd.cjs"), str(psd)], capture_output=True, text=True,
                         encoding="utf-8")
    if out.returncode:
        return [f"(回读失败: {out.stderr.strip()[:200]})"]
    lines = []

    def walk(nodes, depth):
        for node in nodes:
            pad = "  " * depth
            if "children" in node:
                lines.append(f"{pad}[{node['name']}]")
                walk(node["children"], depth + 1)
            elif "text" in node:
                lines.append(f"{pad}T {node['name']} 「{node['text']}」 {node.get('font')} {node.get('size')}")
            else:
                lines.append(f"{pad}{node['name']}")
    walk(json.loads(out.stdout)["layers"], 0)
    return lines


# ---------------------------------------------------------------- verify / photoshop / setup

def cmd_verify(a) -> None:
    emit({"psd": str(Path(a.psd).resolve()), "tree": readback(Path(a.psd).resolve())})


JSX = r"""
var doc = app.open(new File(%s));
var out = [];
function walk(c, d) {
  for (var i = 0; i < c.layers.length; i++) {
    var l = c.layers[i], pad = new Array(d + 1).join("  ");
    if (l.typename == "LayerSet") { out.push(pad + "[" + l.name + "]"); walk(l, d + 1); }
    else if (l.kind == LayerKind.TEXT) {
      out.push(pad + "T " + l.name + " " + l.textItem.contents + " " + l.textItem.font + " "
               + Math.round(l.textItem.size.as("px")) + "px");
    } else { out.push(pad + l.name); }
  }
}
walk(doc, 0);
doc.close(SaveOptions.DONOTSAVECHANGES);
out.join("\n");
"""


def cmd_photoshop(a) -> None:
    psd = Path(a.psd).expanduser().resolve()
    jsx = psd.with_suffix(".check.jsx")
    jsx.write_text(JSX % json.dumps(psd.as_posix()), "utf-8")
    try:
        if sys.platform == "darwin":
            cmd = ["osascript", "-e", "with timeout of 300 seconds",
                   "-e", f'tell application id "com.adobe.Photoshop" to do javascript file (POSIX file "{jsx}")',
                   "-e", "end timeout"]
        elif os.name == "nt":
            quoted = str(jsx).replace("'", "''")
            ps = ("[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; "
                  f"$app = New-Object -ComObject Photoshop.Application; $app.DoJavaScriptFile('{quoted}')")
            cmd = ["powershell", "-NoProfile", "-Command", ps]
        else:
            raise SystemExit("Photoshop automation needs macOS or Windows; use verify instead")
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=360)
    finally:
        jsx.unlink(missing_ok=True)
    if out.returncode:
        raise SystemExit(f"Photoshop check failed: {(out.stderr or out.stdout).strip()[:300]}")
    emit({"psd": str(psd), "photoshop_tree": out.stdout.strip().splitlines()})


def cmd_setup(a) -> None:
    status = {"python": sys.version.split()[0], "node_type_layers": node_ready(),
              "fonts_found": len(fonts.font_files())}
    if a.onnx or sys.platform != "darwin":
        import backends
        backends.ensure_onnx()
        status["isnet_model"] = str(backends.ensure_model(*backends.ISNET))
        status["ocr"] = "rapidocr"
    else:
        status["ocr"] = "apple vision"
    emit(status)


def run_batch(cmd: str, items: list, extra: list) -> None:
    """Several images or specs at once: each in its own process, a few side by side."""
    from concurrent.futures import ThreadPoolExecutor
    workers = max(1, min(len(items), 4, (os.cpu_count() or 2) // 2))

    def one(item):
        out = subprocess.run([sys.executable, __file__, cmd, item, *extra], capture_output=True, text=True,
                             encoding="utf-8")
        if out.returncode:
            return {"input": item, "error": (out.stderr or out.stdout).strip()[-400:]}
        r = json.loads(out.stdout)
        for key in ("tree", "shapes", "fonts"):
            r.pop(key, None)
        return r

    with ThreadPoolExecutor(workers) as pool:
        emit(list(pool.map(one, items)))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("prep", help="OCR + subject mask + overview grid + draft spec")
    s.add_argument("image", nargs="+", help="one or more images (several run side by side)")
    s.add_argument("--out", help="project folder (default: <skill>/projects/YYYYMMDD_slug)")
    s.add_argument("--name", help="slug for the project folder")
    s.add_argument("--ocr", default="auto", choices=["auto", "vision", "onnx", "none"])
    s.add_argument("--subject", default="auto", choices=["auto", "vision", "onnx", "none"])
    s.set_defaults(fn=cmd_prep)
    s = sub.add_parser("build", help="spec.json -> layers, PSD, preview, check sheet")
    s.add_argument("spec", nargs="+", help="one or more spec.json files (several run side by side)")
    s.add_argument("--layers-zip", action="store_true", help="also write full-canvas PNG layers + zip")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("verify", help="read the PSD back and list its layers")
    s.add_argument("psd")
    s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("photoshop", help="open the PSD in Photoshop and list its layers")
    s.add_argument("psd")
    s.set_defaults(fn=cmd_photoshop)
    s = sub.add_parser("setup", help="install packages and models ahead of time")
    s.add_argument("--onnx", action="store_true", help="also prepare the ONNX OCR/subject backends on macOS")
    s.set_defaults(fn=cmd_setup)
    a = p.parse_args()
    if a.cmd == "prep":
        if len(a.image) > 1:
            if a.out or a.name:
                raise SystemExit("--out / --name work with one image; batches get one project per image")
            return run_batch("prep", a.image, ["--ocr", a.ocr, "--subject", a.subject])
        a.image = a.image[0]
    if a.cmd == "build":
        if len(a.spec) > 1:
            return run_batch("build", a.spec, ["--layers-zip"] if a.layers_zip else [])
        a.spec = a.spec[0]
    a.fn(a)


if __name__ == "__main__":
    main()
