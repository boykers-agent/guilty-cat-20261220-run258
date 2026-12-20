#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

Pure-stdlib procedural illustration. A small supersampling rasterizer
(polygons, rotated ellipses, thick strokes, quadratic beziers, a tiny
bitmap font) renders the scene at 2048x2048, box-downsamples it to
1024x1024, and writes a PNG using only zlib + struct. No PIL.

Scene: a big orange cat sits on a kitchen counter beside a mug it has
just knocked over. Coffee spreads in a puddle, one paw is still next
to the tipped mug, coffee paw-prints trail away, ears are flattened,
and the eyes slide sideways in a classic guilty side-glance while a
speech bubble insists: "I WAS FRAMED. BY GRAVITY."
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024                # final image size
SW, SH = W * SS, H * SS     # render size

# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def _span(self, y, x0, x1, col, alpha):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[i:i + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = col
            px = self.px
            for k in range(i, i + n * 3, 3):
                px[k] = int(px[k] * ia + r * a)
                px[k + 1] = int(px[k + 1] * ia + g * a)
                px[k + 2] = int(px[k + 2] * ia + b * a)

    def rect(self, x, y, w, h, col, alpha=255):
        x, y, w, h = [int(round(v * SS)) for v in (x, y, w, h)]
        for yy in range(y, y + h):
            self._span(yy, x, x + w - 1, col, alpha)

    def polygon(self, pts, col, alpha=255):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(math.floor(min(ys))), int(math.ceil(max(ys)))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) / (yy2 - yy1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(math.ceil(nodes[i] - 0.5)),
                           int(math.floor(nodes[i + 1] - 0.5)), col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        cr, sr = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2)
        eyt = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
        for y in range(int(cy - eyt), int(cy + eyt) + 1):
            dy = y + 0.5 - cy
            # solve for x extent on this scanline
            # ((dx*cr + dy*sr)/rx)^2 + ((-dx*sr + dy*cr)/ry)^2 = 1
            A = (cr / rx) ** 2 + (sr / ry) ** 2
            B = 2 * dy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
            C = (dy * sr / rx) ** 2 + (dy * cr / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            xa = cx + (-B - sq) / (2 * A)
            xb = cx + (-B + sq) / (2 * A)
            self._span(y, int(math.ceil(xa - 0.5)),
                       int(math.floor(xb - 0.5)), col, alpha)

    def circle(self, cx, cy, r, col, alpha=255):
        self.ellipse(cx, cy, r, r, col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        """Thick round-capped segment."""
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
        self.circle(x1, y1, width / 2, col, alpha)
        self.circle(x2, y2, width / 2, col, alpha)

    def polyline(self, pts, width, col, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, col, alpha)

    def bezier(self, p0, p1, p2, width, col, alpha=255, steps=40):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            u = 1 - t
            pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
        self.polyline(pts, width, col, alpha)

    def rounded_rect(self, x, y, w, h, r, col, alpha=255):
        self.rect(x + r, y, w - 2 * r, h, col, alpha)
        self.rect(x, y + r, w, h - 2 * r, col, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col, alpha)

    def downsample(self):
        """Box-downsample SS x SS blocks to the final W x H image."""
        out = bytearray(W * H * 3)
        px, sw = self.px, self.w
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                base = ((y * SS) * sw + x * SS) * 3
                for dy in range(SS):
                    i = base + dy * sw * 3
                    for dx in range(SS):
                        j = i + dx * 3
                        r += px[j]
                        g += px[j + 1]
                        b += px[j + 2]
                o = (y * W + x) * 3
                n = SS * SS
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)

# ------------------------------------------------------------------- font
# Tiny 5x7 bitmap font, only the glyphs the caption needs.

FONT = {
    ' ': ["     "] * 7,
    '.': ["     ", "     ", "     ", "     ", "     ", "  #  ", "  #  "],
    'A': [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    'B': ["#### ", "#   #", "#   #", "#### ", "#   #", "#   #", "#### "],
    'D': ["###  ", "#  # ", "#   #", "#   #", "#   #", "#  # ", "###  "],
    'E': ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    'F': ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    'G': [" ####", "#    ", "#    ", "#  ##", "#   #", "#   #", " ### "],
    'I': ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "#####"],
    'M': ["#   #", "## ##", "# # #", "# # #", "#   #", "#   #", "#   #"],
    'R': ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    'S': [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    'T': ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    'V': ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    'W': ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    'Y': ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
}


def draw_text(cv, text, cx, y, scale, col):
    """Draw text centered horizontally on cx, top edge at y."""
    cw = 6 * scale
    x = cx - (len(text) * cw - scale) / 2
    for ch in text:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col_i, bit in enumerate(line):
                if bit == '#':
                    cv.rect(x + col_i * scale, y + row * scale,
                            scale, scale, col)
        x += cw

# ---------------------------------------------------------------- palette

INK = (58, 36, 20)          # warm dark brown outlines
WALL = (207, 231, 218)      # pale mint kitchen wall
WALL_D = (178, 211, 194)
TILE = (188, 219, 203)
COUNTER = (201, 141, 84)    # warm wood countertop
COUNTER_D = (170, 112, 62)
COUNTER_L = (222, 166, 106)
ORANGE = (245, 158, 66)     # cat
ORANGE_D = (214, 116, 36)   # stripes / shading
ORANGE_L = (252, 187, 110)
CREAM = (255, 241, 220)
PINK = (244, 164, 164)
COFFEE = (75, 42, 22)
COFFEE_L = (116, 70, 38)
MUG = (31, 122, 140)        # teal mug
MUG_D = (22, 92, 108)
MUG_L = (72, 164, 182)
WHITE = (255, 255, 255)
SWEAT = (110, 190, 235)

# ------------------------------------------------------------------ scene

def draw_kitchen(cv):
    # wall + backsplash tiles
    cv.rect(0, 0, W, 660, WALL)
    cv.rect(0, 500, W, 160, TILE)
    for x in range(0, W + 1, 128):
        cv.line(x, 500, x, 660, 4, WALL_D)
    cv.line(0, 580, W, 580, 4, WALL_D)
    cv.line(0, 500, W, 500, 6, WALL_D)
    # shelf with jars, top-left
    cv.rect(48, 168, 300, 16, COUNTER_D)
    cv.rect(48, 184, 300, 8, INK, 60)
    for jx, jw, jh, jc in ((76, 56, 92, MUG), (150, 48, 70, (226, 120, 90)),
                           (214, 62, 104, (240, 196, 90)),
                           (292, 40, 62, (150, 190, 140))):
        cv.rounded_rect(jx, 168 - jh, jw, jh, 10, jc)
        cv.rect(jx + 6, 168 - jh - 12, jw - 12, 14, INK)
        cv.rect(jx + 8, 168 - jh + 14, 10, jh - 34, WHITE, 70)
    # wall clock, right
    cv.circle(896, 368, 62, INK)
    cv.circle(896, 368, 54, WHITE)
    for ang in range(0, 360, 30):
        a = math.radians(ang)
        cv.line(896 + 44 * math.sin(a), 368 - 44 * math.cos(a),
                896 + 50 * math.sin(a), 368 - 50 * math.cos(a), 5, INK)
    cv.line(896, 368, 896, 330, 8, INK)          # hour hand up
    cv.line(896, 368, 924, 382, 6, INK)          # minute hand
    cv.circle(896, 368, 7, (214, 70, 60))
    # countertop
    cv.rect(0, 660, W, H - 660, COUNTER)
    cv.rect(0, 660, W, 26, COUNTER_L)
    cv.line(0, 660, W, 660, 7, INK)
    for gy, alpha in ((730, 60), (800, 45), (880, 55), (960, 40)):
        cv.bezier((-20, gy), (340, gy - 16), (700, gy + 14), 5,
                  COUNTER_D, alpha)
        cv.bezier((560, gy + 8), (820, gy - 10), (1050, gy + 6), 5,
                  COUNTER_D, alpha)


def draw_shadow(cv):
    cv.ellipse(420, 918, 300, 52, INK, 70)
    cv.ellipse(800, 858, 190, 40, INK, 60)


def draw_tail(cv):
    # tail curling around the left side, tip flicking up
    pts = [(250, 880), (150, 900), (92, 850), (96, 760), (140, 700)]
    cv.polyline(pts, 62, INK)
    cv.polyline(pts, 50, ORANGE)
    for tx, ty in ((120, 872), (100, 800), (112, 732)):
        cv.line(tx - 22, ty + 12, tx + 24, ty - 14, 13, ORANGE_D)
    cv.circle(140, 700, 26, ORANGE_L)


def draw_body(cv):
    # haunches
    cv.ellipse(232, 838, 108, 92, INK)
    cv.ellipse(232, 838, 98, 82, ORANGE)
    cv.ellipse(580, 838, 108, 92, INK)
    cv.ellipse(580, 838, 98, 82, ORANGE)
    # sitting pear body
    cv.ellipse(406, 712, 238, 232, INK)
    cv.ellipse(406, 712, 228, 222, ORANGE)
    # cream belly
    cv.ellipse(406, 756, 138, 158, CREAM)
    # body stripes on the flanks
    for sx, sy, rot in ((228, 660, 0.5), (216, 740, 0.25),
                        (584, 660, -0.5), (596, 740, -0.25)):
        cv.ellipse(sx, sy, 44, 13, ORANGE_D, rot=rot)
    # left front leg planted on the counter
    cv.line(322, 700, 322, 866, 78, INK)
    cv.line(322, 700, 322, 866, 64, ORANGE)
    cv.ellipse(322, 884, 56, 34, INK)
    cv.ellipse(322, 884, 48, 27, ORANGE_L)
    for tx in (302, 322, 342):
        cv.line(tx, 868, tx, 890, 6, INK)
    # right arm stretched out, paw still beside the fallen mug
    cv.line(528, 676, 688, 756, 76, INK)
    cv.line(528, 676, 688, 756, 62, ORANGE)
    for sx, sy in ((576, 700), (622, 724)):
        cv.line(sx - 8, sy - 26, sx + 14, sy + 24, 12, ORANGE_D)
    cv.ellipse(712, 768, 58, 40, INK, rot=0.45)
    cv.ellipse(712, 768, 50, 33, ORANGE_L, rot=0.45)
    for tx, ty in ((734, 742), (748, 762), (752, 784)):
        cv.line(tx - 16, ty - 6, tx + 2, ty + 8, 6, INK)
    # a drip of coffee falling from the guilty paw
    cv.ellipse(742, 822, 9, 15, COFFEE)
    cv.ellipse(742, 850, 6, 10, COFFEE)


def draw_head(cv):
    cx, cy = 406, 392
    # flattened, drooping ears (the universal sign of guilt)
    cv.polygon([(268, 252), (104, 318), (128, 396), (262, 384)], INK)
    cv.polygon([(262, 268), (132, 322), (148, 380), (256, 370)], ORANGE)
    cv.polygon([(244, 300), (168, 330), (182, 362), (240, 354)], PINK)
    cv.polygon([(544, 252), (708, 318), (684, 396), (550, 384)], INK)
    cv.polygon([(550, 268), (680, 322), (664, 380), (556, 370)], ORANGE)
    cv.polygon([(568, 300), (644, 330), (630, 362), (572, 354)], PINK)
    # big round head
    cv.circle(cx, cy, 216, INK)
    cv.circle(cx, cy, 206, ORANGE)
    # cheek fluff
    cv.ellipse(222, 486, 52, 66, ORANGE, rot=0.5)
    cv.ellipse(590, 486, 52, 66, ORANGE, rot=-0.5)
    # forehead stripes
    for sx, tilt in ((348, -14), (406, 0), (464, 14)):
        cv.line(sx - tilt, 206, sx + tilt, 272, 17, ORANGE_D)
    # cheek stripes
    for sx, sy, rot in ((238, 430, 0.35), (246, 478, 0.15),
                        (574, 430, -0.35), (566, 478, -0.15)):
        cv.ellipse(sx, sy, 40, 11, ORANGE_D, rot=rot)
    # cream muzzle
    cv.ellipse(cx, 502, 118, 76, CREAM)
    # worried raised brows, angled up toward the middle
    cv.line(272, 316, 352, 290, 15, INK)
    cv.line(540, 316, 460, 290, 15, INK)
    # eyes: whites with pupils sliding AWAY from the mug (pure innocence)
    for ex in (326, 486):
        cv.ellipse(ex, 398, 56, 66, INK)
        cv.ellipse(ex, 398, 49, 59, WHITE)
        cv.circle(ex - 27, 394, 22, INK)            # pupil, slid sideways
        cv.circle(ex - 34, 386, 7, WHITE)           # highlight
        # heavy guilty eyelid over the top of the eye
        cv.polygon([(ex - 56, 398), (ex - 50, 348), (ex, 332),
                    (ex + 50, 348), (ex + 56, 398), (ex + 30, 360),
                    (ex, 352), (ex - 30, 360)], ORANGE)
        cv.bezier((ex - 54, 390), (ex, 348), (ex + 54, 390), 8, INK)
    # nose + small wobbly "who, me?" mouth
    cv.polygon([(cx - 26, 478), (cx + 26, 478), (cx, 506)], PINK)
    cv.polygon([(cx - 26, 478), (cx + 26, 478), (cx, 506)], INK, 0)
    cv.line(cx, 506, cx, 520, 7, INK)
    cv.bezier((cx, 520), (cx - 26, 542), (cx - 52, 528), 8, INK)
    cv.bezier((cx, 520), (cx + 26, 542), (cx + 52, 528), 8, INK)
    # one tiny fang of panic
    cv.polygon([(cx + 34, 532), (cx + 48, 530), (cx + 42, 552)], WHITE)
    # drooping whiskers
    for side in (-1, 1):
        for i, (dy, droop) in enumerate(((-6, 16), (16, 34), (38, 52))):
            x0 = cx + side * 92
            cv.bezier((x0, 492 + dy),
                      (cx + side * 190, 492 + dy + droop // 2),
                      (cx + side * 268, 492 + dy + droop), 6, INK, 170)
    # blush of shame
    cv.ellipse(268, 508, 40, 22, PINK, 120)
    cv.ellipse(544, 508, 40, 22, PINK, 120)
    # sweat drop flying off
    cv.polygon([(648, 238), (622, 292), (674, 292)], SWEAT)
    cv.circle(648, 292, 26, SWEAT)
    cv.circle(638, 284, 8, WHITE, 200)
    cv.polygon([(150, 222), (132, 262), (168, 262)], SWEAT)
    cv.circle(150, 262, 18, SWEAT)


def draw_spill(cv):
    # spreading coffee puddle, lobed and glossy
    lobes = [(716, 884, 268, 62), (560, 922, 190, 48), (880, 916, 150, 44),
             (470, 876, 110, 34), (800, 846, 150, 36)]
    for x, y, rx, ry in lobes:
        cv.ellipse(x, y, rx, ry, COFFEE)
    for x, y, rx, ry in ((660, 872, 150, 30), (540, 910, 90, 20),
                         (860, 902, 70, 16)):
        cv.ellipse(x, y, rx, ry, COFFEE_L, 160)
    # glossy highlights
    for x, y, rx, ry in ((620, 862, 64, 10), (820, 884, 46, 8),
                         (520, 904, 36, 7)):
        cv.ellipse(x, y, rx, ry, WHITE, 90)
    # splashes and stray droplets
    for x, y, r in ((420, 838, 13), (382, 884, 9), (958, 852, 12),
                    (986, 906, 8), (918, 800, 9), (640, 800, 8),
                    (452, 946, 10), (330, 930, 7), (1010, 960, 9)):
        cv.circle(x, y, r, COFFEE)
    for x, y in ((446, 818), (940, 826), (600, 782)):
        cv.ellipse(x, y, 7, 13, COFFEE)


def draw_pawprints(cv):
    # coffee paw-prints tiptoeing away from the scene of the crime
    prints = [(392, 962, 0.4), (300, 986, -0.3), (206, 966, 0.35),
              (116, 990, -0.25)]
    for x, y, rot in prints:
        cv.ellipse(x, y, 26, 20, COFFEE, 215, rot=rot)
        for dx, dy in ((-24, -20), (-8, -28), (10, -28), (26, -18)):
            cv.ellipse(x + dx, y + dy, 9, 12, COFFEE, 215, rot=rot)


def draw_mug(cv):
    # mug knocked on its side, mouth facing the cat, coffee pouring out
    # handle first (behind body), sticking up-right
    cv.bezier((884, 700), (972, 668), (966, 780), 30, INK)
    cv.bezier((884, 700), (972, 668), (966, 780), 18, MUG)
    # body: tapered cylinder lying down
    body = [(768, 668), (902, 692), (902, 828), (768, 852)]
    cv.polygon([(x, y) for x, y in body], INK)
    inner = [(776, 680), (892, 702), (892, 818), (776, 840)]
    cv.polygon(inner, MUG)
    # cream stripe + shading + shine
    cv.polygon([(826, 690), (856, 695), (856, 825), (826, 830)], CREAM)
    cv.polygon([(776, 806), (892, 786), (892, 818), (776, 840)], MUG_D)
    cv.polygon([(776, 680), (892, 702), (892, 724), (776, 704)], MUG_L)
    # little heart logo on the mug, now sideways
    cv.circle(791, 748, 12, (226, 90, 90))
    cv.circle(813, 748, 12, (226, 90, 90))
    cv.polygon([(780, 754), (824, 754), (802, 786)], (226, 90, 90))
    # open mouth of the mug: dark ellipse rim
    cv.ellipse(770, 760, 34, 94, INK)
    cv.ellipse(770, 760, 26, 84, MUG_L)
    cv.ellipse(768, 760, 19, 74, COFFEE)
    cv.ellipse(764, 726, 9, 30, COFFEE_L)
    # coffee stream pouring from the mouth into the puddle
    cv.polygon([(748, 806), (776, 818), (742, 884), (706, 880)], COFFEE)
    cv.polygon([(748, 820), (760, 826), (736, 878), (722, 876)], COFFEE_L)
    cv.ellipse(724, 886, 44, 14, COFFEE_L)
    # impact splashes where the stream lands
    for x, y, r in ((676, 862, 8), (772, 856, 7), (724, 838, 6)):
        cv.circle(x, y, r, COFFEE)
    # steam curls rising from the hot spill
    for sx, sy in ((700, 800), (820, 820), (600, 840)):
        cv.bezier((sx, sy), (sx - 26, sy - 52), (sx + 22, sy - 96),
                  9, WHITE, 150)
        cv.bezier((sx + 22, sy - 96), (sx + 52, sy - 128),
                  (sx + 18, sy - 162), 8, WHITE, 110)
    # shock ticks around the fallen mug
    for x1, y1, x2, y2 in ((724, 624, 700, 588), (820, 612, 820, 572),
                           (916, 640, 946, 606)):
        cv.line(x1, y1, x2, y2, 11, (226, 90, 90))


def draw_bubble(cv):
    # speech bubble with the cat's airtight defence
    cv.polygon([(700, 196), (612, 300), (788, 214)], INK)
    cv.polygon([(706, 190), (632, 288), (782, 206)], WHITE)
    cv.rounded_rect(560, 44, 432, 168, 42, INK)
    cv.rounded_rect(568, 52, 416, 152, 36, WHITE)
    draw_text(cv, "I WAS FRAMED.", 776, 82, 5, INK)
    draw_text(cv, "BY GRAVITY.", 776, 140, 5, INK)


def render():
    cv = Canvas(SW, SH, WALL)
    draw_kitchen(cv)
    draw_shadow(cv)
    draw_spill(cv)
    draw_pawprints(cv)
    draw_tail(cv)
    draw_body(cv)
    draw_head(cv)
    draw_mug(cv)
    draw_bubble(cv)
    return cv.downsample()

# -------------------------------------------------------------------- png

def write_png(path, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    rgb = render()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        size = write_png(path, rgb)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        size = write_png(path, rgb)
    print(f"wrote {path} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
