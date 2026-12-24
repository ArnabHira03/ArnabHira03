import math

import numpy as np

from glyphs import drawn, ink, num, outline, width
from river import FPS


def drift(name, seconds, dx0, dx1, dy0, dy1):
    n = seconds * FPS
    a, b = n // 4, n // 4 * 3

    def at(k):
        t = k / n
        return f"transform:translate({dx0 + (dx1 - dx0) * t:.1f}px,{dy0 + (dy1 - dy0) * t * t:.1f}px)"

    return (
        f"@keyframes {name}{seconds}{{0%{{{at(0)};fill-opacity:0;animation-timing-function:steps({a})}}{a / n * 100:.3f}%{{{at(a)};fill-opacity:1;animation-timing-function:steps({b - a})}}"
        f"{b / n * 100:.3f}%{{{at(b)};fill-opacity:1;animation-timing-function:steps({n - b})}}100%{{{at(n)};fill-opacity:0}}}}"
    )


BEATS = 6


class Scene:
    def __init__(self, label, x, y, size, rng, letters, free, page):
        self.page = page
        self.x, self.y, self.k = x, y, size / 92
        self.rng, self.letters, self.free = rng, letters, free
        self.label = label
        self.xs, self.ys = ink(label, size)
        self.cap = -self.ys.min()
        self.wide = self.xs.max()
        self.small = self.k**0.55
        self.groups, self.css = {}, {}

    def edge(self, top):
        out = {}
        for c in range(0, self.wide + 1):
            column = self.ys[self.xs == c]
            if len(column):
                out[c] = column.min() if top else column.max()
        return out

    def eat(self, weight, count, low=0.34, high=0.62):
        w = weight + 1e-12
        pick = self.rng.choice(len(self.xs), size=int(count), p=w / w.sum())
        return drawn("b", [self.letters.one(self.x + self.xs[i], self.y + self.ys[i], self.rng.uniform(-60, 60), self.rng.uniform(low, high) * self.small) for i in pick])

    def fly(self, name, seconds, phase, dx, dy, x, y, turn, scale, silver=False):
        self.css[f"{name}{seconds}"] = drift(name, seconds, *dx, *dy)
        wait = round(round(phase % 1 * BEATS) % BEATS / BEATS * seconds * FPS) / FPS
        tones = self.groups.setdefault((name, seconds, wait), {"s": [], "i": []})
        tones["s" if silver else "i"].append(self.letters.one(self.x + x, self.y + y, turn, scale * self.small))

    def air(self, count, box, reach):
        out = []
        for _ in range(count * 12):
            x, y = self.rng.uniform(box[0], box[2]), self.rng.uniform(box[1], box[3])
            if all(self.free(self.x + x + dx, self.y + y + dy) for dx, dy in reach):
                out.append((x, y))
            if len(out) == count:
                break
        return out

    def done(self, still=""):
        flying = "".join(
            f'<g class="p" style="animation:{n}{s} {s}s -{w:.4f}s infinite">{drawn("s", tones["s"])}{drawn("i", tones["i"])}</g>'
            for (n, s, w), tones in self.groups.items()
        )
        return still + flying, "".join(self.css.values())


def rain(s, box):
    k, rng = s.k, s.rng
    still = s.eat(np.clip(1 + s.ys / (30 * k), 0, 1) ** 1.4, 190 * k**1.2)
    feet = s.edge(False)
    floor = min(box[3] - 2, 15 * k)
    c = 2 * k
    while c < s.wide:
        if feet.get(round(c), -99) > -4 * k:
            long = 1 + int(rng.integers(0, 2 + round(2 * (k - 1))))
            space, phase, seconds = 4.6 * k**0.6, rng.random(), 2 + int(rng.integers(2))
            drop = max(3.0, floor - long * space)
            for d in range(long):
                s.fly("r", seconds, phase, (0, 0), (-3 * k, drop), c + rng.normal(0, 0.5 * k), 1.5 * k + d * space, rng.uniform(-22, 22), 0.72 - 0.09 * d, d > 1)
        c += rng.uniform(3, 10) * k**0.6
    lean = 0.24
    fall = 26 * k**0.5
    near = (0, s.wide)
    for n, (x, y) in enumerate(s.air(int(190 * k**0.2), box, ((0, 0), (-lean * fall * 0.6, fall * 0.6), (lean * fall * 0.7, -fall * 0.7)))):
        away = max(near[0] - x, x - near[1], 0) / (150 * k**0.3)
        if rng.random() < math.exp(-away * 1.1):
            size, seconds = rng.uniform(0.5, 0.95), 2 + n % 2
            for d in range(1 + int(rng.integers(3))):
                up = d * 9 * size * k**0.5
                s.fly("r", seconds, n * 0.21, (lean * fall * 0.5, -lean * fall * 0.7), (-fall * 0.5, fall * 0.9), x + lean * up, y - up, 14 + rng.uniform(-6, 6), size * (1 - 0.2 * d), d > 0 or n % 3 == 0)
    return s.done(still)


def haze(s, box):
    rng, count = s.rng, 6
    for n in range(count):
        level = box[1] + 12 + (box[3] - box[1] - 24) * n / (count - 1)
        swell, wave, bend = rng.uniform(10, 14), rng.uniform(70, 92), n * 0.4
        x = box[0] + rng.uniform(4, 50)
        while x < box[2]:
            away = max(-x, x - s.wide, 0) / 330
            y = level - swell * math.sin(x / wave + bend)
            lean = math.degrees(math.atan(-swell / wave * math.cos(x / wave + bend)))
            size = rng.uniform(0.66, 0.92) * (1 - 0.2 * min(away, 1))
            clear = all(s.free(s.x + x + d, s.y + y + e) for d, e in ((-13, 4), (0, 6), (0, -6), (19, -6)))
            veil = 0.5 + 0.5 * math.sin(x / 47 + n * 2.1)
            if clear and rng.random() < 0.9 - 0.3 * min(away, 1) - 0.4 * veil:
                s.fly("f", 7 + n % 2, n * 0.31 + x / 900, (-8, 14), (3, -5), x, y + rng.normal(0, 1.4), lean + rng.uniform(-12, 12), size, rng.random() < 0.6 + 0.6 * away)
            x += 8.6 * size + rng.exponential(2.5)


def mist(s, box):
    k, rng = s.k, s.rng
    still = s.eat(np.clip((-s.ys / s.cap - 0.56) / 0.44, 0, 1) ** 1.7, 135 * k**1.45)
    tops = s.edge(True)
    columns = [c for c, top in tops.items() if top < -s.cap * 0.7]
    head = -s.cap - box[1]
    lift = (5 * k, -0.42 * head)
    for n in range(int(90 * k**0.7)):
        c = columns[int(rng.integers(len(columns)))]
        up = min(rng.exponential(0.3 * head), 0.52 * head)
        s.fly("m", 6 + n % 2, n * 0.137, (-3 * k, lift[0]), (8 * k, lift[1]), c + up * 0.4, tops[c] - up, rng.uniform(-50, 50), rng.uniform(0.45, 0.75), up > 0.3 * head)
    if s.page:
        haze(s, box)
        return s.done(still)
    room = box[2] - s.wide
    trails = [
        (-6, 0.80 * s.cap, 0.42 * room, 15, 58),
        (4, 0.56 * s.cap, 0.60 * room, 21, 74),
        (0.24 * room, 0.40 * s.cap, 0.44 * room, 13, 52),
        (0.05 * room, 0.20 * s.cap, 0.80 * room, 17, 88),
        (0.36 * room, 0.12 * s.cap, 0.58 * room, 11, 60),
        (0.14 * room, -0.06 * s.cap, 0.52 * room, 9, 70),
    ]
    for n, (offset, high, long, swell, wave) in enumerate(trails):
        start = s.wide + offset
        x, bend = start, rng.uniform(0, 6)
        while x < start + long:
            t = (x - start) / long
            y = -high - swell * math.sin(x / wave + bend) - 24 * t
            slope = -swell / wave * math.cos(x / wave + bend) - 24 / long
            size = rng.uniform(0.5, 1) * (1 - 0.3 * t)
            clear = all(s.free(s.x + max(x + d, s.wide + 10 * k), s.y + y + e) for d, e in ((-8 * k**0.5, 3), (14 * k**0.5, -5)))
            if clear and rng.random() > 0.12 + 0.62 * t:
                s.fly("f", 7 + n % 2, n / len(trails), (-8 * k**0.5, 14 * k**0.5), (3, -5), x, y + rng.normal(0, 3.4), math.degrees(math.atan(slope)) + rng.uniform(-24, 24), size, True)
            x += 7.4 * size * k**0.55 + rng.exponential(1 + 4 * t)
    return s.done(still)


def snow(s, box):
    k, rng = s.k, s.rng
    tops = s.edge(True)
    piles, run = [], []
    for c in range(0, s.wide + 2):
        if tops.get(c, 0) < -s.cap + 5 * k and (not run or abs(tops[c] - tops[run[-1]]) < 2 * k):
            run.append(c)
            continue
        if len(run) > 6 * k:
            piles.append(run)
        run = [c] if tops.get(c, 0) < -s.cap + 5 * k else []
    heap = {"i": [], "s": []}
    for run in piles:
        for _ in range(int(len(run) * 2.3 / k**0.35)):
            i = int(rng.integers(len(run)))
            high = 6 * k * math.sin(math.pi * (i + 0.5) / len(run)) ** 0.4
            up = rng.uniform(-1.8 * k, high)
            tone = "s" if rng.random() < 0.8 else "i"
            heap[tone].append(s.letters.one(s.x + run[i], s.y + tops[run[i]] - up, rng.uniform(-80, 80), rng.uniform(0.36, 0.54) * s.small))
    dust = s.eat(np.clip((-s.ys / s.cap - 0.86) / 0.14, 0, 1), 50 * k**1.2, 0.3, 0.5)
    sink = 9 * k**0.5
    for n, (x, y) in enumerate(s.air(int(120 * k**0.4), box, ((-4 * k, -sink * 0.6), (4 * k, sink * 1.3)))):
        s.fly("n", 6 + n % 2, n * 0.149, (-4 * k, 4 * k), (-sink * 0.6, sink * 1.2), x, y, rng.uniform(-80, 80), rng.uniform(0.45, 0.8), n % 4 > 0)
    return s.done(dust + drawn("i", heap["i"]) + drawn("s", heap["s"]))


def gust(s, box):
    k, rng = s.k, s.rng
    still = s.eat(np.clip((s.xs - (s.wide - 74 * k)) / (74 * k), 0, 1) ** 1.8, 200 * k**1.2)
    blown = 58 * k**0.6
    if s.page:
        for n in range(16):
            s.fly("h", 3, n * 0.29, (-7, 5), (1, -1), s.wide + rng.uniform(-2, 4), -s.cap * rng.uniform(0.04, 0.96), rng.normal(0, 25), rng.uniform(0.5, 0.75))
    right = s.wide + 92 if s.page else s.wide - 5 * k
    for n in range(int((250 if s.page else 330) * k**0.3)):
        t = rng.random() ** 1.5
        x = right + t * (box[2] - right) + (blown * 0.5 if s.page else 0)
        y = -s.cap * rng.uniform(0.02, 0.98) - 9 * k**0.5 * math.sin(t * 6)
        if all(s.free(s.x + max(x + d, right if s.page else s.wide + 10 * k), s.y + y) for d in np.linspace(-blown * 0.4, blown + 5, 7)):
            s.fly("g", 3 + n % 2, n * 0.127, (-blown * 0.5, blown), (3 * k**0.5, -3 * k**0.5), x, y, rng.normal(0, 16 + 40 * t), rng.uniform(0.5, 0.85), t > 0.4 and n % 2 == 0)
    return s.done(still)


def marker(x, y, r, h):
    top = h - r
    return (
        f"M{num(x)} {num(y)}C{num(x - r * 0.3)} {num(y - h * 0.3)} {num(x - r)} {num(y - h * 0.38)} {num(x - r)} {num(y - top)}"
        f"A{num(r)} {num(r)} 0 1 1 {num(x + r)} {num(y - top)}C{num(x + r)} {num(y - h * 0.38)} {num(x + r * 0.3)} {num(y - h * 0.3)} {num(x)} {num(y)}z"
    )


def disc(x, y, r):
    return f"M{num(x - r)} {num(y)}a{num(r)} {num(r)} 0 1 0 {num(2 * r)} 0a{num(r)} {num(r)} 0 1 0 {num(-2 * r)} 0z"


def film(name, seconds, at):
    n, last, out = seconds * FPS, "", ""
    for f in range(n):
        now = at(f / FPS)
        if now != last:
            out += f"{f / n * 100:.3f}%{{{now}}}"
            last = now
    return f"@keyframes {name}{{{out}100%{{{at(0)}}}}}"


def pin(s, box):
    k, rng = s.k, s.rng
    hole = s.label.index("O")
    left, wide = width(s.label[:hole], 92 * k), width("O", 92 * k)
    round_o = ink("O", 92 * k)[0]
    r = (round_o.max() - round_o.min()) / 2
    mid, high = left + (round_o.max() + round_o.min()) / 2, s.cap * 1.07
    lift = min(high - 2 * k - s.cap + 13, 14) if s.page else 0.19 * s.cap
    loop, up, hang, land = 6, 0.34, 0.5, 0.75
    dents = np.exp(-((s.xs - mid) ** 2 / (2 * (38 * k) ** 2) + s.ys**2 / (2 * (17 * k) ** 2)))
    dents[(s.xs > left) & (s.xs < left + wide)] = 0
    still = s.eat(dents, 58 * k)

    def hop(t):
        if t < up:
            return f"transform:translateY({-lift * (1 - (1 - t / up) ** 2):.1f}px)"
        if t < hang:
            return f"transform:translateY({-lift:.1f}px)"
        if t < land:
            return f"transform:translateY({-lift * (1 - ((t - hang) / (land - hang)) ** 2):.1f}px)"
        if t < land + 0.25:
            return f"transform:translateY({-0.16 * lift * math.sin((t - land) / 0.25 * math.pi):.1f}px)"
        return "transform:translateY(0px)"

    def burst(t):
        u = (t - land) / 1.5
        if not 0 <= u < 1:
            return "transform:scale(.1);fill-opacity:0"
        return f"transform:translateY({15 * k**0.6 * u * u:.1f}px) scale({0.12 + 0.88 * (1 - (1 - u) ** 2.6):.3f});fill-opacity:{min(1, (1 - u) * 2.2):.2f}"

    bits = []
    for n in range(38):
        a = math.pi * (n * 0.618 % 1)
        far = rng.uniform(0.5, 1)
        bits.append(s.letters.one(118 * k**0.9 * far * math.cos(a), -s.cap * (0.08 + 1.12 * far * math.sin(a) ** 0.7), rng.uniform(-70, 70), rng.uniform(0.8, 1.25) * s.small))
    spot = f'transform="translate({num(s.x + mid)} {num(s.y)})"'
    move = f'class="p" fill-opacity="0" style="animation:pb {loop}s step-end infinite"'
    svg = (
        f'<defs><clipPath id="o"><path d="{outline(s.label, 92 * k, s.x, s.y, skip="O")}"/></clipPath></defs>{still}'
        f'<g class="i" {spot}><g {move}><path id="v" transform="scale(.1)" d="{"".join(bits)}"/></g></g>'
        f'<g class="b" clip-path="url(#o)"><g {spot}><g {move}><use href="#v"/></g></g></g>'
        f'<g class="p" style="animation:pp {loop}s step-end infinite"><path class="i" d="{marker(s.x + mid, s.y, r, high)}"/><path class="b" d="{disc(s.x + mid, s.y - high + r, r * 0.46)}"/></g>'
    )
    svg, css = s.done(svg)
    return svg, css + film("pp", loop, hop) + film("pb", loop, burst)


WEATHER = {"steady": rain, "rem": mist, "historian": snow, "bluff": gust, "pinpoint": pin}
MISSING = {"pinpoint": "O"}
