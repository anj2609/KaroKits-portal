"""KIT. Building blocks for a game's app icon, `icon.png`: the picture the Game Hub shows for the game on
its cards, in the library and on the game's page (hub rules §3). Used from the game's tools/make-art.py:

    import sys; sys.path.insert(0, str(ROOT / "tools"))
    from icon_kit import Icon

    ic = Icon(top="#1B6FA8", bottom="#040B1F")            # the card's palette, a full-bleed gradient
    ic.backdrop(SPR / "backdrop.png", dim=0.35)           # optional: the game's own backdrop behind
    ic.glow("#4FE3E0", center=(0.5, 0.48), radius=0.42)  # light behind the hero
    ic.rays("#FFFFFF", n=14, strength=0.10)               # optional sunburst
    ic.add(SPR / "mascot.png", center=(0.5, 0.55), height=0.62)            # the hero, big
    ic.add(SPR / "gem.png", center=(0.78, 0.30), height=0.24, angle=-14)  # a supporting piece
    ic.sparkles("#FFD23F", n=6)
    ic.draw(lambda d, s: ...)                            # anything else, drawn with ImageDraw at 1024 px
    ic.save(ROOT, "<game id>")                           # icon.png + the QA preview

What makes a good hub icon: ONE idea a player recognises at 60 px (the hero object of the game, big,
centred, slightly tilted for life), the game's own palette, a lit background with depth (gradient, glow,
the backdrop), 2 or 3 pieces at most. Never letters, words or the title (the hub prints the title under
it), never a brand's logo. The square is full-bleed and opaque: the hub and the phone round the corners.
`save` writes the 1024 x 1024 RGB `icon.png` at the project root and `production/qa/evidence/<id>/
icon-preview.png` (the icon rounded at hub sizes on dark and light), the one image to look at.
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SIZE = 1024


def rgb(c):
    """'#RRGGBB', 'RRGGBB' or an (r, g, b) tuple -> (r, g, b)."""
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c[:3])


def _sprite(src):
    im = src if isinstance(src, Image.Image) else Image.open(src)
    return im.convert("RGBA")


class Icon:
    def __init__(self, top, bottom=None, angle=0.0):
        """A full-bleed gradient from `top` to `bottom` (one colour when bottom is None). `angle` turns
        the gradient in degrees (0 = top to bottom, 45 = top-left to bottom-right)."""
        a, b = rgb(top), rgb(bottom if bottom is not None else top)
        g = Image.linear_gradient("L").resize((SIZE, SIZE))
        if angle:
            big = g.resize((SIZE * 2, SIZE * 2)).rotate(-angle, resample=Image.BICUBIC)
            g = big.crop((SIZE // 2, SIZE // 2, SIZE // 2 + SIZE, SIZE // 2 + SIZE))
        self.img = Image.composite(Image.new("RGBA", (SIZE, SIZE), (*b, 255)), Image.new("RGBA", (SIZE, SIZE), (*a, 255)), g)

    # --- background ---------------------------------------------------------------------------------
    def backdrop(self, src, dim=0.3, blur=0, focus=(0.5, 0.5)):
        """The game's own backdrop, cropped to a square around `focus` (shares of its width and height),
        darkened by `dim` (0..1) and softened by `blur` px, so the hero stands out on it."""
        im = _sprite(src)
        side = min(im.size)
        cx, cy = focus[0] * im.width, focus[1] * im.height
        x0 = int(min(max(cx - side / 2, 0), im.width - side))
        y0 = int(min(max(cy - side / 2, 0), im.height - side))
        im = im.crop((x0, y0, x0 + side, y0 + side)).resize((SIZE, SIZE), Image.LANCZOS)
        if blur:
            im = im.filter(ImageFilter.GaussianBlur(blur))
        self.img.alpha_composite(im)
        if dim:
            self.img.alpha_composite(Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, int(255 * dim))))
        return self

    def glow(self, color, center=(0.5, 0.5), radius=0.42, strength=0.6):
        """A soft light (radial) behind the hero."""
        r = int(radius * SIZE)
        mask = Image.new("L", (SIZE, SIZE), 0)
        cx, cy = center[0] * SIZE, center[1] * SIZE
        ImageDraw.Draw(mask).ellipse((cx - r, cy - r, cx + r, cy + r), fill=int(255 * strength))
        mask = mask.filter(ImageFilter.GaussianBlur(r * 0.45))
        layer = Image.new("RGBA", (SIZE, SIZE), (*rgb(color), 255))
        layer.putalpha(mask)
        self.img.alpha_composite(layer)
        return self

    def rays(self, color, n=12, strength=0.12, center=(0.5, 0.5)):
        """A soft sunburst of `n` rays from `center`, fading out towards the edges."""
        mask = Image.new("L", (SIZE * 2, SIZE * 2), 0)
        d = ImageDraw.Draw(mask)
        cx, cy, far = center[0] * SIZE * 2, center[1] * SIZE * 2, SIZE * 3
        for i in range(n):
            a0 = 2 * math.pi * i / n
            a1 = a0 + math.pi / n
            d.polygon([(cx, cy), (cx + far * math.cos(a0), cy + far * math.sin(a0)),
                       (cx + far * math.cos(a1), cy + far * math.sin(a1))], fill=int(255 * strength))
        mask = mask.resize((SIZE, SIZE), Image.LANCZOS).filter(ImageFilter.GaussianBlur(6))
        fade = Image.new("L", (SIZE, SIZE), 0)
        r = int(SIZE * 0.62)
        ImageDraw.Draw(fade).ellipse((center[0] * SIZE - r, center[1] * SIZE - r, center[0] * SIZE + r, center[1] * SIZE + r), fill=255)
        mask = ImageChops.multiply(mask, fade.filter(ImageFilter.GaussianBlur(r * 0.35)))
        layer = Image.new("RGBA", (SIZE, SIZE), (*rgb(color), 255))
        layer.putalpha(mask)
        self.img.alpha_composite(layer)
        return self

    def vignette(self, strength=0.35):
        """Darker corners, for depth."""
        mask = Image.new("L", (SIZE, SIZE), int(255 * strength))
        r = int(SIZE * 0.55)
        ImageDraw.Draw(mask).ellipse((SIZE / 2 - r, SIZE / 2 - r, SIZE / 2 + r, SIZE / 2 + r), fill=0)
        layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 255))
        layer.putalpha(mask.filter(ImageFilter.GaussianBlur(SIZE * 0.12)))
        self.img.alpha_composite(layer)
        return self

    # --- pieces -------------------------------------------------------------------------------------
    def add(self, src, center=(0.5, 0.52), height=0.6, angle=0.0, shadow=True, outline=None):
        """Places a sprite (a path or an Image, transparent around its shape) with its centre at `center`
        (shares of the icon), `height` of the icon tall, turned `angle` degrees (counter-clockwise),
        with a soft drop shadow, and an optional `outline` colour around its shape (helps on busy
        backgrounds)."""
        sp = _sprite(src)
        h = int(height * SIZE)
        w = max(1, round(sp.width * h / sp.height))
        sp = sp.resize((w, h), Image.LANCZOS)
        if angle:
            sp = sp.rotate(angle, resample=Image.BICUBIC, expand=True)
        x, y = int(center[0] * SIZE - sp.width / 2), int(center[1] * SIZE - sp.height / 2)
        alpha = sp.getchannel("A")
        if shadow:
            sh = Image.new("RGBA", sp.size, (0, 0, 0, 255))
            sh.putalpha(alpha.point(lambda v: int(v * 0.45)))
            pad = 60
            big = Image.new("RGBA", (sp.width + 2 * pad, sp.height + 2 * pad), (0, 0, 0, 0))
            big.alpha_composite(sh, (pad, pad))
            big = big.filter(ImageFilter.GaussianBlur(18))
            self._paste(big, x - pad, y - pad + int(SIZE * 0.025))
        if outline is not None:
            ring = alpha.filter(ImageFilter.MaxFilter(13))
            ol = Image.new("RGBA", sp.size, (*rgb(outline), 255))
            ol.putalpha(ring)
            self._paste(ol, x, y)
        self._paste(sp, x, y)
        return self

    def sparkles(self, color="#FFFFFF", n=6, seed=1, size=(18, 46), keep_clear=(0.5, 0.52, 0.30)):
        """`n` four-pointed sparkles, placed away from the circle `keep_clear` (cx, cy, r as shares)
        so they never sit on the hero."""
        rnd = random.Random(seed)
        d = ImageDraw.Draw(self.img)
        c = rgb(color)
        placed = 0
        for _ in range(400):
            if placed >= n:
                break
            x, y = rnd.uniform(0.08, 0.92), rnd.uniform(0.08, 0.92)
            if math.hypot(x - keep_clear[0], y - keep_clear[1]) < keep_clear[2]:
                continue
            s = rnd.uniform(*size)
            px, py = x * SIZE, y * SIZE
            t = s * 0.22
            d.polygon([(px, py - s), (px + t, py - t), (px + s, py), (px + t, py + t),
                       (px, py + s), (px - t, py + t), (px - s, py), (px - t, py - t)], fill=(*c, 235))
            placed += 1
        return self

    def draw(self, fn):
        """Anything else: fn(ImageDraw.Draw(image), SIZE) on the 1024 px RGBA icon."""
        fn(ImageDraw.Draw(self.img), SIZE)
        return self

    def _paste(self, layer, x, y):
        box = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        box.paste(layer, (x, y), layer)
        self.img.alpha_composite(box)

    # --- output -------------------------------------------------------------------------------------
    def save(self, root, game_id):
        """Writes `<root>/icon.png` (1024 x 1024, RGB, opaque) and the QA preview
        `<root>/production/qa/evidence/<game_id>/icon-preview.png`. Returns the icon's path."""
        root = Path(root)
        out = root / "icon.png"
        self.img.convert("RGB").save(out, optimize=True)
        qa = root / "production" / "qa" / "evidence" / game_id
        qa.mkdir(parents=True, exist_ok=True)
        preview(out, qa / "icon-preview.png")
        return out


def preview(icon_path, out_path):
    """The icon as the hub and a phone show it: rounded, at 180, 120 and 60 px, on dark and on light."""
    src = Image.open(icon_path).convert("RGB")
    sizes, pad = (180, 120, 60), 24
    w = pad + sum(s + pad for s in sizes)
    sheet = Image.new("RGB", (w, 2 * (180 + 2 * pad)), (17, 17, 20))
    ImageDraw.Draw(sheet).rectangle((0, 180 + 2 * pad, w, sheet.height), fill=(236, 236, 240))
    for row in range(2):
        x = pad
        for s in sizes:
            im = src.resize((s * 4, s * 4), Image.LANCZOS)
            mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=int(im.width * 0.225), fill=255)
            im, mask = im.resize((s, s), Image.LANCZOS), mask.resize((s, s), Image.LANCZOS)
            y = row * (180 + 2 * pad) + pad + (180 - s) // 2
            sheet.paste(im, (x, y), mask)
            x += s + pad
    sheet.save(out_path)
