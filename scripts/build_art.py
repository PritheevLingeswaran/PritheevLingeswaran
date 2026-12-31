"""Draws the animated SVGs used in the profile README.

    pip install fonttools uharfbuzz
    python3 scripts/build_art.py

Edit CHATS to change what the hero says. Text is converted to outlines, so the
files need no web fonts and no outside services. Each drawing also gets a
"-still" version for people who have reduced motion switched on.
"""
import math
import random
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
OUT = HERE.parent / "assets"

# ---------------------------------------------------------------- content

# question, answer lines, then the four "chunks" it retrieves
# (upper left, upper right, lower right, lower left)
CHATS = [
    ("Who are you?",
     ["I'm a B.Tech CSE student", "who builds AI and ML systems", "in Tamil Nadu, India."],
     ["B.Tech CSE", "AI & ML", "Tamil Nadu", "NLP"]),
    ("What are you building?",
     ["RAG Smart QA. It searches", "by keyword and by meaning,", "then re-ranks what it finds."],
     ["BM25", "Embeddings", "Re-ranking", "FastAPI"]),
    ("Want to work together?",
     ["Yes! ML, NLP, RAG or data", "engineering, I'm interested.", "My links are below."],
     ["Open source", "Hackathons", "LLM evaluation", "Data pipelines"]),
]

# Red oxide floor, rice flour, turmeric: the colours of a kolam.
GROUND, DEEP, RICE, TURMERIC = "#7d2a1c", "#66200f", "#fff6e9", "#ffc845"

# ---------------------------------------------------------------- text

_fonts = {}


def font(weight):
    if weight not in _fonts:
        path = HERE / "fonts" / f"AnekLatin-{weight}.ttf"
        tt = TTFont(path)
        _fonts[weight] = (tt, tt.getGlyphSet(), hb.Font(hb.Face(path.read_bytes())))
    return _fonts[weight]


def n(v):
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def outline(s, x, y, size, weight=500, anchor="start"):
    """Return (path data, x position after each character)."""
    tt, glyphs, hbf = font(weight)
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(hbf, buf, {"liga": False})
    k = size / tt["head"].unitsPerEm
    width = sum(p.x_advance for p in buf.glyph_positions) * k
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    order, d, stops = tt.getGlyphOrder(), "", [x]
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        pen = SVGPathPen(glyphs, ntos=n)
        glyphs[order[info.codepoint]].draw(
            TransformPen(pen, (k, 0, 0, -k, x + pos.x_offset * k, y)))
        d += pen.getCommands()
        x += pos.x_advance * k
        stops.append(x)
    return d, stops


# ---------------------------------------------------------------- animation


def at(keys, t):
    """Value of a keyframe list at time t."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 1
            if isinstance(a, tuple):
                return tuple(p + (q - p) * f for p, q in zip(a, b))
            return a + (b - a) * f
    return keys[-1][1]


def val(v):
    return " ".join(n(p) for p in v) if isinstance(v, tuple) else f"{v:.2f}".rstrip("0").rstrip(".")


class Drawing:
    def __init__(self, name, title, w, h, dur, still_at):
        self.name, self.title, self.w, self.h = name, title, w, h
        self.dur, self.still_at = dur, still_at
        self.build = None

    def el(self, tag, attrs, moving=None, inner=""):
        """An element whose `moving` attributes follow [(time, value), ...]."""
        extra, kids = "", ""
        for name, keys in (moving or {}).items():
            step = name.startswith("step:")
            name = name.removeprefix("step:")
            if self.still:
                v = [k for k in keys if k[0] <= self.still_at][-1][1] if step else at(keys, self.still_at)
                extra += f' transform="translate({val(v)})"' if name == "translate" else f' {name}="{val(v)}"'
                continue
            if keys[0][0] > 0:
                keys = [(0, keys[0][1])] + keys
            if keys[-1][0] < self.dur:
                keys = keys + [(self.dur, keys[-1][1])]
            times = ";".join(f"{t / self.dur:.4f}".rstrip("0").rstrip(".") for t, _ in keys)
            values = ";".join(val(v) for _, v in keys)
            head = ('<animateTransform attributeName="transform" type="translate"' if name == "translate"
                    else f'<animate attributeName="{name}"')
            mode = ' calcMode="discrete"' if step else ""
            kids += f'{head} dur="{self.dur}s" repeatCount="indefinite"{mode} keyTimes="{times}" values="{values}"/>'
            if name != "translate":
                extra += f' {name}="{val(keys[0][1])}"'
        a = "".join(f' {k}="{v}"' for k, v in attrs.items())
        return f"<{tag}{a}{extra}>{kids}{inner}</{tag}>"

    def text(self, s, x, y, size, weight=500, fill=RICE, anchor="start", moving=None, **attrs):
        return self.el("path", {"d": outline(s, x, y, size, weight, anchor)[0], "fill": fill, **attrs}, moving)

    def save(self):
        for self.still in (False, True):
            random.seed(11)
            body = self.build(self)
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" role="img">'
                   f'<title>{self.title}</title>'
                   f'<rect width="{self.w}" height="{self.h}" rx="14" fill="{GROUND}"/>{body}</svg>')
            path = OUT / f"{self.name}{'-still' if self.still else ''}.svg"
            path.write_text(svg)
            print(f"{path.name}: {len(svg) / 1024:.0f} KB")


def smooth(f):
    f = max(0, min(1, f))
    return f * f * (3 - 2 * f)


# ---------------------------------------------------------------- hero

SEG = 9.0                      # seconds per question
LOOP = SEG * len(CHATS)
TURN = 2.2                     # camera move, straddling the segment boundary
CX, CY, RADIUS = 672, 226, 150
STEP = 2 * math.pi / len(CHATS)


def yaw_keys():
    drift, keys = math.radians(6), []
    for k in range(len(CHATS)):
        start = k * SEG + TURN - 0.7
        a, b = k * STEP - drift, k * STEP + drift
        keys.append((start, a))
        nxt = (k + 1) * STEP - drift
        for i in range(13):
            keys.append(((k + 1) * SEG - 0.7 + TURN * i / 13, b + (nxt - b) * smooth(i / 13)))
    full = keys + [(t + LOOP, y + 2 * math.pi) for t, y in keys]
    full = [(t - LOOP, y - 2 * math.pi) for t, y in keys] + full
    inside = [(t, y) for t, y in full if 0 < t < LOOP]
    return [(0, at(full, 0))] + inside + [(LOOP, at(full, LOOP))]


YAW = yaw_keys()


def place(p, yaw):
    x, y, z = p
    sx = x * math.cos(yaw) + z * math.sin(yaw)
    depth = -x * math.sin(yaw) + z * math.cos(yaw)
    tilt = 0.16
    y, depth = y - (depth - RADIUS) * math.sin(tilt), depth
    s = 720 / (720 - depth)
    return CX + sx * s, CY + y * s, depth


def facing(k, u, v, w=0):
    """Point offset (u right, v down) from the centre of cluster k."""
    a = k * STEP
    r = RADIUS + w
    return (-math.sin(a) * r + math.cos(a) * u, v, math.cos(a) * r + math.sin(a) * u)


def track(p):
    return [(t, place(p, y)[:2]) for t, y in YAW]


def hero(d):
    out = []
    cloud = []
    for k in range(len(CHATS)):
        cloud += [facing(k, random.gauss(0, 50), random.gauss(0, 50), random.gauss(0, 34)) for _ in range(42)]
    cloud += [(random.uniform(-190, 190), random.uniform(-150, 150), random.uniform(-190, 190)) for _ in range(34)]
    # keep the text column clear
    cloud = [p for p in cloud if min(place(p, y)[0] for _, y in YAW) > 474]
    dots = ""
    for p in cloud:
        spots = [(t, place(p, y)) for t, y in YAW]
        dots += d.el("circle", {}, {
            "cx": [(t, s[0]) for t, s in spots],
            "cy": [(t, s[1]) for t, s in spots],
            "r": [(t, 0.9 + 3.9 * max(0, min(1, (s[2] + 190) / 380)) ** 1.5) for t, s in spots]})
    out.append(f'<g fill="{RICE}" opacity=".72">{dots}</g>')

    out.append(d.text("Pritheev", 38, 92, 73, 800))
    out.append(d.text("Lingeswaran", 38, 160, 73, 800))
    out.append(f'<rect x="40" y="214" width="400" height="52" rx="26" fill="{DEEP}"/>')

    for k, (question, answer, chunks) in enumerate(CHATS):
        if d.still and k:
            break
        t0 = k * SEG
        end = t0 + SEG - 0.9
        size, base, left = 25, 249, 62
        path, stops = outline(question, left, base, size)
        typed = [(0, 0.0)] if t0 else []
        for i, x in enumerate(stops):
            typed.append((t0 + 0.25 + 1.15 * i / len(stops), x - left + 1 if i else 0))
        typed.append((end + 0.3, 0))
        out.append(f'<clipPath id="q{k}">' + d.el("rect", {"x": left - 1, "y": 214, "height": 52},
                                                   {"step:width": typed}) + "</clipPath>")
        out.append(f'<path d="{path}" fill="{RICE}" clip-path="url(#q{k})"/>')
        caret = [(t, left + w + 3) for t, w in typed]
        show = [(0, 0)] if t0 else []
        show += [(t0 + 0.01, 1), (t0 + 1.75, 0)]
        out.append(d.el("rect", {"y": 228, "width": 2.5, "height": 25, "fill": TURMERIC},
                        {"step:x": caret, "step:opacity": show}))

        # the question leaves the box and lands among its neighbours
        q = facing(k, 0, 0)
        t_go, t_land = t0 + 1.7, t0 + 2.5
        sx, sy = stops[-1] + 12, 240
        ex, ey = at(track(q), t_land)
        flight = []
        for i in range(9):
            f = smooth(i / 8)
            flight.append((t_go + (t_land - t_go) * i / 8,
                           (sx + (ex - sx) * f, sy + (ey - sy) * f + 46 * math.sin(math.pi * f))))
        flight += [(t, p) for t, p in track(q) if t_land < t <= end + 0.4]
        flight.append((end + 0.4, at(track(q), end + 0.4)))
        on = [(t_go - 0.01, 0), (t_go, 1), (end, 1), (end + 0.35, 0)]
        near = [(-84, -66), (62, -98), (88, 56), (-62, 90)]
        for i, ((u, v), label) in enumerate(zip(near, chunks)):
            p = facing(k, u, v)
            hit = t_land + 0.1 + i * 0.16
            a, b = track(q), track(p)
            move = {"x1": [(t, s[0]) for t, s in a], "y1": [(t, s[1]) for t, s in a],
                    "x2": [(t, s[0]) for t, s in b], "y2": [(t, s[1]) for t, s in b],
                    "stroke-dashoffset": [(hit, 1), (hit + 0.35, 0)],
                    "opacity": [(hit - 0.01, 0), (hit, 1), (end, 1), (end + 0.35, 0)]}
            out.append(d.el("line", {"stroke": TURMERIC, "stroke-width": 2, "pathLength": 1,
                                     "stroke-dasharray": 1}, move))
            glow = [(hit + 0.3, 0), (hit + 0.5, 1), (end, 1), (end + 0.35, 0)]
            word = d.text(label, 0, -14 if v < 0 else 28, 21, 500, TURMERIC, "middle",
                          stroke=GROUND, **{"stroke-width": 5, "paint-order": "stroke", "stroke-linejoin": "round"})
            pop = d.el("circle", {"fill": TURMERIC}, {"r": [(hit + 0.3, 2), (hit + 0.5, 9), (hit + 0.75, 6.5)]})
            out.append(d.el("g", {}, {"opacity": glow}, d.el("g", {}, {"translate": b}, pop + word)))
        out.append(d.el("g", {}, {"opacity": on}, d.el("g", {}, {"translate": flight},
                   f'<circle r="9" fill="{TURMERIC}"/><circle r="4" fill="{GROUND}"/>')))

        # the answer arrives a word at a time
        t = t_land + 0.9
        for row, line in enumerate(answer):
            _, xs = outline(line, 40, 0, 28)
            pos = 0
            for word in line.split(" "):
                out.append(d.text(word, xs[pos], 322 + row * 38, 28,
                                  moving={"opacity": [(t, 0), (t + 0.18, 1), (end, 1), (end + 0.35, 0)]}))
                pos += len(word) + 1
                t += 0.1
    return "".join(out)


# ---------------------------------------------------------------- pipeline


def pipeline(d):
    out, cy = [], 134
    for x, s in ((86, "Question"), (318, "Search twice"), (560, "Re-rank"), (775, "Answer")):
        out.append(d.text(s, x, 262, 23, 800, anchor="middle"))
    out.append(d.text("Keywords (BM25)", 252, 48, 20))
    out.append(d.text("Meaning (embeddings)", 252, 146, 20))

    widths, answer = [96, 74, 88, 62], [130, 118, 76]
    lane_y = [64, 162]
    for y in lane_y:
        w = f"M100 {cy}C160 {cy} 165 {y + 27} 232 {y + 27}"
        out.append(f'<path d="{w}" fill="none" stroke="{RICE}" stroke-opacity=".35" stroke-width="2"/>')
        out.append(d.el("path", {"d": w, "fill": "none", "stroke": TURMERIC, "stroke-width": 3, "pathLength": 1,
                                 "stroke-dasharray": "1 2"},
                        {"stroke-dashoffset": [(0.4, 1), (1.1, 0)],
                         "opacity": [(0.39, 0), (0.4, 1), (8.4, 1), (8.8, 0)]}))
    out.append(d.el("circle", {"cx": 86, "cy": cy, "fill": TURMERIC},
                    {"r": [(0, 11), (0.3, 17), (0.6, 13), (9, 13)]}))

    # empty slots, so every stage is visible before anything reaches it
    slots = "".join(f'<rect x="252" y="{y + j * 15}" width="{w}" height="9" rx="4.5"/>'
                    for y in lane_y for j, w in enumerate(widths))
    slots += "".join(f'<rect x="512" y="{58 + i * 20}" width="96" height="9" rx="4.5"/>' for i in range(8))
    slots += "".join(f'<rect x="710" y="{95 + i * 32}" width="{w}" height="14" rx="7"/>' for i, w in enumerate(answer))
    out.append(f'<g fill="{DEEP}">{slots}</g>')

    # eight passages: four from each search, then one shared ranking
    rank = [3, 0, 6, 4, 1, 7, 2, 5]
    for i in range(8):
        lane, j = divmod(i, 4)
        w = widths[j]
        x0, y0 = 252, lane_y[lane] + j * 15
        mx, my, ry = 512, 58 + i * 20, 58 + rank[i] * 20
        win = rank[i] < 3
        t, go = 1.1 + j * 0.12, 2.6 + i * 0.07
        path = [(t, (x0 - 24, y0)), (t + 0.3, (x0, y0)), (go, (x0, y0))]
        path += [(go + 0.7 * q / 6, (x0 + (mx - x0) * smooth(q / 6), y0 + (my - y0) * smooth(q / 6))) for q in range(1, 7)]
        path += [(4.1 + 0.8 * q / 6, (mx, my + (ry - my) * smooth(q / 6))) for q in range(7)]
        rest = 1 if win else 0.35
        fade = [(t, 0), (t + 0.3, 1), (5.0, 1), (5.3, rest), (8.4, rest), (8.8, 0)]
        bars = f'<rect width="{w}" height="9" rx="4.5" fill="{RICE}"/>'
        if win:
            bars += d.el("rect", {"width": w, "height": 9, "rx": 4.5, "fill": TURMERIC},
                         {"opacity": [(4.9, 0), (5.2, 1)]})
        ghost = [(go, 0), (go + 0.1, 0.35), (8.4, 0.35), (8.8, 0)]
        out.append(d.el("rect", {"x": x0, "y": y0, "width": w, "height": 9, "rx": 4.5, "fill": RICE}, {"opacity": ghost}))
        out.append(d.el("g", {}, {"opacity": fade}, d.el("g", {}, {"translate": path}, bars)))

    for i in range(3):
        y, y2, t = 62.5 + i * 20, 102 + i * 32, 5.3 + i * 0.12
        out.append(d.el("path", {"d": f"M618 {y}C662 {y} 656 {y2} 700 {y2}", "fill": "none", "stroke": TURMERIC,
                                 "stroke-width": 2, "pathLength": 1, "stroke-dasharray": "1 2"},
                        {"stroke-dashoffset": [(t, 1), (t + 0.5, 0)],
                         "opacity": [(t - 0.01, 0), (t, 1), (8.4, 1), (8.8, 0)]}))
        t = 5.8 + i * 0.3
        out.append(d.el("rect", {"x": 710, "y": 95 + i * 32, "height": 14, "rx": 7, "fill": RICE},
                        {"width": [(t, 0), (t + 0.5, answer[i])],
                         "opacity": [(t - 0.01, 0), (t, 1), (8.4, 1), (8.8, 0)]}))
    return "".join(out)


# ---------------------------------------------------------------- kolam

COLS, ROWS, CELL = 17, 4, 46    # no common factor, so one line visits every dot


def kolam(d):
    ox, oy = (880 - COLS * CELL) / 2, (264 - ROWS * CELL) / 2

    def fold(v, size):                      # bounce off the edges
        v %= 2 * size
        return v if v <= size else 2 * size - v

    pts, fine = [], 12
    for i in range(2 * COLS * ROWS * fine):
        x, y = fold(i / fine + 0.5, COLS), fold(i / fine, ROWS)
        # bow the line away from the dot it is passing, fully round at the rim
        dx, dy = x % 1 - 0.5, y % 1 - 0.5
        reach = math.hypot(dx, dy)
        rim = min(x, COLS - x, y, ROWS - y)
        bow = 0.5 + 0.5 * max(0, 1 - rim / 0.5)
        k = 1 + bow * (0.5 - reach) / reach
        pts.append((ox + (x - dx + dx * k) * CELL, oy + (y - dy + dy * k) * CELL))
    path = f"M{n((pts[-1][0] + pts[0][0]) / 2)} {n((pts[-1][1] + pts[0][1]) / 2)}"
    for a, b in zip(pts, pts[1:] + pts[:1]):
        path += f"Q{n(a[0])} {n(a[1])} {n((a[0] + b[0]) / 2)} {n((a[1] + b[1]) / 2)}"
    path += "Z"
    dots = "".join(f'<circle cx="{n(ox + (c + .5) * CELL)}" cy="{n(oy + (r + .5) * CELL)}" r="3.6"/>'
                   for c in range(COLS) for r in range(ROWS))
    line = d.el("path", {"d": path, "fill": "none", "stroke": RICE, "stroke-width": 3, "stroke-linejoin": "round",
                         "pathLength": 1, "stroke-dasharray": "1 2"},
                {"stroke-dashoffset": [(0.6, 1), (15, 0)], "opacity": [(0.59, 0), (0.6, 1), (19, 1), (19.8, 0)]})
    return f'<g fill="{TURMERIC}">{dots}</g>{line}'


for name, title, h, dur, still_at, fn in (
    ("hero", "Pritheev Lingeswaran: a question finds its nearest neighbours in a rotating cloud of points", 436, LOOP, 6.5, hero),
    ("pipeline", "RAG Smart QA: question, keyword and meaning search, re-rank, answer", 292, 9, 8, pipeline),
    ("kolam", "A kolam drawn in one continuous line", 264, 20, 17, kolam),
):
    drawing = Drawing(name, title, 880, h, dur, still_at)
    drawing.build = fn
    OUT.mkdir(exist_ok=True)
    drawing.save()
