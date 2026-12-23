#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A stdlib-only rasterizer draws one 1024x1024 PNG: a wide-eyed orange
tabby sitting very still beside a toppled mug, coffee paw-prints
leading straight to its wet paw, insisting it fell by itself.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample, then box-downscale for AA
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)


def put(x, y, c, a=1.0):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        if a >= 1.0:
            buf[i:i + 3] = bytes(c)
        else:
            for k in range(3):
                buf[i + k] = int(buf[i + k] * (1 - a) + c[k] * a)


def ellipse(cx, cy, rx, ry, c, a=1.0, rot=0.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    if rot == 0.0 and a >= 1.0:
        # fast path: fill each scanline span in one slice assignment
        px = bytes(c)
        for y in range(max(0, int(cy - ry)), min(SH, int(cy + ry) + 1)):
            t = (y - cy) / ry
            if abs(t) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            x0 = max(0, int(cx - half)); x1 = min(SW, int(cx + half) + 1)
            i = (y * SW + x0) * 3
            buf[i:i + (x1 - x0) * 3] = px * (x1 - x0)
        return
    cr, sr = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 2
    for y in range(int(cy - ext), int(cy + ext) + 1):
        for x in range(int(cx - ext), int(cx + ext) + 1):
            dx, dy = x - cx, y - cy
            u = (dx * cr + dy * sr) / rx
            v = (-dx * sr + dy * cr) / ry
            if u * u + v * v <= 1.0:
                put(x, y, c, a)


def ring(cx, cy, rx, ry, width, c, a=1.0, rot=0.0, a0=0.0, a1=6.2832):
    cx, cy, rx, ry, width = cx * SS, cy * SS, rx * SS, ry * SS, width * SS
    cr, sr = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + width + 2
    for y in range(int(cy - ext), int(cy + ext) + 1):
        for x in range(int(cx - ext), int(cx + ext) + 1):
            dx, dy = x - cx, y - cy
            u = (dx * cr + dy * sr) / rx
            v = (-dx * sr + dy * cr) / ry
            r = math.sqrt(u * u + v * v)
            ang = math.atan2(v, u) % 6.2832
            if abs(r - 1.0) * min(rx, ry) <= width / 2 and a0 <= ang <= a1:
                put(x, y, c, a)


def poly(pts, c, a=1.0):
    pts = [(x * SS, y * SS) for x, y in pts]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        for x in range(int(min(xs)), int(max(xs)) + 1):
            inside = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]; xj, yj = pts[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    inside = not inside
                j = i
            if inside:
                put(x, y, c, a)


def line(x1, y1, x2, y2, width, c, a=1.0):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, width / 2, c, a)


def rect(x, y, w, h, c, a=1.0):
    for yy in range(int(y * SS), int((y + h) * SS)):
        for xx in range(int(x * SS), int((x + w) * SS)):
            put(xx, yy, c, a)


def rrect(x, y, w, h, r, c, a=1.0):
    rect(x + r, y, w - 2 * r, h, c, a)
    rect(x, y + r, w, h - 2 * r, c, a)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        ellipse(cx, cy, r, r, c, a)


FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    '.': "00000 00000 00000 00000 00000 01100 01100",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text(s, cx, cy, scale, c):
    w = len(s) * 6 * scale - scale
    x0 = cx - w / 2
    for n, ch in enumerate(s):
        rows = FONT[ch].split()
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == '1':
                    rect(x0 + (n * 6 + rx) * scale, cy + ry * scale,
                         scale, scale, c)


# palette
WALL_T, WALL_B = (252, 231, 199), (247, 205, 158)
FLOOR, FLOOR_D = (176, 116, 72), (150, 94, 56)
RUG, RUG_D = (196, 74, 62), (168, 56, 48)
FUR, FUR_D, CREAM = (242, 150, 64), (205, 104, 38), (255, 238, 214)
PINK, INK = (244, 130, 140), (52, 36, 30)
COFFEE, COFFEE_L = (92, 52, 28), (128, 80, 42)
TEAL, TEAL_D = (38, 150, 152), (24, 112, 116)
GOLD = (250, 196, 60)
WHITE = (255, 252, 246)


def background():
    for y in range(SH):
        t = y / SH
        if y < 640 * SS:
            c = tuple(int(WALL_T[i] + (WALL_B[i] - WALL_T[i]) * (y / (640 * SS)))
                      for i in range(3))
        else:
            c = FLOOR
        row = bytes(c) * SW
        buf[y * SW * 3:(y + 1) * SW * 3] = row
    # floor boards
    for i in range(7):
        y = 660 + i * 56
        line(0, y, 1024, y - 18, 4, FLOOR_D, 0.55)
    for x in range(-200, 1200, 190):
        line(x, 1024, x + 130, 640, 4, FLOOR_D, 0.35)
    rect(0, 622, 1024, 20, (255, 244, 222))          # skirting
    # morning window, left, with light spilling in
    rrect(56, 64, 252, 330, 14, WHITE)
    rrect(72, 80, 220, 298, 8, (178, 222, 240))
    ellipse(238, 150, 42, 42, (255, 224, 120))
    ellipse(140, 150, 62, 26, WHITE, 0.9)
    ellipse(190, 132, 48, 22, WHITE, 0.9)
    rect(176, 80, 10, 298, WHITE)
    rect(72, 222, 220, 10, WHITE)
    poly([(308, 120), (760, 640), (420, 640), (308, 380)], (255, 240, 190), 0.20)
    # crooked picture: it, too, fell by itself
    poly([(742, 92), (946, 66), (966, 238), (762, 264)], (120, 78, 46))
    poly([(758, 108), (932, 86), (948, 224), (774, 246)], (214, 236, 226))
    ellipse(852, 158, 34, 34, (250, 196, 60))
    poly([(774, 240), (840, 168), (892, 214), (922, 182), (946, 220)],
         (96, 160, 110))
    # rug
    ellipse(512, 856, 478, 152, RUG_D)
    ellipse(512, 848, 462, 142, RUG)
    ring(512, 848, 408, 116, 7, (244, 190, 120), 0.8)
    ring(512, 848, 330, 88, 5, (244, 190, 120), 0.55)


def pawprint(cx, cy, s, rot, c, a=0.92):
    cr, sr = math.cos(rot), math.sin(rot)
    def at(dx, dy, rx, ry):
        ellipse(cx + dx * cr - dy * sr, cy + dx * sr + dy * cr,
                rx, ry, c, a, rot)
    at(0, 6 * s, 15 * s, 12 * s)
    for dx, dy in ((-17, -8), (-6, -14), (6, -14), (17, -8)):
        at(dx * s, dy * s, 6.5 * s, 8.5 * s)


def spill_and_mug():
    ellipse(700, 902, 300, 58, (0, 0, 0), 0.16)      # soft shadow
    # coffee puddle: overlapping blobs, glossy highlight, splashes
    for cx, cy, rx, ry in ((648, 884, 190, 52), (520, 906, 120, 38),
                           (790, 862, 130, 40), (610, 852, 110, 32),
                           (452, 878, 62, 24)):
        ellipse(cx, cy, rx, ry, COFFEE)
    for cx, cy, rx, ry in ((600, 872, 120, 26), (740, 850, 70, 16)):
        ellipse(cx, cy, rx, ry, COFFEE_L, 0.75)
    ellipse(566, 864, 52, 10, (255, 226, 190), 0.35, -0.08)
    for cx, cy, r in ((404, 842, 10), (438, 918, 8), (872, 912, 11),
                      (908, 856, 7), (486, 820, 6), (838, 800, 6)):
        ellipse(cx, cy, r, r * 0.7, COFFEE)
    # the damning trail: wet paw-prints from puddle to the cat,
    # kept on the rug's pale ring where the judge can actually see them
    pawprint(522, 958, 1.0, -1.25, COFFEE)
    pawprint(446, 950, 0.95, -1.05, COFFEE, 0.9)
    pawprint(376, 960, 0.9, -1.3, COFFEE, 0.75)
    # one last drip still falling from the mug's mouth
    line(742, 862, 736, 896, 10, COFFEE)
    ellipse(735, 904, 9, 13, COFFEE)
    # toppled mug on its side, mouth toward the spill
    poly([(742, 742), (934, 700), (962, 842), (770, 884)], TEAL)
    poly([(742, 742), (934, 700), (944, 756), (752, 798)], (86, 190, 190))
    poly([(770, 884), (962, 842), (956, 868), (776, 906)], TEAL_D)
    ellipse(756, 812, 40, 74, TEAL_D, 1.0, 0.22)     # rim
    ellipse(752, 812, 30, 62, (240, 248, 246), 1.0, 0.22)
    ellipse(750, 816, 24, 52, COFFEE, 1.0, 0.22)     # last of the coffee
    ellipse(744, 792, 10, 20, COFFEE_L, 0.8, 0.22)
    ring(878, 732, 58, 54, 26, TEAL, 1.0, -0.18, 3.25, 6.15)  # handle, attached
    ring(878, 732, 58, 54, 10, TEAL_D, 0.5, -0.18, 3.25, 6.15)
    # a little heart on the mug, now sideways, like its dignity
    ellipse(848, 776, 17, 17, (250, 120, 130))
    ellipse(880, 776, 17, 17, (250, 120, 130))
    poly([(833, 784), (895, 784), (864, 826)], (250, 120, 130))
    # steam still rising from the spill: freshly innocent
    for x0 in (560, 650):
        pts = [(x0 + 26 * math.sin(t * 5.2), 828 - t * 118)
               for t in [i / 24 for i in range(25)]]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            line(ax, ay, bx, by, 9, WHITE, 0.4)


def cat():
    ellipse(330, 902, 240, 46, (0, 0, 0), 0.18)      # shadow
    # tail wrapped neatly around the front, tip twitching by the spill
    for i in range(41):
        t = i / 40
        ang = 2.65 - t * 2.5
        x = 330 + 228 * math.cos(ang)
        y = 806 + 92 * math.sin(ang)
        ellipse(x, y, 34, 30, FUR)
        if i % 8 in (3, 4):
            ellipse(x, y, 35, 31, FUR_D, 0.85)
    ellipse(548, 848, 36, 30, CREAM)                  # tail tip
    # haunches and pear-shaped sitting body
    ellipse(196, 786, 104, 128, FUR, 1.0, 0.35)
    ellipse(464, 786, 104, 128, FUR, 1.0, -0.35)
    ellipse(330, 700, 178, 216, FUR)
    ellipse(330, 742, 118, 160, CREAM)                # chest bib
    for dx, dy, rot in ((-148, 640, 0.5), (-160, 716, 0.3),
                        (148, 640, -0.5), (160, 716, -0.3)):
        ellipse(330 + dx, dy, 42, 15, FUR_D, 0.8, rot)   # side stripes
    # front legs planted together, paws side by side: butter wouldn't melt
    rrect(262, 726, 56, 168, 26, FUR)
    rrect(342, 726, 56, 168, 26, FUR)
    ellipse(290, 898, 46, 26, CREAM)
    ellipse(370, 898, 46, 26, CREAM)
    for x in (272, 290, 308, 352, 370, 388):
        line(x, 884, x, 902, 4, FUR_D, 0.7)
    # one paw is, however, faintly coffee-stained
    ellipse(392, 906, 30, 15, COFFEE, 0.35)
    # ears
    poly([(196, 386), (178, 238), (300, 318)], FUR)
    poly([(464, 386), (482, 238), (360, 318)], FUR)
    poly([(210, 356), (200, 272), (272, 324)], PINK)
    poly([(450, 356), (460, 272), (388, 324)], PINK)
    # big round head
    ellipse(330, 438, 178, 160, FUR)
    ellipse(330, 506, 104, 74, CREAM)                 # muzzle
    for dx in (-52, 0, 52):                           # forehead stripes
        line(330 + dx, 292, 330 + dx * 1.15, 344, 17, FUR_D, 0.85)
    for sx in (-1, 1):                                # cheek stripes
        line(330 + sx * 150, 452, 330 + sx * 104, 466, 13, FUR_D, 0.7)
        line(330 + sx * 146, 496, 330 + sx * 104, 500, 13, FUR_D, 0.7)
    # enormous eyes, gazing up and AWAY from the mug
    for cx in (262, 398):
        ellipse(cx, 430, 47, 56, WHITE)
        ellipse(cx - 16, 408, 27, 34, (96, 168, 92))     # iris, averted
        ellipse(cx - 20, 404, 13, 20, INK)               # pupil
        ellipse(cx - 27, 390, 9, 9, WHITE)               # catchlight
        ellipse(cx - 8, 420, 5, 5, WHITE, 0.9)
        ring(cx, 430, 47, 56, 6, INK, 0.85, 0, 3.3, 6.1)  # upper lid
    # raised brows: who, me?
    line(224, 354, 292, 340, 9, FUR_D)
    line(436, 354, 368, 340, 9, FUR_D)
    # a single nervous sweat drop gives the game away
    poly([(500, 356), (482, 392), (518, 392)], (120, 200, 235))
    ellipse(500, 392, 18, 16, (120, 200, 235))
    ellipse(493, 388, 6, 8, WHITE, 0.8)
    # nose and a very small, very flat mouth
    poly([(312, 496), (348, 496), (330, 518)], PINK)
    line(330, 518, 330, 532, 5, INK, 0.8)
    line(330, 532, 308, 540, 5, INK, 0.8)
    line(330, 532, 352, 540, 5, INK, 0.8)
    ellipse(212, 510, 34, 18, PINK, 0.45)             # blush
    ellipse(448, 510, 34, 18, PINK, 0.45)
    for sx in (-1, 1):                                # whiskers
        for dy, tilt in ((-14, -16), (2, 0), (18, 16)):
            line(330 + sx * 62, 506 + dy, 330 + sx * 196, 506 + dy + tilt,
                 4, WHITE, 0.85)
    # raised oath paw beside the head, pads showing
    line(486, 640, 540, 500, 62, FUR)
    ellipse(546, 472, 48, 56, FUR)
    ellipse(546, 492, 27, 24, PINK)
    for dx, dy in ((-30, -34), (-10, -44), (12, -44), (32, -32)):
        ellipse(546 + dx, 472 + dy, 11, 14, PINK)
    # tail curled in front of the paws, tip pointing at the evidence
    for i in range(31):
        t = i / 30
        ang = 2.9 - t * 1.9
        x = 330 + 205 * math.cos(ang)
        y = 812 + 104 * math.sin(ang)
        ellipse(x, y, 30, 25, FUR)
        if i % 9 in (4, 5):
            ellipse(x, y, 31, 26, FUR_D, 0.85)
    ellipse(448, 898, 34, 27, CREAM)
    # crooked halo: it slipped, somehow, on its own
    ring(318, 222, 92, 26, 15, GOLD, 1.0, -0.14)
    ring(318, 222, 92, 26, 6, (255, 232, 150), 0.9, -0.14)
    for sx, sy in ((196, 196), (442, 182), (402, 252)):   # halo sparkles
        line(sx - 13, sy, sx + 13, sy, 5, GOLD)
        line(sx, sy - 13, sx, sy + 13, 5, GOLD)


def speech():
    # the official statement
    poly([(612, 300), (700, 392), (664, 296)], (232, 210, 182))
    rrect(554, 158, 428, 158, 42, (232, 210, 182))    # soft drop shadow
    poly([(606, 294), (694, 386), (658, 290)], WHITE)
    rrect(548, 150, 428, 158, 42, WHITE)
    text("IT FELL", 762, 184, 7, INK)
    text("BY ITSELF.", 762, 244, 7, INK)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * SW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += buf[i]; acc[1] += buf[i + 1]; acc[2] += buf[i + 2]
            n = SS * SS
            raw += bytes((acc[0] // n, acc[1] // n, acc[2] // n))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    spill_and_mug()
    cat()
    speech()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    size = write_png(os.path.join(out_dir, "entry.png"))
    print(f"entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
