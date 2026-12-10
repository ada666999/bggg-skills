"""Repair a smooth background text band or remove color fringes from a product cutout."""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def clear_band(rgb, top, bottom):
    """Use only the six clean rows above and below the band, bottom exclusive."""
    if not 6 <= top < bottom <= len(rgb) - 6:
        raise ValueError("Each band needs six clean rows on both sides")
    above = rgb[top-6:top].mean(axis=0, keepdims=True).astype("float32")
    below = rgb[bottom:bottom+6].mean(axis=0, keepdims=True).astype("float32")
    above = cv2.GaussianBlur(above, (0, 0), 4)
    below = cv2.GaussianBlur(below, (0, 0), 4)
    weight = np.arange(1, bottom - top + 1)[:, None, None] / (bottom - top + 1)
    return np.rint(above * (1 - weight) + below * weight).astype("uint8")


def defringe(rgba, depth):
    """Pull RGB from the nearest opaque interior, preserving the supplied silhouette."""
    if depth < 1:
        raise ValueError("Depth must be at least one pixel")
    alpha = rgba[..., 3]
    # Padding also handles an object that touches the crop boundary.
    solid = np.pad((alpha == 255).astype("uint8"), 1)
    distance = cv2.distanceTransform(solid, cv2.DIST_L2, 5)[1:-1, 1:-1]
    interior = distance >= depth
    if not interior.any():
        raise ValueError("No opaque interior at this depth; reduce --depth")
    _, labels = cv2.distanceTransformWithLabels((~interior).astype("uint8"), cv2.DIST_L2, 5,
                                                 labelType=cv2.DIST_LABEL_PIXEL)
    colors = np.zeros((labels.max() + 1, 3), dtype="uint8")
    colors[labels[interior]] = rgba[..., :3][interior]
    amount = np.clip(1 - distance / depth, 0, 1) * (alpha > 0)
    out = rgba.copy()
    out[..., :3] = np.rint(rgba[..., :3] * (1 - amount[..., None]) + colors[labels] * amount[..., None])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="operation", required=True)
    bands = tasks.add_parser("clear-bands")
    bands.add_argument("--band", type=int, nargs=2, action="append", required=True,
                       metavar=("TOP", "BOTTOM"))
    edges = tasks.add_parser("defringe")
    edges.add_argument("--depth", type=int, default=3)
    for sub in (bands, edges):
        sub.add_argument("input", type=Path)
        sub.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("Use a separate output file to keep the source")
    with Image.open(args.input) as picture:
        if args.operation == "clear-bands":
            rgb = np.asarray(picture.convert("RGB"))
            result = rgb.copy()
            for top, bottom in args.band:
                result[top:bottom] = clear_band(rgb, top, bottom)
        else:
            result = defringe(np.asarray(picture.convert("RGBA")), args.depth)
    Image.fromarray(result).save(args.output, format="PNG")


if __name__ == "__main__":
    main()
