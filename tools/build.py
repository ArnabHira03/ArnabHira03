import json
import math
import sys
from pathlib import Path

import numpy as np

from glyphs import HERE, Letters, drawn, embedded_font, ink, num, outline, width
from river import BEND_L, BEND_R, FALL_TOP, FALL_X, FPS, LANES, LEFT, LOOP, PITCH, RADIUS, RIGHT, RUNS, WIDE, River, build_lanes, strip_lanes
from weather import MISSING, WEATHER, Scene, drift

ART = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "art"
CONTACTS = ()
MID = LEFT + WIDE / 2
SPILL = 72

THEMES = {
    "light": {"bg": "#ffffff", "ink": "#0a0a0a", "sil": "#6b7178"},
    "dark": {"bg": "#000000", "ink": "#ffffff", "sil": "#8e949b"},
}

PROJECTS = [
    ("steady", "STEADY", "A daily checklist that lives on your desktop.", "A daily desktop checklist."),
    ("rem", "REM", "Local memory for your AI assistants.", "Local memory for AI."),
    ("historian", "HISTORIAN", "Ask a repo why. The answer cites its commits.", "Ask a repo why."),
    ("bluff", "BLUFF", "A card game for friends, on their phones.", "A card game for friends."),
    ("pinpoint", "PINPOINT", "Comment pins on live web pages.", "Comments on live pages."),
]


def arrow(x, y, size):
    s = size
    t = s * 0.27
    return f'<path class="i" d="M{num(x)} {num(y - s / 2 - t / 2)}h{num(s * 0.5)}v{num(-(s - t) / 2)}l{num(s * 0.56)} {num(s / 2)}l{num(-s * 0.56)} {num(s / 2)}v{num(-(s - t) / 2)}h{num(-s * 0.5)}z"/>'


def hero(rng, letters):
    size, base = 236, 176
    x0 = -4
    xs, ys = ink("ARNAB", size)
    xs, ys = xs + x0, ys + base
    end = x0 + width("ARNAB", size)
    weight = np.clip((xs - (end - 205)) / 205, 0, 1) ** 2.1 + 1e-9
    pick = rng.choice(len(xs), size=760, p=weight / weight.sum())
    bites = drawn("b", [letters.one(xs[i], ys[i], rng.uniform(-60, 60), rng.uniform(0.45, 0.95)) for i in pick])
    fall = ""
    for g in range(16):
        bits = []
        for _ in range(34):
            t = rng.random() ** 1.3 * 0.94
            sx, sy = end - rng.uniform(4, 34), rng.uniform(16, 172)
            land = FALL_X + rng.uniform(-46, 46)
            px = sx + (land - sx) * t + 40 * math.sin(t * math.pi) + rng.normal(0, 5 + 13 * (1 - t))
            py = sy + (FALL_TOP + 6 - sy) * t * t + rng.normal(0, 9)
            bits.append(letters.one(px, max(-8, py), rng.uniform(-50, 50), rng.uniform(0.6, 1.1)))
        fall += f'<g class="p" style="animation:p{4 + g % 5} {4 + g % 5}s -{round(g * 0.73 * FPS) / FPS:.4f}s infinite">{drawn("i", bits)}</g>'
    name = f'<path class="i" d="{outline("ARNAB", size, x0, base)}"/><path class="i" d="{outline("HIRA", size, x0, 372)}"/>{bites}{fall}'
    lines = ["CS student.", "I build things", "that remember."]
    wide = "".join(f'<path d="{outline(t, 26, 470, 262 + i * 34, "body")}"/>' for i, t in enumerate(lines))
    slim = "".join(f'<path d="{outline(t, 36, 440, 250 + i * 45, "body")}"/>' for i, t in enumerate(lines))
    return name + f'<g class="i d">{wide}</g><g class="i n">{slim}</g>'


def room(i, label, line, short):
    x = 300 if i % 2 == 0 else 0
    top, y = RUNS[i], RUNS[i] + 137
    end = x + width(label, 92)
    boxes = [
        (x - 8, y - 69, end + 6, y + 5),
        (end, y - 69, end + 86, y + 9),
        (x - 14, y + 16, x + width(line, 20, "body") + 26, y + 54),
        (x - 14, y + 12, x + width(short, 33, "body") + 26, y + 64),
    ]
    centre, inner = top + PITCH / 2, RADIUS - 54

    def free(px, py):
        if not top + 54 < py < top + PITCH - 54 or not 0 < px < RIGHT - 34:
            return False
        reach = math.sqrt(max(0, inner**2 - (py - centre) ** 2))
        if px > BEND_R + reach if i % 2 else px < BEND_L - reach:
            return False
        return not any(a < px < c and b < py < d for a, b, c, d in boxes)

    return x, y, free


def bank(i, key, label, line, short, rng, letters):
    size = 92
    x, y, free = room(i, label, line, short)
    w = width(label, size)
    scene = Scene(label, x, y, size, rng, letters, free, True)
    storm, css = WEATHER[key](scene, (-x, RUNS[i] + 54 - y, RIGHT - x, RUNS[i] + PITCH - 54 - y))
    svg = (
        f'<path class="i" d="{outline(label, size, x, y, skip=MISSING.get(key, ""))}"/>{storm}{arrow(x + w + 16, y - 9, 46)}'
        f'<path class="i d" d="{outline(line, 20, x + 2, y + 41, "body")}"/><path class="i n" d="{outline(short, 33, x + 1, y + 45, "body")}"/>'
    )
    return svg, css


SHORES = "".join(
    f'<defs><linearGradient id="{name}" gradientUnits="userSpaceOnUse" x1="{x1}" x2="{x2}" y1="0" y2="0"><stop offset=".12" class="e1"/><stop offset="1" class="e0"/></linearGradient></defs>'
    f'<path fill="url(#{name})" d="M{min(x1, x2)} 226h{abs(x2 - x1)}v120h{-abs(x2 - x1)}z"/>'
    for name, x1, x2 in (("l", LEFT, LEFT + 64), ("r", RIGHT, RIGHT - 90))
)


def banner(key, label, messages, seed):
    size, base = 204, 196
    rng = np.random.default_rng(seed)
    river = River(strip_lanes(messages))
    end = width(label, size)
    cap = -ink(label, size)[1].min()

    def free(px, py):
        return 0 < px < RIGHT - 34 and 6 < py < base + 36 and not (px < end + 6 and base - cap - 4 < py < base + 6)

    storm, css = WEATHER[key](Scene(label, 0, base, size, rng, Letters(messages), free, False), (0, 6 - base, RIGHT, 38))
    return f'<path class="i" d="{outline(label, size, 0, base, skip=MISSING.get(key, ""))}"/>{storm}{river.strip(base + 90)}{SHORES}', css


def scatter(rng, lanes, letters):
    out = ""
    last = RIGHT - 12 - 46 - 6
    for g in range(16):
        bits = {"s": [], "i": []}
        for _ in range(26):
            t = rng.beta(1.25, 1.9)
            x = 648 + t * (last - 648)
            lane = lanes[int(rng.integers(LANES))]
            y = lane.centre(5) + rng.normal(0, 1 + 52 * t**1.4)
            if y > RUNS[5] + SPILL - 12 or (x < 742 and y < RUNS[5] - 50):
                continue
            bits[lane.tone].append(letters.one(x, y, rng.normal(0, 4 + 52 * t), rng.uniform(0.8, 1.05) + 0.2 * t))
        out += f'<g class="q" style="animation:q{5 + g % 4} {5 + g % 4}s -{round(g * 0.83 * FPS) / FPS:.4f}s infinite">{drawn("s", bits["s"])}{drawn("i", bits["i"])}</g>'
    return (
        '<defs><linearGradient id="e" gradientUnits="userSpaceOnUse" x1="470" x2="668" y1="0" y2="0"><stop offset="0" class="e0"/><stop offset="1" class="e1"/></linearGradient></defs>'
        + f'<path fill="url(#e)" d="M470 {RUNS[5] - 60}H700V{RUNS[5] + 60}H470z"/>{out}'
    )


PLUME = "".join(drift("p", d, -16, 14, -12, 38) for d in range(4, 9))
WAKE = "".join(drift("q", d, -24, 46, 0, 0) for d in range(5, 9))


def sheet(theme, font, title, x, y, w, h, body, extra=""):
    t = THEMES[theme]
    css = (
        f"@font-face{{font-family:Archivo;src:url(data:font/woff2;base64,{font}) format('woff2')}}"
        f".i{{fill:{t['ink']}}}.s{{fill:{t['sil']}}}.b{{fill:{t['bg']}}}.n{{display:none}}"
        "text{font-family:Archivo,Arial,sans-serif;font-kerning:none;white-space:pre;text-rendering:geometricPrecision}"
        f"@keyframes x{{to{{transform:translateX({LOOP}px)}}}}"
        f".e0{{stop-color:{t['bg']};stop-opacity:0}}.e1{{stop-color:{t['bg']}}}"
        f"{extra}@media(max-width:560px){{.d{{display:none}}.n{{display:inline}}}}"
        "@media(prefers-reduced-motion:reduce){.x,.a,.p,.q{animation:none!important}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{num(x)} {num(y)} {num(w)} {num(h)}" width="{num(w)}" height="{num(h)}" role="img"><title>{title}</title><style>{css}</style>'
        f'<path class="b" d="M{num(x - 1)} {num(y - 1)}h{num(w + 2)}v{num(h + 2)}h{num(-w - 2)}z"/>{body}</svg>\n'
    )


def main():
    ART.mkdir(parents=True, exist_ok=True)
    texts = json.loads((HERE / "commits.json").read_text())
    messages = texts["river"]
    font = embedded_font(messages)
    lanes = build_lanes(messages)
    river = River(lanes)
    letters = Letters(messages)
    rng = np.random.default_rng(11)
    top_art = hero(rng, letters)
    loose = scatter(rng, lanes, letters)
    fade = f'<defs><linearGradient id="g" x2="0" y2="1"><stop offset="0" class="e1"/><stop offset="1" class="e0"/></linearGradient></defs><path fill="url(#g)" d="M680 {FALL_TOP - 40}h130v78h-130z"/>'
    sheets = []
    water, css = river.draw(-20, RUNS[0])
    sheets.append(("hero", "Arnab Hira", LEFT, -20, WIDE, RUNS[0] + 20, water + fade + top_art, css + PLUME, font))
    for i, (key, label, line, short) in enumerate(PROJECTS):
        bottom = RUNS[i + 1] + (SPILL if i == 4 else 0)
        water, css = river.draw(RUNS[i], bottom)
        end = loose if i == 4 else ""
        name, storm = bank(i, key, label, line, short, rng, letters)
        sheets.append((key, label.title(), LEFT, RUNS[i], WIDE, bottom - RUNS[i], water + end + name, css + storm + (WAKE if i == 4 else ""), font))
        body, css = banner(key, label, texts[key], 20 + i)
        sheets.append((f"{key}-banner", label.title(), LEFT, 0, WIDE, 346, body, css, embedded_font(texts[key])))
    for label, x in zip(CONTACTS, (LEFT, MID)):
        size = 72
        px = x + 28
        name = f'<path class="i" d="{outline(label, size, px, RUNS[5] + 138)}"/>{arrow(px + width(label, size) + 13, RUNS[5] + 131, 36)}'
        sheets.append((label.lower(), label.title(), x, RUNS[5] + SPILL, WIDE / 2, 96, name, "", font))
    for theme in THEMES:
        for key, title, x, y, w, h, body, css, face in sheets:
            (ART / f"{key}-{theme}.svg").write_text(sheet(theme, face, title, x, y, w, h, body, css))
    page = sum(p.stat().st_size for p in ART.glob("*-light.svg") if "banner" not in p.name) // 1024
    wide = max(p.stat().st_size for p in ART.glob("*-banner-light.svg")) // 1024
    gaps = [lane.gap for lane in lanes]
    print(f"page {page} KB per theme, largest banner {wide} KB, message gaps {min(gaps):.0f} to {max(gaps):.0f}")


main()
