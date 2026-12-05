#!/usr/bin/env python3
"""Draw the front page of Friday 4 December 2026 as one image.

Pure standard library: parses the two subset DejaVu TrueType fonts shipped
in fonts/, rasterises their glyph outlines, draws vector icons, and encodes
a PNG with zlib. Deterministic: no clock, no randomness, no iteration over
unordered collections. Writes entry.png to MAKEFUN_OUTPUT_DIR (or /output).
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
SS = 4  # supersampling factor for glyph and polygon rasterisation


# ------------------------------------------------------------------ fonts

class Font:
    """Minimal TrueType reader: cmap format 4, simple (non-composite) glyf."""

    def __init__(self, path):
        with open(path, "rb") as fh:
            self.data = fh.read()
        d = self.data
        (num_tables,) = struct.unpack_from(">H", d, 4)
        tables = {}
        for i in range(num_tables):
            off = 12 + i * 16
            tag = d[off:off + 4].decode("latin-1")
            toff = struct.unpack_from(">I", d, off + 8)[0]
            tables[tag] = toff
        self.tables = tables
        head = tables["head"]
        self.upem = struct.unpack_from(">H", d, head + 18)[0]
        self.index_to_loc = struct.unpack_from(">h", d, head + 50)[0]
        hhea = tables["hhea"]
        self.ascent, self.descent = struct.unpack_from(">hh", d, hhea + 4)
        self.num_hmetrics = struct.unpack_from(">H", d, hhea + 34)[0]
        maxp = tables["maxp"]
        self.num_glyphs = struct.unpack_from(">H", d, maxp + 4)[0]
        self.cmap = self._parse_cmap()
        self._outline_cache = {}
        self._advance_cache = {}
        self._bitmap_cache = {}

    def _parse_cmap(self):
        d = self.data
        off = self.tables["cmap"]
        (n,) = struct.unpack_from(">H", d, off + 2)
        sub = None
        for i in range(n):
            plat, enc, soff = struct.unpack_from(">HHI", d, off + 4 + i * 8)
            if plat == 3 and enc in (1, 10):
                sub = off + soff
                break
        if sub is None:
            for i in range(n):
                plat, _enc, soff = struct.unpack_from(">HHI", d, off + 4 + i * 8)
                if plat == 0:
                    sub = off + soff
                    break
        (fmt,) = struct.unpack_from(">H", d, sub)
        if fmt != 4:
            raise ValueError("unsupported cmap format %d" % fmt)
        seg_count = struct.unpack_from(">H", d, sub + 6)[0] // 2
        end_off = sub + 14
        start_off = end_off + 2 * seg_count + 2
        delta_off = start_off + 2 * seg_count
        range_off = delta_off + 2 * seg_count
        mapping = {}
        for s in range(seg_count):
            end = struct.unpack_from(">H", d, end_off + 2 * s)[0]
            start = struct.unpack_from(">H", d, start_off + 2 * s)[0]
            delta = struct.unpack_from(">h", d, delta_off + 2 * s)[0]
            roff = struct.unpack_from(">H", d, range_off + 2 * s)[0]
            if roff == 0:
                for c in range(start, end + 1):
                    mapping[c] = (c + delta) % 65536
            else:
                for c in range(start, end + 1):
                    gi_off = range_off + 2 * s + roff + 2 * (c - start)
                    g = struct.unpack_from(">H", d, gi_off)[0]
                    if g:
                        mapping[c] = (g + delta) % 65536
        return mapping

    def glyph_id(self, ch):
        return self.cmap.get(ord(ch), 0)

    def advance(self, ch):
        gid = self.glyph_id(ch)
        if gid in self._advance_cache:
            return self._advance_cache[gid]
        hmtx = self.tables["hmtx"]
        if gid < self.num_hmetrics:
            adv = struct.unpack_from(">H", self.data, hmtx + gid * 4)[0]
        else:
            adv = struct.unpack_from(">H", self.data,
                                     hmtx + (self.num_hmetrics - 1) * 4)[0]
        self._advance_cache[gid] = adv
        return adv

    def outline(self, ch):
        """List of polygons in font units, y up. Each polygon is [(x, y)]."""
        gid = self.glyph_id(ch)
        if gid in self._outline_cache:
            return self._outline_cache[gid]
        polys = self._read_glyph(gid)
        self._outline_cache[gid] = polys
        return polys

    def _glyph_span(self, gid):
        d = self.data
        loca = self.tables["loca"]
        if self.index_to_loc == 0:
            o0 = struct.unpack_from(">H", d, loca + gid * 2)[0] * 2
            o1 = struct.unpack_from(">H", d, loca + (gid + 1) * 2)[0] * 2
        else:
            o0 = struct.unpack_from(">I", d, loca + gid * 4)[0]
            o1 = struct.unpack_from(">I", d, loca + (gid + 1) * 4)[0]
        return o0, o1

    def _read_glyph(self, gid):
        d = self.data
        goff = self.tables["glyf"]
        o0, o1 = self._glyph_span(gid)
        if o1 <= o0:
            return []
        p = goff + o0
        (n_contours,) = struct.unpack_from(">h", d, p)
        if n_contours <= 0:
            return []  # composite glyphs: none in the shipped subsets
        end_pts = struct.unpack_from(">%dh" % n_contours, d, p + 10)
        n_points = end_pts[-1] + 1
        instr_len = struct.unpack_from(">H", d, p + 10 + 2 * n_contours)[0]
        q = p + 10 + 2 * n_contours + 2 + instr_len
        flags = []
        while len(flags) < n_points:
            f = d[q]
            q += 1
            flags.append(f)
            if f & 0x08:
                rep = d[q]
                q += 1
                flags.extend([f] * rep)
        xs = []
        x = 0
        for f in flags:
            if f & 0x02:
                v = d[q]
                q += 1
                x += v if (f & 0x10) else -v
            elif f & 0x10:
                pass
            else:
                x += struct.unpack_from(">h", d, q)[0]
                q += 2
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 0x04:
                v = d[q]
                q += 1
                y += v if (f & 0x20) else -v
            elif f & 0x20:
                pass
            else:
                y += struct.unpack_from(">h", d, q)[0]
                q += 2
            ys.append(y)
        pts = [(xs[i], ys[i], bool(flags[i] & 0x01)) for i in range(n_points)]
        polys = []
        start = 0
        for end in end_pts:
            polys.append(_flatten_contour(pts[start:end + 1]))
            start = end + 1
        return polys


def _flatten_contour(pts, steps=10):
    """TrueType outline -> polygon in font units, y up. Quadratic segments
    are subdivided into straight pieces."""
    n = len(pts)
    if n == 0:
        return []
    if n == 1:
        return [(float(pts[0][0]), float(pts[0][1]))]
    on_idx = [i for i, p in enumerate(pts) if p[2]]
    if not on_idx:
        # All points off-curve: implied on-curve midpoints between each pair.
        exp = []
        for i in range(n):
            p = pts[i]
            q = pts[(i + 1) % n]
            exp.append((p[0], p[1], False))
            exp.append(((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0, True))
        pts = exp
        n = len(pts)
        on_idx = [i for i, p in enumerate(pts) if p[2]]
    start = on_idx[0]
    pts = pts[start:] + pts[:start]
    n = len(pts)
    poly = [(float(pts[0][0]), float(pts[0][1]))]
    i = 1
    while i < n:
        x, y, on = pts[i]
        if on:
            poly.append((float(x), float(y)))
            i += 1
        else:
            nx, ny, non = pts[(i + 1) % n]
            if non:
                ex, ey = float(nx), float(ny)
            else:
                ex, ey = (x + nx) / 2.0, (y + ny) / 2.0
            sx, sy = poly[-1]
            cx, cy = float(x), float(y)
            for s in range(1, steps + 1):
                t = s / steps
                mt = 1.0 - t
                poly.append((mt * mt * sx + 2 * mt * t * cx + t * t * ex,
                             mt * mt * sy + 2 * mt * t * cy + t * t * ey))
            i += 1
    return poly


# ------------------------------------------------------------- rasterising

def fill_coverage(polys, w, h):
    """Alpha coverage (bytes 0..255, w*h) of polygons in local pixel coords.
    Non-zero winding rule, supersampled SS x SS per pixel."""
    rows = [bytearray(w * SS) for _ in range(h * SS)]
    edges = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % n]
            if ay != by:
                edges.append((ax, ay, bx, by))
    for sy in range(h * SS):
        y = (sy + 0.5) / SS
        cross = []
        for ax, ay, bx, by in edges:
            if (ay <= y < by) or (by <= y < ay):
                t = (y - ay) / (by - ay)
                cross.append((ax + t * (bx - ax), 1 if by > ay else -1))
        if not cross:
            continue
        cross.sort(key=lambda c: c[0])
        row = rows[sy]
        prev = None
        winding = 0
        for cx, direction in cross:
            if prev is not None and winding != 0:
                xa = int(math.ceil(prev * SS - 0.5))
                xb = int(math.ceil(cx * SS - 0.5))
                if xa < 0:
                    xa = 0
                if xb > w * SS:
                    xb = w * SS
                for sx in range(xa, xb):
                    row[sx] = 1
            winding += direction
            prev = cx
    out = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            total = 0
            for dy in range(SS):
                row = rows[y * SS + dy]
                base = x * SS
                for dx in range(SS):
                    total += row[base + dx]
            out[y * w + x] = (total * 255 + 8) // 16
    return bytes(out)


def glyph_bitmap(font, ch, px):
    """Render one glyph at em size px -> (w, h, x0, y0, alpha) or None.
    (x0, y0) is the bitmap's top-left in pixel coords relative to the pen
    position on the baseline."""
    key = (ch, px)
    if key in font._bitmap_cache:
        return font._bitmap_cache[key]
    polys = font.outline(ch)
    if not polys:
        font._bitmap_cache[key] = None
        return None
    scale = px / font.upem
    tpolys = [[(x * scale, -y * scale) for (x, y) in poly] for poly in polys]
    minx = min(x for poly in tpolys for x, _y in poly)
    maxx = max(x for poly in tpolys for x, _y in poly)
    miny = min(y for poly in tpolys for _x, y in poly)
    maxy = max(y for poly in tpolys for _x, y in poly)
    px0 = int(math.floor(minx))
    py0 = int(math.floor(miny))
    w = int(math.ceil(maxx)) - px0
    h = int(math.ceil(maxy)) - py0
    if w <= 0 or h <= 0:
        font._bitmap_cache[key] = None
        return None
    local = [[(x - px0, y - py0) for (x, y) in poly] for poly in tpolys]
    alpha = fill_coverage(local, w, h)
    result = (w, h, px0, py0, alpha)
    font._bitmap_cache[key] = result
    return result


# ------------------------------------------------------------------ canvas

class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bytes(bg) * (w * h))

    def _blend(self, x, y, color, alpha):
        if alpha == 0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if alpha == 255:
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]
        else:
            inv = 255 - alpha
            self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
            self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
            self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.w, int(x + w))
        y1 = min(self.h, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def blit(self, x0, y0, w, h, alpha, color):
        for yy in range(h):
            for xx in range(w):
                a = alpha[yy * w + xx]
                if a:
                    self._blend(x0 + xx, y0 + yy, color, a)

    def fill_poly(self, poly, color):
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        x0 = int(math.floor(min(xs)))
        y0 = int(math.floor(min(ys)))
        x1 = int(math.ceil(max(xs)))
        y1 = int(math.ceil(max(ys)))
        w = x1 - x0
        h = y1 - y0
        if w <= 0 or h <= 0:
            return
        local = [(x - x0, y - y0) for (x, y) in poly]
        alpha = fill_coverage([local], w, h)
        self.blit(x0, y0, w, h, alpha, color)

    def fill_circle(self, cx, cy, r, color):
        x0 = int(math.floor(cx - r))
        y0 = int(math.floor(cy - r))
        x1 = int(math.ceil(cx + r))
        y1 = int(math.ceil(cy + r))
        for yy in range(y0, y1 + 1):
            dy = yy + 0.5 - cy
            dx = math.sqrt(max(0.0, r * r - dy * dy))
            xa = int(math.ceil(cx - dx))
            xb = int(math.floor(cx + dx))
            self.fill_rect(xa, yy, xb - xa + 1, 1, color)

    def ring(self, cx, cy, r, width, color):
        pts = []
        n = 48
        for i in range(n + 1):
            t = 2 * math.pi * i / n
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        self.polyline(pts, width, color)

    def line(self, x0, y0, x1, y1, width, color):
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length == 0:
            self.fill_circle(x0, y0, width / 2.0, color)
            return
        nx = -dy / length * width / 2.0
        ny = dx / length * width / 2.0
        self.fill_poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                        (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    def round_rect(self, x, y, w, h, r, color):
        self.fill_rect(x + r, y, w - 2 * r, h, color)
        self.fill_rect(x, y + r, w, h - 2 * r, color)
        self.fill_circle(x + r, y + r, r, color)
        self.fill_circle(x + w - r, y + r, r, color)
        self.fill_circle(x + r, y + h - r, r, color)
        self.fill_circle(x + w - r, y + h - r, r, color)


# -------------------------------------------------------------------- text

def text_width(font, px, text, tracking=0):
    total = 0
    for ch in text:
        total += font.advance(ch)
    total = total * px / font.upem
    if len(text) > 1:
        total += tracking * (len(text) - 1)
    return total


def draw_text(cv, font, px, x, y, text, color, tracking=0):
    """Draw text with its baseline at y. Returns the width drawn."""
    pen = float(x)
    step = px / font.upem
    for ch in text:
        adv = font.advance(ch) * step
        if ch != " ":
            bm = glyph_bitmap(font, ch, px)
            if bm is not None:
                w, h, bx, by, alpha = bm
                cv.blit(int(round(pen)) + bx, int(round(y)) + by,
                        w, h, alpha, color)
        pen += adv + tracking
    return pen - x


def wrap_text(font, px, text, max_w):
    words = text.split(" ")
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_width(font, px, trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------- icons
# Each icon is drawn in white (col) inside a coloured medallion, centred
# on (cx, cy), about 2*s across. All shapes are code-drawn primitives.

def icon_chip(cv, cx, cy, s, col):
    cv.polyline([(cx - s, cy - s), (cx + s, cy - s), (cx + s, cy + s),
                 (cx - s, cy + s), (cx - s, cy - s)], 4, col)
    iw = s * 0.42
    cv.fill_rect(cx - iw, cy - iw, iw * 2, iw * 2, col)
    for f in (-0.5, 0.0, 0.5):
        cv.fill_rect(cx + f * s - 2, cy - s - 9, 4, 9, col)
        cv.fill_rect(cx + f * s - 2, cy + s, 4, 9, col)
        cv.fill_rect(cx - s - 9, cy + f * s - 2, 9, 4, col)
        cv.fill_rect(cx + s, cy + f * s - 2, 9, 4, col)


def icon_bars(cv, cx, cy, s, col):
    bw = s * 0.42
    gap = s * 0.28
    heights = [s * 1.5, s * 1.0, s * 0.55]
    x = cx - s
    for hh in heights:
        cv.fill_rect(x, cy + s - hh, bw, hh, col)
        x += bw + gap
    tx, ty = cx + s, cy + s * 0.55
    cv.line(cx - s, cy - s * 0.7, tx, ty, 4, col)
    cv.line(tx, ty, tx - 12, ty - 11, 4, col)
    cv.line(tx, ty, tx - 13, ty + 1, 4, col)


def icon_tanker(cv, cx, cy, s, col):
    cv.fill_poly([(cx - s, cy - 0.1 * s), (cx + s, cy - 0.1 * s),
                  (cx + s * 0.75, cy + 0.55 * s),
                  (cx - s * 0.75, cy + 0.55 * s)], col)
    cv.fill_rect(cx - 0.7 * s, cy - 0.75 * s, 0.4 * s, 0.6 * s, col)
    cv.fill_rect(cx - 0.2 * s, cy - 0.75 * s, 0.4 * s, 0.6 * s, col)
    cv.fill_rect(cx + 0.3 * s, cy - 0.75 * s, 0.4 * s, 0.6 * s, col)
    for dy in (0.8 * s, 1.05 * s):
        pts = []
        for i in range(9):
            t = i / 8.0
            pts.append((cx - s + 2 * s * t, cy + dy + (3 if i % 2 else -3)))
        cv.polyline(pts, 3, col)


def icon_alert(cv, cx, cy, s, col):
    cv.polyline([(cx, cy - s), (cx + s, cy + 0.8 * s),
                 (cx - s, cy + 0.8 * s), (cx, cy - s)], 5, col)
    cv.fill_rect(cx - 2.5, cy - 0.35 * s, 5, 0.75 * s, col)
    cv.fill_circle(cx, cy + 0.55 * s, 3.5, col)


def icon_globe(cv, cx, cy, s, col):
    cv.ring(cx, cy, s, 4, col)
    pts = []
    for i in range(33):
        t = 2 * math.pi * i / 32
        pts.append((cx + 0.45 * s * math.cos(t), cy + s * math.sin(t)))
    cv.polyline(pts, 3, col)
    for f in (-0.55, 0.55):
        yy = cy + f * s
        dx = math.sqrt(max(0.0, s * s - (f * s) ** 2))
        cv.line(cx - dx, yy, cx + dx, yy, 3, col)


def icon_crowd(cv, cx, cy, s, col):
    # Three people (a crowd): side figures first, centre figure in front.
    cv.fill_circle(cx - 0.62 * s, cy - 0.25 * s, 0.26 * s, col)
    cv.fill_poly([(cx - 0.95 * s, cy + 0.75 * s),
                  (cx - 0.82 * s, cy + 0.05 * s),
                  (cx - 0.42 * s, cy + 0.05 * s),
                  (cx - 0.3 * s, cy + 0.75 * s)], col)
    cv.fill_circle(cx + 0.62 * s, cy - 0.25 * s, 0.26 * s, col)
    cv.fill_poly([(cx + 0.3 * s, cy + 0.75 * s),
                  (cx + 0.42 * s, cy + 0.05 * s),
                  (cx + 0.82 * s, cy + 0.05 * s),
                  (cx + 0.95 * s, cy + 0.75 * s)], col)
    cv.fill_circle(cx, cy - 0.45 * s, 0.32 * s, col)
    cv.fill_poly([(cx - 0.55 * s, cy + 0.75 * s),
                  (cx - 0.38 * s, cy - 0.05 * s),
                  (cx + 0.38 * s, cy - 0.05 * s),
                  (cx + 0.55 * s, cy + 0.75 * s)], col)


ICONS = {
    "chip": icon_chip,
    "bars": icon_bars,
    "tanker": icon_tanker,
    "alert": icon_alert,
    "globe": icon_globe,
    "crowd": icon_crowd,
}


# ------------------------------------------------------------------ layout

PAPER = (245, 240, 230)
NAVY = (16, 35, 60)
GOLD = (224, 169, 62)
INK = (26, 26, 26)
MUTED = (90, 100, 112)
BODY = (58, 64, 74)
SUBLINE = (199, 210, 222)
WHITE = (255, 255, 255)

# (kicker, headline, body, accent colour, icon)
# Every story was reported on Friday 4 December 2026 by at least two major
# outlets; full source list in README.md.
CARDS = [
    ("CHIPS · USA",
     "TSMC bets $100bn more on America",
     "Chip giant adds $100bn to its Arizona campus; total U.S. plan now $365bn.",
     (15, 118, 110), "chip"),
    ("ECONOMY · USA",
     "U.S. jobs shrink, jobless rate falls",
     "Employers cut 6,000 jobs in November; unemployment dipped to 4.0%.",
     (47, 125, 50), "bars"),
    ("ENERGY · STRAIT OF HORMUZ",
     "Three tankers hit mines, Iran says",
     "Revolutionary Guard reports blasts and fires. The claim could not be verified.",
     (179, 38, 30), "tanker"),
    ("UNREST · INDONESIA",
     "62 killed in Papua riots",
     "Police put the toll from this week's riots at 62 dead; 69 hurt, 11,000 evacuated.",
     (106, 61, 154), "alert"),
    ("EUROPE · DAVOS",
     "Lagarde to lead the World Economic Forum",
     "Outgoing ECB chief, 70, takes the chair in March 2027 after a unanimous vote.",
     (31, 78, 121), "globe"),
    ("POLITICS · LEBANON",
     "Hezbollah's 'day of rage' fills streets",
     "Nationwide sit-ins over a weapons case deepen the standoff with the government.",
     (180, 83, 9), "crowd"),
]


def build_image():
    here = os.path.dirname(os.path.abspath(__file__))
    regular = Font(os.path.join(here, "fonts", "DejaVuSans-subset.ttf"))
    bold = Font(os.path.join(here, "fonts", "DejaVuSans-Bold-subset.ttf"))
    cv = Canvas(W, H, PAPER)

    # Header band: kicker, the date in large type, one-line summary.
    cv.fill_rect(0, 0, W, 176, NAVY)
    cv.fill_rect(0, 176, W, 4, GOLD)
    draw_text(cv, bold, 20, 32, 32, "THE WORLD IN ONE IMAGE", GOLD,
              tracking=4)
    draw_text(cv, bold, 62, 32, 110, "FRIDAY 4 DECEMBER 2026", WHITE)
    draw_text(cv, regular, 20, 32, 150,
              "Six stories that defined the day, from the world's biggest newsrooms.",
              SUBLINE)

    # Grid of six story cards: 2 columns x 3 rows.
    margin = 32
    gap = 20
    top = 200
    row_h = 245
    col_w = 470
    for idx, (kicker, headline, body, color, icon) in enumerate(CARDS):
        col = idx % 2
        row = idx // 2
        x = margin + col * (col_w + gap)
        y = top + row * (row_h + 18)
        cv.round_rect(x, y, col_w, row_h, 16, WHITE)
        cv.fill_rect(x + 16, y, col_w - 32, 6, color)
        mx, my = x + 22, y + 20
        cv.round_rect(mx, my, 76, 76, 16, color)
        ICONS[icon](cv, mx + 38, my + 38, 26, WHITE)
        draw_text(cv, bold, 17, mx + 90, my + 34, kicker, color, tracking=1)
        lines = wrap_text(bold, 28, headline, col_w - 44)
        yy = y + 122
        for ln in lines[:2]:
            draw_text(cv, bold, 28, x + 22, yy, ln, INK)
            yy += 34
        blines = wrap_text(regular, 18, body, col_w - 44)
        yy = y + 196
        for ln in blines[:2]:
            draw_text(cv, regular, 18, x + 22, yy, ln, BODY)
            yy += 23

    # Footer: sources and the day the stories belong to.
    foot = ("Sources: Reuters · AP · BBC · Al Jazeera · L'Orient Today — "
            "All six stories reported Friday 4 December 2026.")
    fw = text_width(regular, 16, foot)
    draw_text(cv, regular, 16, int((W - fw) / 2), 1002, foot, MUTED)
    return cv


# --------------------------------------------------------------------- png

def encode_png(cv):
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)
        raw += cv.px[y * cv.w * 3:(y + 1) * cv.w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    data = encode_png(build_image())
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    sys.stdout.write("wrote %s (%d bytes, %dx%d)\n" % (path, len(data), W, H))


if __name__ == "__main__":
    main()
