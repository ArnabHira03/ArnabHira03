import base64
import io
import math
import random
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
ART = HERE.parent / "art"
CUTS = ("heavy", "body", "bold")
FONT = {c: TTFont(HERE / f"fonts/{c}.ttf") for c in CUTS}
GLYPHS = {c: f.getGlyphSet() for c, f in FONT.items()}
CMAP = {c: f.getBestCmap() for c, f in FONT.items()}
UPM = FONT["heavy"]["head"].unitsPerEm
MESSAGES = (HERE / "messages.txt").read_text().splitlines()

THEMES = {
    "light": {"bg": "#ffffff", "ink": "#0a0a0a", "sil": "#6b7178"},
    "dark": {"bg": "#000000", "ink": "#ffffff", "sil": "#8e949b"},
}

LEFT, WIDE = -28, 926
RIGHT = LEFT + WIDE
MID = LEFT + WIDE / 2
CONTACTS = ()
PITCH, RADIUS = 220, 110
BEND_L, BEND_R, FALL_X = 190, 680, 742
FALL_TOP, FALL_END = 172, 330
RUNS = [440 + PITCH * i for i in range(6)]
LANES, LOOP, FPS = 10, 1300, 24
SPILL = 72

PROJECTS = [
    ("steady", "STEADY", "A daily checklist that lives on your desktop.", "A daily desktop checklist."),
    ("rem", "REM", "Local memory for your AI assistants.", "Local memory for AI."),
    ("historian", "HISTORIAN", "Ask a repo why. The answer cites its commits.", "Ask a repo why."),
    ("bluff", "BLUFF", "A card game for friends, on their phones.", "A card game for friends."),
    ("pinpoint", "PINPOINT", "Comment pins on live web pages.", "Comments on live pages."),
]


def num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if "." in f"{v:.1f}" else f"{v:.1f}"


def width(text, size, cut="heavy"):
    return sum(GLYPHS[cut][CMAP[cut][ord(c)]].width for c in text) * size / UPM


def outline(text, size, x, y, cut="heavy"):
    pen = SVGPathPen(GLYPHS[cut], ntos=num)
    k = size / UPM
    for c in text:
        g = GLYPHS[cut][CMAP[cut][ord(c)]]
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


def shape(c):
    if c not in SHAPES:
        pen = Flat(GLYPHS["body"])
        GLYPHS["body"][CMAP["body"][ord(c)]].draw(pen)
        loops = []
        for loop in pen.loops:
            if loop[0] == loop[-1]:
                loop = loop[:-1]
            half = len(loop) // 2
            kept = thin(loop[: half + 1], 7)[:-1] + thin(loop[half:] + [loop[0]], 7)[:-1]
            if len(kept) > 2:
                loops.append(kept)
        SHAPES[c] = loops
    return SHAPES[c]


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


def embedded_font():
    f = TTFont(HERE / "fonts/body.ttf", recalcTimestamp=False)
    options = subset.Options()
    options.layout_features = []
    options.hinting = False
    s = subset.Subsetter(options)
    s.populate(text="".join(sorted(set("".join(MESSAGES)))) + " ")
    s.subset(f)
    f.flavor = "woff2"
    buf = io.BytesIO()
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def choose(index, size, used, beside):
    dice = random.Random(index * 7 + 5)
    widths = {t: width(t, size, "body") for t in MESSAGES}
    best, score = None, math.inf
    for _ in range(6000):
        pool = sorted(MESSAGES, key=lambda t: used.get(t, 0) + dice.random() * 1.2)
        picked, total = [], 0.0
        for t in pool[:16]:
            if t not in beside and total + widths[t] + 14 * (len(picked) + 1) <= LOOP:
                picked.append(t)
                total += widths[t]
        gap = (LOOP - total) / len(picked)
        cost = max(0.0, gap - 17) * 3 + sum(used.get(t, 0) for t in picked)
        if cost < score:
            best, score = (picked, gap), cost
        if score == 0:
            break
    for t in best[0]:
        used[t] = used.get(t, 0) + 1
    return best[0], best[1], widths


class Lane:
    def __init__(self, index, used, beside):
        self.index = index
        self.offset = 1 - 2 * index / (LANES - 1)
        self.size = 10 + 2.6 * (1 - abs(self.offset))
        self.middle = 7.6 + (4 - index) * 8.8 if index < 5 else -5.4 - (index - 5) * 9.1
        self.d = self.middle - 0.34 * self.size
        self.frames = round(LOOP / (25 + (index * 7) % 11) * FPS)
        self.period = self.frames / FPS
        self.speed = LOOP / self.period
        self.tone = "s" if abs(self.offset) > 0.7 or index % 5 == 2 else "i"
        picked, gap, widths = choose(index, self.size, used, beside)
        self.gap = gap
        self.items, u = [], index * 137.0
        for text in picked:
            self.items.append((text, u, widths[text]))
            u += widths[text] + gap
        self.pieces = self.split()

    def split(self):
        out = []
        for text, u, _ in self.items:
            chunk, start, pos = "", u, u
            for word in re.findall(r"\S+\s*", text):
                w = width(word, self.size, "body")
                if chunk and pos + w - start > 118:
                    out.append((chunk, start % LOOP, pos - start))
                    chunk, start = "", pos
                chunk += word
                pos += w
            out.append((chunk, start % LOOP, pos - start))
        return out

    def centre(self, run):
        return RUNS[run] + (self.middle if run % 2 == 0 else -self.middle)


def build_lanes():
    lanes, used = [], {}
    for i in range(LANES):
        beside = {t for lane in lanes[-2:] for t, _, _ in lane.items}
        lanes.append(Lane(i, used, beside))
    for lane in lanes:
        s = 0.0
        lane.at = {"fall": s}
        s += FALL_END - FALL_TOP
        lane.at["turn"] = s
        s += (RADIUS + lane.d) * math.pi / 2
        for i in range(6):
            lane.at[f"run{i}"] = s
            s += {0: 632 - BEND_L}.get(i, BEND_R - BEND_L)
            if i < 5:
                lane.at[f"bend{i}"] = s
                s += math.pi * (RADIUS - lane.d if i % 2 == 0 else RADIUS + lane.d)
    return lanes


class River:
    def __init__(self, lanes):
        self.lanes = lanes
        self.css, self.seen = {}, set()

    def straight(self, lane, key, length, place):
        bits = ""
        for text, u, w in lane.items:
            p = (u - lane.at[key]) % LOOP - LOOP
            while p < length:
                if p + w > -LOOP:
                    bits += f'<tspan x="{num(p)}">{esc(text)}</tspan>'
                p += LOOP
        return f'<g transform="{place}"><text class="x {lane.tone}" font-size="{num(lane.size)}" style="animation:x {lane.period:.4f}s steps({lane.frames}) infinite">{bits}</text></g>'

    def arc(self, lane, key, centre, radius, low, high, clockwise, start):
        turn = 1 if clockwise else -1
        moving = math.ceil(((high - low) * radius + 132) / lane.speed * FPS)
        full = moving / FPS * lane.speed
        first = high - full / radius
        a0, a1 = math.degrees(first) * turn, math.degrees(high) * turn
        name = f"k{lane.index}{key[0]}{int(clockwise)}{round(math.degrees(low))}"
        self.css[name] = (
            f"@keyframes {name}{{0%{{transform:rotate({a0:.2f}deg);visibility:visible;animation-timing-function:steps({moving})}}"
            f"{moving / lane.frames * 100:.4f}%,100%{{transform:rotate({a1:.2f}deg);visibility:hidden}}}}"
        )
        out = ""
        for j, (text, u, _) in enumerate(lane.pieces):
            wait = round(((lane.at[key] + first * radius - u) % LOOP) / lane.speed * FPS) % lane.frames
            gone = (lane.frames - wait) % lane.frames
            angle = a1 if gone >= moving else a0 + math.degrees(gone / FPS * lane.speed / radius) * turn
            shown = ' visibility="hidden"' if gone >= moving else ""
            out += f'<g class="a" transform="rotate({angle:.1f})"{shown} style="animation:{name} {lane.period:.4f}s linear -{gone / FPS:.4f}s infinite">{self.piece(f"{lane.index}{key[0]}{int(clockwise)}{j}", lane, text, radius, start, clockwise)}</g>'
        return f'<g transform="translate({centre[0]} {centre[1]})">{out}</g>'

    def piece(self, name, lane, text, radius, start, clockwise):
        if name in self.seen:
            return f'<use href="#z{name}"/>'
        self.seen.add(name)
        return f'<path id="z{name}" class="{lane.tone}" transform="scale(.1)" d="{curved(text, lane.size, radius, start, clockwise)}"/>'

    def draw(self, top, bottom):
        self.css, self.seen = {}, set()
        groups = {}

        def put(clip, svg):
            groups.setdefault(clip, []).append(svg)

        for lane in self.lanes:
            if top < FALL_END:
                put(("f", LEFT, FALL_TOP, WIDE, FALL_END - FALL_TOP), self.straight(lane, "fall", FALL_END - FALL_TOP, f"translate({num(FALL_X + lane.d)} {FALL_TOP}) rotate(90)"))
            if top < RUNS[0] < bottom + 1 or (top <= RUNS[0] and lane.d > -14):
                put(("t", 632, FALL_END, 400, 300), self.arc(lane, "turn", (632, FALL_END), RADIUS + lane.d, 0.0, math.pi / 2, True, 0.0))
            for i, y in enumerate(RUNS):
                if top < lane.centre(i) < bottom:
                    if i % 2 == 0:
                        x0 = 632 if i == 0 else BEND_R
                        put((f"l{i}", BEND_L, y - 80, x0 - BEND_L, 160), self.straight(lane, f"run{i}", x0 - BEND_L, f"translate({x0} {num(y + lane.d)}) rotate(180)"))
                    else:
                        end = 690 if i == 5 else BEND_R
                        put((f"l{i}", BEND_L, y - 80, end - BEND_L, 160), self.straight(lane, f"run{i}", end - BEND_L, f"translate({BEND_L} {num(y - lane.d)})"))
                if i == 5:
                    continue
                left = i % 2 == 0
                r = RADIUS - lane.d if left else RADIUS + lane.d
                cy = y + RADIUS
                if cy + r + 10 > top and cy - r - 10 < bottom:
                    edge = math.acos(min(1.0, (RADIUS - 8) / r)) + 0.05
                    low = math.pi - edge if y + PITCH <= top else 0.0
                    high = edge if y >= bottom else math.pi
                    clip = (f"b{i}", LEFT - 40, y - 80, BEND_L - LEFT + 40, 400) if left else (f"b{i}", BEND_R, y - 80, 400, 400)
                    put(clip, self.arc(lane, f"bend{i}", (BEND_L if left else BEND_R, cy), r, low, high, not left, -math.pi / 2))
        body, clips = "", ""
        for (name, x, y, w, h), parts in groups.items():
            clips += f'<clipPath id="c{name}"><path d="M{x} {y}h{w}v{h}h{-w}z"/></clipPath>'
            body += f'<g clip-path="url(#c{name})">{"".join(parts)}</g>'
        return f'<defs>{clips}</defs><g class="w">{body}</g>', "".join(self.css.values())


LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
STREAM = re.sub("[^A-Z]", "", " ".join(MESSAGES).upper())
SMALL = "<defs>" + "".join(f'<path id="{c}" d="{outline(c, 10, -width(c, 10, "bold") / 2, 3.5, "bold")}"/>' for c in LETTERS) + "</defs>"


class Letters:
    def __init__(self):
        self.i = 0

    def one(self, x, y, turn, scale, extra=""):
        c = STREAM[self.i % len(STREAM)]
        self.i += 1
        return f'<use href="#{c}" transform="translate({x:.0f} {y:.0f}) rotate({turn:.0f}) scale({scale:.2f})"{extra}/>'


def arrow(x, y, size):
    s = size
    t = s * 0.27
    return f'<path class="i" d="M{num(x)} {num(y - s / 2 - t / 2)}h{num(s * 0.5)}v{num(-(s - t) / 2)}l{num(s * 0.56)} {num(s / 2)}l{num(-s * 0.56)} {num(s / 2)}v{num(-(s - t) / 2)}h{num(-s * 0.5)}z"/>'


def hero(rng):
    size, base = 236, 176
    x0 = -4
    letters = Letters()
    box = (870, 440)
    img = Image.new("L", box, 0)
    draw = ImageDraw.Draw(img)
    face = ImageFont.truetype(str(HERE / "fonts/heavy.ttf"), size)
    x = x0
    for c in "ARNAB":
        draw.text((x, base), c, fill=255, font=face, anchor="ls")
        x += width(c, size)
    end = x
    ys, xs = np.nonzero(np.asarray(img) > 128)
    weight = np.clip((xs - (end - 205)) / 205, 0, 1) ** 2.1 + 1e-9
    pick = rng.choice(len(xs), size=760, p=weight / weight.sum())
    bites = "".join(letters.one(xs[i], ys[i], rng.uniform(-60, 60), rng.uniform(0.45, 0.95)) for i in pick)
    fall = ""
    for g in range(16):
        bits = ""
        for _ in range(34):
            t = rng.random() ** 1.3 * 0.94
            sx, sy = end - rng.uniform(4, 34), rng.uniform(16, 172)
            land = FALL_X + rng.uniform(-46, 46)
            px = sx + (land - sx) * t + 40 * math.sin(t * math.pi) + rng.normal(0, 5 + 13 * (1 - t))
            py = sy + (FALL_TOP + 6 - sy) * t * t + rng.normal(0, 9)
            bits += letters.one(px, max(-8, py), rng.uniform(-50, 50), rng.uniform(0.6, 1.1))
        fall += f'<g class="p" style="animation:p{4 + g % 5} {4 + g % 5}s -{round(g * 0.73 * FPS) / FPS:.4f}s infinite">{bits}</g>'
    name = f'<path class="i" d="{outline("ARNAB", size, x0, base)}"/><path class="i" d="{outline("HIRA", size, x0, 372)}"/><g class="b">{bites}</g><g class="i">{fall}</g>'
    lines = ["CS student.", "I build things", "that remember."]
    wide = "".join(f'<path d="{outline(t, 26, 470, 262 + i * 34, "body")}"/>' for i, t in enumerate(lines))
    slim = "".join(f'<path d="{outline(t, 36, 440, 250 + i * 45, "body")}"/>' for i, t in enumerate(lines))
    return SMALL + name + f'<g class="i d">{wide}</g><g class="i n">{slim}</g>'


def bank(i, label, line, short):
    x = 300 if i % 2 == 0 else 0
    top = RUNS[i]
    size = 92
    w = width(label, size)
    y = top + 122
    return (
        f'<path class="i" d="{outline(label, size, x, y)}"/>{arrow(x + w + 16, y - 9, 46)}'
        f'<path class="i d" d="{outline(line, 20, x + 2, y + 29, "body")}"/><path class="i n" d="{outline(short, 33, x + 1, y + 33, "body")}"/>'
    )


def scatter(rng, lanes):
    letters = Letters()
    out = ""
    last = RIGHT - 12 - 46 - 6
    for g in range(16):
        bits = ""
        for _ in range(26):
            t = rng.beta(1.25, 1.9)
            x = 648 + t * (last - 648)
            lane = lanes[int(rng.integers(LANES))]
            y = lane.centre(5) + rng.normal(0, 1 + 52 * t**1.4)
            if y > RUNS[5] + SPILL - 12 or (x < 742 and y < RUNS[5] - 50):
                continue
            bits += letters.one(x, y, rng.normal(0, 4 + 52 * t), rng.uniform(0.8, 1.05) + 0.2 * t, ' class="s"' if lane.tone == "s" else "")
        out += f'<g class="q" style="animation:q{5 + g % 4} {5 + g % 4}s -{round(g * 0.83 * FPS) / FPS:.4f}s infinite">{bits}</g>'
    return (
        SMALL
        + '<defs><linearGradient id="e" gradientUnits="userSpaceOnUse" x1="470" x2="668" y1="0" y2="0"><stop offset="0" class="e0"/><stop offset="1" class="e1"/></linearGradient></defs>'
        + f'<path fill="url(#e)" d="M470 {RUNS[5] - 60}H700V{RUNS[5] + 60}H470z"/><g class="i">{out}</g>'
    )


def drift(name, seconds, dx0, dy0, dx1, dy1):
    n = seconds * FPS
    a, b = n // 4, n // 4 * 3
    def at(k):
        t = k / n
        return f"transform:translate({dx0 + (dx1 - dx0) * t:.1f}px,{dy0 + (dy1 - dy0) * t * t:.1f}px)"
    return (
        f"@keyframes {name}{seconds}{{0%{{{at(0)};opacity:0;animation-timing-function:steps({a})}}{a / n * 100:.3f}%{{{at(a)};opacity:1;animation-timing-function:steps({b - a})}}"
        f"{b / n * 100:.3f}%{{{at(b)};opacity:1;animation-timing-function:steps({n - b})}}100%{{{at(n)};opacity:0}}}}"
    )


DRIFT = "".join(drift("p", d, -16, -12, 14, 38) for d in range(4, 9)) + "".join(drift("q", d, -24, 0, 46, 0) for d in range(5, 9))


def sheet(theme, font, title, x, y, w, h, body, extra=""):
    t = THEMES[theme]
    css = (
        f"@font-face{{font-family:Archivo;src:url(data:font/woff2;base64,{font}) format('woff2')}}"
        f".i{{fill:{t['ink']}}}.s{{fill:{t['sil']}}}.b{{fill:{t['bg']}}}.n{{display:none}}"
        "text{font-family:Archivo,Arial,sans-serif;font-kerning:none;white-space:pre;text-rendering:geometricPrecision}"
        f"@keyframes x{{to{{transform:translateX({LOOP}px)}}}}{DRIFT}"
        f".e0{{stop-color:{t['bg']};stop-opacity:0}}.e1{{stop-color:{t['bg']}}}"
        f"{extra}@media(max-width:560px){{.d{{display:none}}.n{{display:inline}}}}"
        "@media(prefers-reduced-motion:reduce){.x,.a,.p,.q{animation:none!important}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{num(x)} {num(y)} {num(w)} {num(h)}" width="{num(w)}" height="{num(h)}" role="img"><title>{title}</title><style>{css}</style>'
        f'<path class="b" d="M{num(x - 1)} {num(y - 1)}h{num(w + 2)}v{num(h + 2)}h{num(-w - 2)}z"/>{body}</svg>\n'
    )


def main():
    ART.mkdir(exist_ok=True)
    font = embedded_font()
    lanes = build_lanes()
    river = River(lanes)
    rng = np.random.default_rng(11)
    top_art = hero(rng)
    loose = scatter(rng, lanes)
    fade = f'<defs><linearGradient id="g" x2="0" y2="1"><stop offset="0" class="e1"/><stop offset="1" class="e0"/></linearGradient></defs><path fill="url(#g)" d="M680 {FALL_TOP - 40}h130v78h-130z"/>'
    sheets = []
    water, css = river.draw(-20, RUNS[0])
    sheets.append(("hero", "Arnab Hira", LEFT, -20, WIDE, RUNS[0] + 20, water + fade + top_art, css))
    for i, (key, label, line, short) in enumerate(PROJECTS):
        bottom = RUNS[i + 1] + (SPILL if i == 4 else 0)
        water, css = river.draw(RUNS[i], bottom)
        end = loose if i == 4 else ""
        sheets.append((key, label.title(), LEFT, RUNS[i], WIDE, bottom - RUNS[i], water + end + bank(i, label, line, short), css))
    for label, x in zip(CONTACTS, (LEFT, MID)):
        size = 72
        px = x + 28
        name = f'<path class="i" d="{outline(label, size, px, RUNS[5] + 138)}"/>{arrow(px + width(label, size) + 13, RUNS[5] + 131, 36)}'
        sheets.append((label.lower(), label.title(), x, RUNS[5] + SPILL, WIDE / 2, 96, name, ""))
    for theme in THEMES:
        for key, title, x, y, w, h, body, css in sheets:
            (ART / f"{key}-{theme}.svg").write_text(sheet(theme, font, title, x, y, w, h, body, css))
    total = sum(p.stat().st_size for p in ART.glob("*-light.svg")) // 1024
    gaps = [lane.gap for lane in lanes]
    print(f"{len(sheets)} images per theme, {total} KB per theme, message gaps {min(gaps):.0f} to {max(gaps):.0f}")


main()
