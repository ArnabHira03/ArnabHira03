import base64
import io
import math
import re
from pathlib import Path

import numpy as np
from fontTools import subset
from fontTools.pens.basePen import BasePen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
CUTS = ("heavy", "body", "bold")
FONT = {c: TTFont(HERE / f"fonts/{c}.ttf") for c in CUTS}
GLYPHS = {c: f.getGlyphSet() for c, f in FONT.items()}
CMAP = {c: f.getBestCmap() for c, f in FONT.items()}
UPM = FONT["heavy"]["head"].unitsPerEm


def num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if "." in f"{v:.1f}" else f"{v:.1f}"


def width(text, size, cut="heavy"):
    return sum(GLYPHS[cut][CMAP[cut][ord(c)]].width for c in text) * size / UPM


def outline(text, size, x, y, cut="heavy", skip=""):
    pen = SVGPathPen(GLYPHS[cut], ntos=num)
    k = size / UPM
    for c in text:
        g = GLYPHS[cut][CMAP[cut][ord(c)]]
        if c not in skip:
            g.draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
        x += g.width * k
    return pen.getCommands()


class Flat(BasePen):
    def __init__(self, glyphs):
        super().__init__(glyphs)
        self.loops = []

    def _moveTo(self, pt):
        self.loops.append([pt])

    def _lineTo(self, pt):
        self.loops[-1].append(pt)

    def _qCurveToOne(self, c, e):
        s = self.loops[-1][-1]
        for i in range(1, 7):
            t = i / 6
            self.loops[-1].append(tuple((1 - t) ** 2 * s[k] + 2 * t * (1 - t) * c[k] + t * t * e[k] for k in (0, 1)))


def thin(points, slack):
    if len(points) < 3:
        return points
    (x0, y0), (x1, y1) = points[0], points[-1]
    span = math.hypot(x1 - x0, y1 - y0)
    far, at = 0.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        gap = abs((x1 - x0) * (y0 - py) - (x0 - px) * (y1 - y0)) / span if span else math.hypot(px - x0, py - y0)
        if gap > far:
            far, at = gap, i
    if far <= slack:
        return [points[0], points[-1]]
    return thin(points[: at + 1], slack)[:-1] + thin(points[at:], slack)


SHAPES = {}


def shape(c, cut="body", slack=7):
    if (c, cut) not in SHAPES:
        pen = Flat(GLYPHS[cut])
        GLYPHS[cut][CMAP[cut][ord(c)]].draw(pen)
        loops = []
        for loop in pen.loops:
            if loop[0] == loop[-1]:
                loop = loop[:-1]
            half = len(loop) // 2
            kept = thin(loop[: half + 1], slack)[:-1] + thin(loop[half:] + [loop[0]], slack)[:-1]
            if len(kept) > 2:
                loops.append(kept)
        SHAPES[c, cut] = loops
    return SHAPES[c, cut]


def curved(text, size, radius, start, clockwise):
    k = size / UPM * 10
    turn = 1 if clockwise else -1
    u, out, px, py = 0.0, "", 0, 0
    for c in text:
        w = GLYPHS["body"][CMAP["body"][ord(c)]].width * k
        a = start + turn * (u + w / 2) / (radius * 10)
        heading = a + turn * math.pi / 2
        cos, sin = math.cos(heading), math.sin(heading)
        ox = radius * 10 * math.cos(a) - cos * w / 2
        oy = radius * 10 * math.sin(a) - sin * w / 2
        for loop in shape(c):
            pts = [(round(ox + k * (cos * x + sin * y)), round(oy + k * (sin * x - cos * y))) for x, y in loop]
            steps = [(pts[0][0] - px, pts[0][1] - py)] + [(q[0] - r[0], q[1] - r[1]) for r, q in zip(pts, pts[1:])]
            px, py = pts[0]
            moves = "".join(f"{' ' if i and dx >= 0 else ''}{dx}{' ' if dy >= 0 else ''}{dy}" for i, (dx, dy) in enumerate(steps[1:]) if dx or dy)
            out += f"m{steps[0][0]}{' ' if steps[0][1] >= 0 else ''}{steps[0][1]}l{moves}z"
        u += w
    return out


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def embedded_font(messages):
    f = TTFont(HERE / "fonts/body.ttf", recalcTimestamp=False)
    options = subset.Options()
    options.layout_features = []
    options.hinting = False
    s = subset.Subsetter(options)
    s.populate(text="".join(sorted(set("".join(messages)))) + " ")
    s.subset(f)
    f.flavor = "woff2"
    buf = io.BytesIO()
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


class Letters:
    def __init__(self, messages):
        self.i = 0
        self.stream = re.sub("[^A-Z]", "", " ".join(messages).upper())

    def one(self, x, y, turn, scale):
        c = self.stream[self.i % len(self.stream)]
        self.i += 1
        k = scale * 100 / UPM
        half = GLYPHS["bold"][CMAP["bold"][ord(c)]].width / 2
        cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        out = ""
        for loop in shape(c, "bold", 14):
            spots = []
            for px, py in loop:
                a, b = (px - half) * k, 35 * scale - py * k
                spots.append((round(x * 10 + a * cos - b * sin), round(y * 10 + a * sin + b * cos)))
            moves = "".join(
                f"{' ' if i and q[0] >= r[0] else ''}{q[0] - r[0]}{' ' if q[1] >= r[1] else ''}{q[1] - r[1]}"
                for i, (r, q) in enumerate(zip(spots, spots[1:]))
                if q != r
            )
            if moves:
                out += f"M{spots[0][0]} {spots[0][1]}l{moves}z"
        return out


def drawn(tone, bits):
    return f'<path class="{tone}" transform="scale(.1)" d="{"".join(bits)}"/>' if bits else ""


def ink(text, size, pad=40):
    img = Image.new("L", (int(width(text, size)) + pad * 2, int(size * 1.1)), 0)
    draw = ImageDraw.Draw(img)
    face = ImageFont.truetype(str(HERE / "fonts/heavy.ttf"), size)
    x, base = pad, int(size * 0.95)
    for c in text:
        draw.text((x, base), c, fill=255, font=face, anchor="ls")
        x += width(c, size)
    ys, xs = np.nonzero(np.asarray(img) > 128)
    return xs - pad, ys - base
