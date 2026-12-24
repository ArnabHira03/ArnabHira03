import math
import random
import re

from glyphs import curved, esc, num, width

LEFT, WIDE = -28, 926
RIGHT = LEFT + WIDE
PITCH, RADIUS = 250, 125
BEND_L, BEND_R, FALL_X = 190, 680, 742
TURN_X = FALL_X - RADIUS
RUNS = [440 + PITCH * i for i in range(6)]
FALL_TOP, FALL_END = 172, RUNS[0] - RADIUS
LANES, LOOP, FPS = 10, 1300, 24


def choose(messages, index, size, used, beside):
    dice = random.Random(index * 7 + 5)
    widths = {t: width(t, size, "body") for t in messages}
    copies = math.ceil(LOOP * 1.6 / sum(widths.values()))
    if len(messages) < 30:
        beside = set()
    best, score = None, math.inf
    for _ in range(2500):
        pool = sorted(messages * copies, key=lambda t: used.get(t, 0) + dice.random() * 1.2)
        picked, total = [], 0.0
        for t in pool[:20]:
            if t not in beside and picked[-1:] != [t] and total + widths[t] + 14 * (len(picked) + 1) <= LOOP:
                picked.append(t)
                total += widths[t]
        gap = (LOOP - total) / len(picked)
        cost = max(0.0, gap - 17) * 3 + sum(used.get(t, 0) for t in picked) + 9 * (picked[0] == picked[-1])
        if cost < score:
            best, score = (picked, gap), cost
        if score == 0:
            break
    for t in best[0]:
        used[t] = used.get(t, 0) + 1
    return best[0], best[1], widths


class Lane:
    def __init__(self, messages, index, used, beside, strip=None):
        self.index = index
        count, scale = strip or (LANES, 1)
        self.offset = 1 - 2 * index / (count - 1)
        self.size = (10 + 2.6 * (1 - abs(self.offset))) * scale
        self.middle = 43 * self.offset if strip else 7.6 + (4 - index) * 8.8 if index < 5 else -5.4 - (index - 5) * 9.1
        self.d = self.middle - 0.34 * self.size
        self.frames = round(LOOP / (25 + (index * 7) % 11) * FPS)
        self.period = self.frames / FPS
        self.speed = LOOP / self.period
        self.tone = "s" if abs(self.offset) > 0.7 or (count == LANES and index % 5 == 2) else "i"
        picked, gap, widths = choose(messages, index, self.size, used, beside)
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


def strip_lanes(messages):
    strip = (5, 1.75) if len(messages) < 8 else (7, 1.35) if len(messages) < 16 else (LANES, 1)
    lanes, used = [], {}
    for i in range(strip[0]):
        beside = {t for lane in lanes[-2:] for t, _, _ in lane.items}
        lanes.append(Lane(messages, i, used, beside, strip))
        lanes[-1].at = {"strip": 0.0}
    return lanes


def build_lanes(messages):
    lanes, used = [], {}
    for i in range(LANES):
        beside = {t for lane in lanes[-2:] for t, _, _ in lane.items}
        lanes.append(Lane(messages, i, used, beside))
    for lane in lanes:
        s = 0.0
        lane.at = {"fall": s}
        s += FALL_END - FALL_TOP
        lane.at["turn"] = s
        s += (RADIUS + lane.d) * math.pi / 2
        for i in range(6):
            lane.at[f"run{i}"] = s
            s += {0: TURN_X - BEND_L}.get(i, BEND_R - BEND_L)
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
                put(("t", TURN_X, FALL_END, 400, 300), self.arc(lane, "turn", (TURN_X, FALL_END), RADIUS + lane.d, 0.0, math.pi / 2, True, 0.0))
            for i, y in enumerate(RUNS):
                if top < lane.centre(i) < bottom:
                    if i % 2 == 0:
                        x0 = TURN_X if i == 0 else BEND_R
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

    def strip(self, y):
        return "".join(self.straight(lane, "strip", WIDE, f"translate({LEFT} {num(y - lane.d)})") for lane in self.lanes)
