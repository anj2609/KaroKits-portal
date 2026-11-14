"""Cuts the two FizzCo test sheets (flat green background) into one picture per checklist box, at each asset type's
exact size. Shaped types get a transparent background; rectangles are fitted in proportion and the gap is filled with
the object's own edge colour.

    python cut_sheets.py <sheet1 squares> <sheet2 strips> <out dir>
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SQUARES = ["balloon", "lantern-red", "lantern-teal", "lantern-gold", "lantern-violet", "coin", "star", "crown",
           "mascot", "drink_bottle", "cup", "spare-can", "spare-sign", "spare-cap", "spare-cooler", "spare-splash"]
STRIPS = [f"brick-{c}" for c in ("blue", "green", "purple", "red", "orange", "sky", "bonus", "stone")] + \
         [f"block-{c}" for c in ("coral", "teal", "yellow")] + \
         [f"paddle-{c}" for c in ("standard", "cannon", "sticky", "wide", "wood")] + \
         ["banner", "sign_plate", "floor_logo", "poster"]
SIZE = {"brick": (384, 128), "block": (512, 128), "paddle": (512, 128), "banner": (1024, 256), "sign_plate": (512, 128),
        "floor_logo": (1024, 256), "poster": (768, 512)}
RECT = {"brick", "block", "banner", "sign_plate", "poster"}


def key_out(rgb: np.ndarray) -> Image.Image:
    """RGBA with the sheet's own background green removed (by distance to it, so a green brick stays) and green
    spill taken off the edges."""
    bg = np.median(np.concatenate([rgb[:8, :8].reshape(-1, 3), rgb[:8, -8:].reshape(-1, 3), rgb[-8:, :8].reshape(-1, 3)]), axis=0)
    d = np.sqrt(((rgb.astype(float) - bg) ** 2).sum(axis=2))
    alpha = np.clip((d - 70) * 255 / 70, 0, 255)                         # <70 from the green: gone; >140: solid
    r, g, b = (rgb[..., k].astype(int) for k in range(3))
    edge = (alpha < 255) & (g > np.maximum(r, b))
    g = np.where(edge, np.maximum(r, b), g)                              # despill the soft edge only
    return Image.fromarray(np.dstack([r, g, b, alpha]).astype(np.uint8), "RGBA")


def bbox(im: Image.Image) -> Image.Image:
    a = np.array(im.getchannel("A")) > 40
    ys, xs = np.where(a)
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def fit(im: Image.Image, w: int, h: int, *, rect: bool, raw: Image.Image | None = None) -> Image.Image:
    if rect:
        src = (raw or im).convert("RGB")
        mx, my = int(src.width * 0.025), int(src.height * 0.07)    # trim the rounded rim
        src = src.crop((mx, my, src.width - mx, src.height - my))
        r = src.width / src.height
        if abs(r - w / h) / (w / h) < 0.25:                         # close: stretch to the exact size
            return src.resize((w, h), Image.LANCZOS).convert("RGBA")
        from PIL import ImageFilter                                 # far: whole picture on a blurred copy of itself
        k = max(w / src.width, h / src.height)
        back = src.resize((round(src.width * k), round(src.height * k)), Image.LANCZOS)
        back = back.crop(((back.width - w) // 2, (back.height - h) // 2, (back.width - w) // 2 + w, (back.height - h) // 2 + h))
        back = back.filter(ImageFilter.GaussianBlur(max(w, h) / 40))
        k = min(w / src.width, h / src.height)
        front = src.resize((round(src.width * k), round(src.height * k)), Image.LANCZOS)
        back.paste(front, ((w - front.width) // 2, (h - front.height) // 2))
        return back.convert("RGBA")
    k = min(w / im.width, h / im.height)
    obj = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(obj, ((w - obj.width) // 2, (h - obj.height) // 2))
    return canvas


def rows(alpha: np.ndarray) -> list[tuple[int, int]]:
    on = (alpha > 120).sum(axis=1) > 3
    bands, start = [], None
    for y, v in enumerate(on):
        if v and start is None:
            start = y
        elif not v and start is not None:
            bands.append((start, y)); start = None
    if start is not None:
        bands.append((start, len(on)))
    bands = [b for b in bands if b[1] - b[0] > 6]
    merged, carry = [], None  # small bands (the floor logo's bubbles) join the band below them
    for b in bands:
        if carry is not None:
            b, carry = (carry, b[1]), None
        if b[1] - b[0] < 30:
            carry = b[0]
            continue
        merged.append(b)
    return merged


def main(sheet1: str, sheet2: str, out: str) -> None:
    out_dir = Path(out); out_dir.mkdir(parents=True, exist_ok=True)
    s1 = key_out(np.array(Image.open(sheet1).convert("RGB")))
    cw, ch = s1.width / 4, s1.height / 4
    for i, name in enumerate(SQUARES):
        cell = s1.crop((int(i % 4 * cw), int(i // 4 * ch), int((i % 4 + 1) * cw), int((i // 4 + 1) * ch)))
        obj = bbox(cell)
        side = int(max(obj.width, obj.height) * 1.06)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.alpha_composite(obj, ((side - obj.width) // 2, (side - obj.height) // 2))
        sq.resize((256, 256), Image.LANCZOS).save(out_dir / f"{name}.png")
    raw2 = Image.open(sheet2).convert("RGB")
    s2 = key_out(np.array(raw2))
    bands = rows(np.array(s2.getchannel("A")))
    print(f"sheet 2: {len(bands)} rows found (expected {len(STRIPS)})")
    for name, (y0, y1) in zip(STRIPS, bands):
        band = s2.crop((0, y0, s2.width, y1))
        xs = np.where((np.array(band.getchannel("A")) > 120).any(axis=0))[0]
        obj = bbox(band)
        kind = name.split("-")[0]
        w, h = SIZE[kind]
        raw = raw2.crop((xs.min(), y0, xs.max() + 1, y1))  # solid pieces keep their own pixels (a green brick stays green)
        fit(obj, w, h, rect=kind in RECT, raw=raw).save(out_dir / f"{name}.png")
        print(f"  {name:18} {obj.width}x{obj.height} -> {w}x{h}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
