#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Pure-stdlib procedural picture: an orange tabby caught sitting on a
keyboard, one paw still planted on the keys, the other raised in
denial, gibberish glowing on the monitor behind it.
Writes a 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS

# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), col)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        steps = max(1, int((y1 - y0) * SS))
        for i in range(steps + 1):
            t = i / steps
            col = tuple(int(top[c] + (bot[c] - top[c]) * t) for c in range(3))
            self._span(int(y0 * SS) + i, int(x0 * SS), int(x1 * SS), col)

    def ellipse(self, cx, cy, rx, ry, col):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for y in range(y0, y1 + 1):
            dy = (y / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._span(y, int((cx - dx) * SS), int((cx + dx) * SS), col)

    def blend_ellipse(self, cx, cy, rx, ry, col, alpha):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        ia = 1.0 - alpha
        for y in range(y0, y1 + 1):
            if y < 0 or y >= SH:
                continue
            dy = (y / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            xa, xb = max(0, int((cx - dx) * SS)), min(SW - 1, int((cx + dx) * SS))
            base = y * SW * 3
            for x in range(xa, xb + 1):
                i = base + x * 3
                self.px[i] = int(self.px[i] * ia + col[0] * alpha)
                self.px[i + 1] = int(self.px[i + 1] * ia + col[1] * alpha)
                self.px[i + 2] = int(self.px[i + 2] * ia + col[2] * alpha)

    def polygon(self, pts, col):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for y in range(y0, y1 + 1):
            fy = y / SS
            xs = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if (ay <= fy < by) or (by <= fy < ay):
                    xs.append(ax + (fy - ay) / (by - ay) * (bx - ax))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(xs[i] * SS), int(xs[i + 1] * SS), col)

    def rrect(self, x0, y0, x1, y1, r, col):
        self.rect(x0 + r, y0, x1 - r, y1, col)
        self.rect(x0, y0 + r, x1, y1 - r, col)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, col)

    def line(self, x0, y0, x1, y1, width, col):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist * SS / max(1.0, width * SS * 0.35)))
        r = width / 2
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, r, col)

    def polyline(self, pts, width, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, col)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, tilt=0.0):
        steps = 90
        prev = None
        ct, st = math.cos(tilt), math.sin(tilt)
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            p = (cx + ex * ct - ey * st, cy + ex * st + ey * ct)
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, col)
            prev = p

    def downsample(self):
        out = bytearray(W * H * 3)
        src, srow = self.px, SW * 3
        for y in range(H):
            r0 = (2 * y) * srow
            r1 = r0 + srow
            o = y * W * 3
            for x in range(W):
                i0 = r0 + 6 * x
                i1 = r1 + 6 * x
                j = o + 3 * x
                out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
                out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
        return bytes(out)


def save_png(path, raw):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    scan = b"".join(b"\x00" + raw[y * W * 3:(y + 1) * W * 3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(scan, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ------------------------------------------------------------------- font
FONT = {
    'A': ".###./#...#/#####/#...#/#...#/#...#/#...#",
    'B': "####./#...#/####./#...#/#...#/#...#/####.",
    'C': ".####/#..../#..../#..../#..../#..../.####",
    'D': "####./#...#/#...#/#...#/#...#/#...#/####.",
    'E': "#####/#..../#..../####./#..../#..../#####",
    'F': "#####/#..../#..../####./#..../#..../#....",
    'G': ".####/#..../#..../#.###/#...#/#...#/.###.",
    'H': "#...#/#...#/#####/#...#/#...#/#...#/#...#",
    'I': ".###./..#../..#../..#../..#../..#../.###.",
    'J': "..###/...#./...#./...#./...#./#..#./.##..",
    'K': "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    'L': "#..../#..../#..../#..../#..../#..../#####",
    'M': "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    'N': "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    'O': ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    'P': "####./#...#/#...#/####./#..../#..../#....",
    'Q': ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    'R': "####./#...#/#...#/####./#.#../#..#./#...#",
    'S': ".####/#..../#..../.###./....#/....#/####.",
    'T': "#####/..#../..#../..#../..#../..#../..#..",
    'U': "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    'V': "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    'W': "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    'X': "#...#/.#.#./..#../..#../..#../.#.#./#...#",
    'Y': "#...#/#...#/.#.#./..#../..#../..#../..#..",
    'Z': "#####/....#/...#./..#../.#.../#..../#####",
    ';': "...../..#../..#../...../..#../..#../.#...",
    ',': "...../...../...../...../..#../..#../.#...",
    '.': "...../...../...../...../...../.##../.##..",
    "'": "..#../..#../.#.../...../...../...../.....",
    '!': "..#../..#../..#../..#../..#../...../..#..",
    '?': ".###./#...#/....#/...#./..#../...../..#..",
    '[': "..###/..#../..#../..#../..#../..#../..###",
    ']': ".###./..#../..#../..#../..#../..#../.###.",
    ' ': "...../...../...../...../...../...../.....",
}


def text(cv, s, x, y, scale, col, bold=False):
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' ']).split('/')
        for row, line in enumerate(glyph):
            for c, bit in enumerate(line):
                if bit == '#':
                    cv.rect(cx + c * scale, y + row * scale,
                            cx + (c + 1) * scale - 1, y + (row + 1) * scale - 1, col)
                    if bold:
                        cv.rect(cx + c * scale + scale * 0.45, y + row * scale,
                                cx + (c + 1) * scale - 1 + scale * 0.45,
                                y + (row + 1) * scale - 1, col)
        cx += 6 * scale
    return cx - x


def text_w(s, scale):
    return len(s) * 6 * scale - scale


# ---------------------------------------------------------------- palette
INK = (43, 30, 32)
NAVY_T, NAVY_B = (28, 42, 78), (10, 14, 34)
SCREEN_T, SCREEN_B = (232, 250, 255), (168, 224, 248)
SCREEN_INK = (24, 58, 92)
ORANGE = (246, 154, 62)
ORANGE_D = (214, 110, 38)
ORANGE_L = (255, 186, 96)
CREAM = (255, 240, 214)
PINK = (248, 150, 160)
PINK_D = (226, 102, 124)
GREEN = (64, 176, 96)
YELLOW = (255, 210, 63)
WHITE = (255, 255, 255)
KEY = (233, 237, 245)
KEY_D = (196, 204, 220)
BOARD = (38, 46, 68)
BOARD_L = (58, 70, 98)


def draw():
    cv = Canvas()

    # ---- room / wall
    cv.vgrad(0, 0, 1024, 1024, NAVY_T, NAVY_B)
    for i in range(46):                      # faint wall stars / dust
        x = (i * 173 + 61) % 1000 + 12
        y = (i * 97 + 23) % 640 + 14
        cv.ellipse(x, y, 3, 3, (70, 92, 140))

    # ---- monitor
    cv.rrect(62, 40, 962, 462, 26, (16, 20, 32))
    cv.rrect(70, 48, 954, 454, 22, (34, 44, 66))
    cv.vgrad(96, 74, 928, 404, SCREEN_T, SCREEN_B)
    cv.rect(96, 74, 928, 116, (140, 208, 240))
    for i, c in enumerate(((240, 96, 96), (250, 200, 80), (110, 210, 130))):
        cv.ellipse(126 + i * 34, 95, 10, 10, c)
    cv.rect(470, 460, 554, 512, (24, 30, 46))          # stand neck
    cv.rrect(392, 500, 632, 528, 12, (24, 30, 46))

    # gibberish the cat just typed
    lines = ["ASDFGHJKL;;;", "QWERTYUIOP[]", "ZXCVBNM,,,,,", ";;;;;;;;;;;;"]
    for i, s in enumerate(lines):
        text(cv, s, 126, 138 + i * 58, 5, SCREEN_INK, bold=True)
    # spell-check squiggle under line two
    pts = [(126 + i * 16, 240 + (7 if i % 2 else -7)) for i in range(20)]
    cv.polyline(pts, 5, (232, 70, 80))
    cv.rect(126, 372, 152, 398, SCREEN_INK)            # cursor block
    # more gibberish spilling down the right of the screen
    text(cv, "ASDF;;;", 726, 246, 5, SCREEN_INK, bold=True)
    text(cv, ";;;;;;", 726, 304, 5, SCREEN_INK, bold=True)
    cv.rect(726, 362, 752, 388, SCREEN_INK)

    # ---- desk
    cv.vgrad(0, 700, 1024, 1024, (74, 52, 66), (40, 28, 44))
    cv.rect(0, 700, 1024, 712, (104, 76, 92))

    # ---- keyboard (perspective trapezoid)
    top_y, bot_y = 728, 992
    def board_x(y):
        t = (y - top_y) / (bot_y - top_y)
        return 148 - 122 * t, 876 + 122 * t
    lx, rx = board_x(top_y)
    bx0, bx1 = board_x(bot_y)
    cv.polygon([(lx, top_y + 18), (rx, top_y + 18), (bx1, bot_y + 14),
                (bx0, bot_y + 14)], (18, 22, 38))
    cv.polygon([(lx, top_y), (rx, top_y), (bx1, bot_y), (bx0, bot_y)], BOARD)
    cv.polygon([(lx + 14, top_y + 10), (rx - 14, top_y + 10),
                (bx1 - 16, bot_y - 12), (bx0 + 16, bot_y - 12)], BOARD_L)

    rows = [("QWERTYUIOP", 742, 792), ("ASDFGHJKL;", 800, 852),
            ("ZXCVBNM,.;", 860, 914)]
    for letters, y0, y1 in rows:
        left, right = board_x((y0 + y1) / 2)
        left += 34
        right -= 34
        kw = (right - left) / len(letters)
        for i, ch in enumerate(letters):
            kx0, kx1 = left + i * kw + 5, left + (i + 1) * kw - 5
            cv.polygon([(kx0, y0 + 6), (kx1, y0 + 6), (kx1 + 4, y1),
                        (kx0 - 4, y1)], KEY_D)
            cv.polygon([(kx0, y0), (kx1, y0), (kx1, y1 - 7), (kx0, y1 - 7)], KEY)
            text(cv, ch, (kx0 + kx1) / 2 - 7, y0 + 12, 2.6, (90, 100, 122), bold=True)
    # bottom row + spacebar
    for kx0, kx1 in ((70, 190), (200, 300), (724, 824), (834, 954)):
        cv.polygon([(kx0, 928), (kx1, 928), (kx1 + 5, 976), (kx0 - 5, 976)], KEY_D)
        cv.polygon([(kx0, 922), (kx1, 922), (kx1, 969), (kx0, 969)], KEY)
    cv.polygon([(318, 928), (706, 928), (712, 976), (312, 976)], KEY_D)
    cv.polygon([(318, 922), (706, 922), (706, 969), (318, 969)], (245, 248, 252))

    # ---- tail curling round to press the spacebar (extra gag)
    tail = [(700, 800), (820, 826), (884, 884), (856, 940), (772, 952)]
    cv.polyline(tail, 52, INK)
    cv.polyline(tail, 40, ORANGE)
    for p in ((846, 852), (880, 900), (832, 942)):
        cv.line(p[0] - 16, p[1] - 12, p[0] + 16, p[1] + 12, 11, ORANGE_D)
    cv.ellipse(766, 952, 34, 24, CREAM)                # tail tip on spacebar

    # ---- cat body sitting among the keys
    cv.blend_ellipse(512, 884, 330, 66, (8, 8, 20), 0.35)
    cv.ellipse(512, 782, 276, 202, INK)
    cv.ellipse(512, 776, 262, 190, ORANGE)
    cv.ellipse(512, 832, 148, 122, CREAM)              # belly
    for sx in (-196, 196):                             # body stripes
        for i in range(3):
            cv.arc(512 + sx, 700 + i * 52, 62, 34, -0.4, 2.2, 13, ORANGE_D)

    # ---- ears
    for sgn in (-1, 1):
        ear = [(512 + sgn * 238, 392), (512 + sgn * 176, 138),
               (512 + sgn * 44, 302)]
        cv.polygon(ear, INK)
        inner = [(512 + sgn * 206, 366), (512 + sgn * 168, 196),
                 (512 + sgn * 84, 306)]
        cv.polygon(inner, ORANGE)
        inner2 = [(512 + sgn * 186, 348), (512 + sgn * 164, 232),
                  (512 + sgn * 112, 308)]
        cv.polygon(inner2, PINK)

    # ---- head (the big close-up)
    cv.ellipse(512, 522, 292, 244, INK)
    cv.ellipse(512, 516, 278, 231, ORANGE)
    cv.blend_ellipse(512, 340, 210, 48, (190, 235, 255), 0.16)  # screen glow
    # forehead tabby stripes
    for dx, ln in ((-108, 62), (-36, 84), (36, 84), (108, 62)):
        cv.line(512 + dx, 300, 512 + dx * 0.82, 300 + ln, 17, ORANGE_D)
    for sgn in (-1, 1):                                # cheek stripes
        for i in range(3):
            cv.line(512 + sgn * 262, 540 + i * 44,
                    512 + sgn * 196, 528 + i * 44, 13, ORANGE_D)
    cv.ellipse(512, 642, 164, 104, CREAM)              # muzzle
    cv.blend_ellipse(316, 618, 52, 30, PINK, 0.55)     # blush
    cv.blend_ellipse(708, 618, 52, 30, PINK, 0.55)

    # raised worried brows, inner ends up = innocent denial
    for sgn in (-1, 1):
        brow = [(512 + sgn * (196 - i * 16),
                 414 - 34 * math.sin(i / 9 * math.pi * 0.62) - i * 1.6)
                for i in range(10)]
        cv.polyline(brow, 15, INK)

    # huge caught-in-the-act eyes, pupils up at the viewer
    for cx in (404, 620):
        cv.ellipse(cx, 512, 80, 94, INK)
        cv.ellipse(cx, 510, 72, 87, WHITE)
        cv.ellipse(cx - 6, 492, 44, 56, GREEN)
        cv.ellipse(cx - 6, 490, 25, 40, (18, 20, 26))
        cv.ellipse(cx - 22, 462, 15, 19, WHITE)
        cv.ellipse(cx + 14, 522, 8, 10, WHITE)
        cv.arc(cx, 512, 78, 92, math.pi * 1.12, math.pi * 1.88, 13, INK)

    # nose + small wobbly "who, me?" mouth
    cv.polygon([(484, 606), (540, 606), (512, 640)], INK)
    cv.polygon([(490, 610), (534, 610), (512, 634)], PINK_D)
    cv.arc(486, 640, 28, 24, 0.15, math.pi * 0.92, 9, INK)
    cv.arc(538, 640, 28, 24, math.pi * 0.08, math.pi * 0.85, 9, INK)
    cv.ellipse(512, 682, 17, 13, INK)                  # tiny open o
    cv.ellipse(512, 684, 10, 7, (120, 44, 56))

    # whiskers
    for sgn in (-1, 1):
        for i, dy in enumerate((-26, 2, 30)):
            cv.line(512 + sgn * 96, 632 + dy,
                    512 + sgn * 300, 606 + dy * 2.1, 6, (255, 248, 232))

    # crooked halo — butter wouldn't melt
    cv.arc(512, 196, 158, 40, 0, math.pi * 2, 17, (196, 140, 20), tilt=-0.13)
    cv.arc(512, 196, 158, 40, 0, math.pi * 2, 11, YELLOW, tilt=-0.13)

    # sweat drops
    for cx, cy, s in ((842, 452, 1.0), (182, 478, 0.7)):
        cv.polygon([(cx, cy - 44 * s), (cx - 24 * s, cy + 16 * s),
                    (cx + 24 * s, cy + 16 * s)], (110, 200, 250))
        cv.ellipse(cx, cy + 16 * s, 25 * s, 25 * s, (110, 200, 250))
        cv.ellipse(cx - 8 * s, cy + 8 * s, 7 * s, 11 * s, WHITE)

    # caught! burst ticks
    for ang in (2.55, 2.95, 0.2, 0.62):
        x0 = 512 + 330 * math.cos(ang)
        y0 = 470 + 280 * math.sin(ang)
        x1 = 512 + 384 * math.cos(ang)
        y1 = 470 + 326 * math.sin(ang)
        cv.line(x0, y0, x1, y1, 13, YELLOW)

    # ---- planted paw, still on the keys (viewer left)
    cv.blend_ellipse(292, 884, 118, 34, (232, 70, 80), 0.55)   # pressed glow
    cv.polygon([(222, 852), (362, 852), (368, 900), (216, 900)], (232, 70, 80))
    cv.polygon([(222, 844), (362, 844), (362, 892), (222, 892)],
               (255, 120, 110))
    text(cv, "?", 278, 852, 4.4, WHITE, bold=True)
    cv.line(392, 800, 306, 842, 86, INK)               # arm
    cv.line(392, 800, 306, 842, 70, ORANGE)
    cv.ellipse(292, 856, 104, 62, INK)
    cv.ellipse(292, 850, 94, 54, ORANGE_L)
    for dx in (-52, 0, 52):                            # toes
        cv.arc(292 + dx, 862, 27, 34, math.pi * 0.95, math.pi * 2.0, 8, INK)
    for dx in (-52, 0, 52):
        cv.ellipse(292 + dx, 888, 13, 9, PINK)

    # popped-off keycap flying from the crime scene
    cap = [(150, 668), (222, 640), (244, 706), (172, 736)]
    cv.polygon([(x, y + 8) for x, y in cap], KEY_D)
    cv.polygon(cap, KEY)
    text(cv, "!", 188, 662, 4, (232, 70, 80), bold=True)
    for i in range(3):
        cv.line(120 - i * 6, 640 + i * 34, 82 - i * 6, 626 + i * 34, 8, YELLOW)

    # ---- raised paw: "wasn't me" (viewer right)
    cv.line(660, 792, 822, 648, 86, INK)
    cv.line(660, 792, 822, 648, 70, ORANGE)
    cv.ellipse(846, 596, 76, 92, INK)
    cv.ellipse(846, 592, 66, 82, ORANGE_L)
    for dx, dy in ((-44, -66), (0, -82), (44, -66)):   # toe beans
        cv.ellipse(846 + dx, 592 + dy, 17, 22, PINK_D)
    cv.ellipse(846, 616, 34, 30, PINK_D)               # main pad
    cv.arc(846, 596, 74, 90, math.pi * 1.05, math.pi * 1.95, 9, INK)

    # ---- speech bubble
    cv.polygon([(742, 176), (806, 176), (716, 292)], INK)
    cv.polygon([(748, 168), (798, 168), (724, 272)], WHITE)
    cv.rrect(676, 52, 992, 182, 34, INK)
    cv.rrect(684, 60, 984, 174, 28, WHITE)
    s = "WASN'T ME."
    text(cv, s, 834 - text_w(s, 4.5) / 2, 100, 4.5, INK, bold=True)

    return cv


def main():
    cv = draw()
    raw = cv.downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        save_png("/output/entry.png", raw)
    except OSError:
        os.makedirs("output", exist_ok=True)
        save_png(os.path.join("output", "entry.png"), raw)


if __name__ == "__main__":
    main()
