#!/usr/bin/env python3
"""Noodle Orbit Corgi: a cheerful corgi astronaut slurping weightless ramen.

Pure standard-library Python. Every shape below is drawn by hand-written
raster code (scanline ellipses/polygons, capsule strokes, alpha blending)
at 2x supersampling, then box-downsampled to a 1024x1024 PNG encoded
with zlib/struct. No image libraries, no downloaded art, deterministic.
"""
import math
import os
import struct
import sys
import zlib

SS = 2                 # supersampling factor
W = 1024 * SS          # internal canvas width
H = 1024 * SS          # internal canvas height
buf = bytearray(W * H * 3)
CLIP = None            # optional (cx, cy, r) circular clip, in canvas px


def S(v):
    """Scale a design coordinate (1024 space) to canvas pixels."""
    return v * SS


def blend(x, y, rgb, a=1.0):
    if x < 0 or y < 0 or x >= W or y >= H:
        return
    if CLIP is not None:
        dx = x - CLIP[0]
        dy = y - CLIP[1]
        if dx * dx + dy * dy > CLIP[2] * CLIP[2]:
            return
    i = (y * W + x) * 3
    if a >= 0.999:
        buf[i] = rgb[0]
        buf[i + 1] = rgb[1]
        buf[i + 2] = rgb[2]
    else:
        ia = 1.0 - a
        buf[i] = int(buf[i] * ia + rgb[0] * a)
        buf[i + 1] = int(buf[i + 1] * ia + rgb[1] * a)
        buf[i + 2] = int(buf[i + 2] * ia + rgb[2] * a)


def mix(c1, c2, t):
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))


def shade(c, f):
    return (min(255, int(c[0] * f)), min(255, int(c[1] * f)),
            min(255, int(c[2] * f)))


def rect(x, y, w, h, rgb, a=1.0):
    x0, y0 = int(S(x)), int(S(y))
    x1, y1 = int(S(x + w)), int(S(y + h))
    if a >= 0.999 and CLIP is None:
        row = bytes(rgb) * max(0, x1 - x0)
        for yy in range(max(0, y0), min(H, y1)):
            i = (yy * W + x0) * 3
            buf[i:i + len(row)] = row
        return
    for yy in range(y0, y1):
        for xx in range(x0, x1):
            blend(xx, yy, rgb, a)


def hspan(yy, x0, x1, rgb, a=1.0):
    """Fill one horizontal span, honouring the circular clip."""
    if yy < 0 or yy >= H:
        return
    if CLIP is not None:
        dy = yy - CLIP[1]
        rem = CLIP[2] * CLIP[2] - dy * dy
        if rem < 0:
            return
        half = int(math.sqrt(rem))
        x0 = max(x0, CLIP[0] - half)
        x1 = min(x1, CLIP[0] + half)
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (yy * W + x0) * 3
    n = x1 - x0 + 1
    if a >= 0.999:
        buf[i:i + 3 * n] = bytes(rgb) * n
    else:
        ia = 1.0 - a
        r, g, b = rgb[0] * a, rgb[1] * a, rgb[2] * a
        for j in range(i, i + 3 * n, 3):
            buf[j] = int(buf[j] * ia + r)
            buf[j + 1] = int(buf[j + 1] * ia + g)
            buf[j + 2] = int(buf[j + 2] * ia + b)


def vgrad(x, y, w, h, top, bottom):
    """Vertical gradient rectangle, one solid row at a time."""
    x0, x1 = int(S(x)), int(S(x + w))
    y0, y1 = int(S(y)), int(S(y + h))
    span = max(1, y1 - y0)
    for yy in range(max(0, y0), min(H, y1)):
        hspan(yy, x0, x1 - 1, mix(top, bottom, (yy - y0) / span))


def ellipse(cx, cy, rx, ry, rgb, a=1.0, rot=0.0):
    """Filled ellipse, optionally rotated (radians)."""
    ccx, ccy, rrx, rry = S(cx), S(cy), S(rx), S(ry)
    if rot == 0.0:
        # fast scanline spans
        for yy in range(int(ccy - rry), int(ccy + rry) + 1):
            dy = (yy - ccy) / rry
            rem = 1.0 - dy * dy
            if rem < 0:
                continue
            half = int(rrx * math.sqrt(rem))
            hspan(yy, int(ccx) - half, int(ccx) + half, rgb, a)
        return
    ext = max(rrx, rry) + 2
    cs, sn = math.cos(rot), math.sin(rot)
    for yy in range(int(ccy - ext), int(ccy + ext) + 1):
        # solve the rotated-ellipse quadratic for this row's x-interval
        dy = yy - ccy
        qa = (cs / rrx) ** 2 + (sn / rry) ** 2
        qb = 2 * dy * cs * sn * (1 / rrx ** 2 - 1 / rry ** 2)
        qc = dy * dy * ((sn / rrx) ** 2 + (cs / rry) ** 2) - 1.0
        disc = qb * qb - 4 * qa * qc
        if disc < 0:
            continue
        root = math.sqrt(disc)
        x_lo = int(ccx + (-qb - root) / (2 * qa))
        x_hi = int(ccx + (-qb + root) / (2 * qa))
        hspan(yy, x_lo, x_hi, rgb, a)


def circle(cx, cy, r, rgb, a=1.0):
    ellipse(cx, cy, r, r, rgb, a)


def ring(cx, cy, r, thick, rgb, a=1.0, a0=0.0, a1=math.tau):
    """Circular ring / arc stroke."""
    ccx, ccy, rr, tt = S(cx), S(cy), S(r), S(thick) / 2.0
    if a1 - a0 >= math.tau - 0.001:
        # full annulus: two spans per row
        ro, ri = rr + tt, max(0.0, rr - tt)
        for yy in range(int(ccy - ro), int(ccy + ro) + 1):
            dy = yy - ccy
            rem = ro * ro - dy * dy
            if rem < 0:
                continue
            half_o = int(math.sqrt(rem))
            rem_i = ri * ri - dy * dy
            if rem_i <= 0:
                hspan(yy, int(ccx) - half_o, int(ccx) + half_o, rgb, a)
            else:
                half_i = int(math.sqrt(rem_i))
                hspan(yy, int(ccx) - half_o, int(ccx) - half_i, rgb, a)
                hspan(yy, int(ccx) + half_i, int(ccx) + half_o, rgb, a)
        return
    ext = rr + tt + 2
    for yy in range(int(ccy - ext), int(ccy + ext) + 1):
        for xx in range(int(ccx - ext), int(ccx + ext) + 1):
            dx, dy = xx - ccx, yy - ccy
            d = math.sqrt(dx * dx + dy * dy)
            if abs(d - rr) <= tt:
                ang = math.atan2(dy, dx)
                while ang < a0:
                    ang += math.tau
                if ang <= a1:
                    blend(xx, yy, rgb, a)


def capsule(x0, y0, x1, y1, thick, rgb, a=1.0):
    """Thick line segment with round caps."""
    ax, ay, bx, by = S(x0), S(y0), S(x1), S(y1)
    tt = S(thick) / 2.0
    minx = int(min(ax, bx) - tt - 2)
    maxx = int(max(ax, bx) + tt + 2)
    miny = int(min(ay, by) - tt - 2)
    maxy = int(max(ay, by) + tt + 2)
    vx, vy = bx - ax, by - ay
    vv = vx * vx + vy * vy or 1.0
    tt2 = tt * tt
    ia = 1.0 - a
    sr, sg, sb = rgb[0] * a, rgb[1] * a, rgb[2] * a
    for yy in range(miny, maxy + 1):
        if yy < 0 or yy >= H:
            continue
        row_i = yy * W * 3
        for xx in range(minx, maxx + 1):
            if xx < 0 or xx >= W:
                continue
            t = ((xx - ax) * vx + (yy - ay) * vy) / vv
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            dx = xx - (ax + t * vx)
            dy = yy - (ay + t * vy)
            if dx * dx + dy * dy <= tt2:
                if CLIP is not None:
                    cdx, cdy = xx - CLIP[0], yy - CLIP[1]
                    if cdx * cdx + cdy * cdy > CLIP[2] * CLIP[2]:
                        continue
                i = row_i + xx * 3
                if a >= 0.999:
                    buf[i], buf[i + 1], buf[i + 2] = rgb
                else:
                    buf[i] = int(buf[i] * ia + sr)
                    buf[i + 1] = int(buf[i + 1] * ia + sg)
                    buf[i + 2] = int(buf[i + 2] * ia + sb)


def polyline(pts, thick, rgb, a=1.0):
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                thick, rgb, a)


def polygon(pts, rgb, a=1.0):
    """Scanline polygon fill."""
    sp = [(S(x), S(y)) for x, y in pts]
    ys = [p[1] for p in sp]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(sp)
        for i in range(n):
            x0, y0 = sp[i]
            x1, y1 = sp[(i + 1) % n]
            if (y0 <= yy < y1) or (y1 <= yy < y0):
                nodes.append(x0 + (yy - y0) / (y1 - y0) * (x1 - x0))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            hspan(yy, int(nodes[i]), int(nodes[i + 1]), rgb, a)


def glow(cx, cy, r, rgb, strength=0.35):
    """Soft radial glow built from concentric translucent discs."""
    steps = 8
    for i in range(steps, 0, -1):
        circle(cx, cy, r * i / steps, rgb, strength / steps * 1.6)


# Tiny hand-drawn 5x7 bitmap font, only the glyphs the cup label needs.
FONT = {
    "Z": ["11111", "00010", "00100", "01000", "10000", "10000", "11111"],
    "E": ["11111", "10000", "11110", "10000", "10000", "10000", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    " ": ["00000"] * 7,
}


def text(cx, cy, s, scale, rgb, rot=0.0):
    """Draw centred bitmap text; scale = design px per font pixel."""
    w = len(s) * 6 * scale - scale
    x_start = cx - w / 2.0
    cs, sn = math.cos(rot), math.sin(rot)
    for ci, ch in enumerate(s):
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    lx = x_start + (ci * 6 + gx) * scale - cx
                    ly = (gy - 3) * scale
                    px = cx + lx * cs - ly * sn
                    py = cy + lx * sn + ly * cs
                    circle(px, py, scale * 0.62, rgb)


# ---------------------------------------------------------------- palette
INK = (46, 33, 52)          # warm plum outline
WALL_TOP = (27, 92, 104)
WALL_BOT = (12, 42, 66)
PANEL = (38, 118, 128)
PANEL_DK = (16, 58, 80)
METAL = (148, 178, 190)
METAL_DK = (84, 112, 130)
LAMP = (255, 196, 92)
ORANGE = (240, 146, 58)
ORANGE_DK = (204, 104, 38)
ORANGE_LT = (252, 183, 102)
CREAM = (255, 241, 216)
PINK = (250, 150, 150)
SUIT = (248, 243, 233)
SUIT_SH = (216, 208, 192)
ACCENT = (238, 96, 52)
TEAL_ACC = (32, 168, 160)
NOODLE = (252, 205, 105)
NOODLE_DK = (232, 168, 66)
BROTH = (244, 164, 66)
CUP_RED = (222, 64, 56)
CUP_DK = (176, 42, 44)
EARTH = (52, 128, 214)
EARTH_DK = (30, 84, 168)
LAND = (86, 186, 110)
LAND_DK = (52, 146, 88)
SPACE = (10, 18, 48)


def star(x, y, r, rgb=(255, 250, 220)):
    capsule(x - r, y, x + r, y, r * 0.42, rgb, 0.9)
    capsule(x, y - r, x, y + r, r * 0.42, rgb, 0.9)
    circle(x, y, r * 0.34, (255, 255, 255))


def cabin():
    vgrad(0, 0, 1024, 1024, WALL_TOP, WALL_BOT)
    # warm pool of cabin light behind the corgi, cool wash from porthole
    glow(360, 470, 560, (255, 176, 96), 0.30)
    glow(770, 330, 430, (110, 190, 255), 0.26)
    # wall panels: horizontal seams + vertical ribs
    for y in (128, 512, 896):
        rect(0, y, 1024, 7, PANEL_DK, 0.85)
        rect(0, y + 7, 1024, 3, PANEL, 0.7)
    for x in (96, 928):
        rect(x, 0, 7, 1024, PANEL_DK, 0.8)
        rect(x + 7, 0, 3, 1024, PANEL, 0.6)
    # rivets along the seams
    for y in (112, 496, 880):
        for x in range(48, 1024, 96):
            circle(x, y, 6, METAL_DK)
            circle(x - 2, y - 2, 2.4, METAL)
    # ceiling pipe with elbow joints, top-left
    capsule(-20, 62, 470, 62, 34, METAL_DK)
    capsule(-20, 54, 470, 54, 12, METAL, 0.8)
    for x in (120, 300, 452):
        rect(x - 13, 38, 26, 50, METAL_DK)
        rect(x - 13, 38, 26, 8, METAL)
    capsule(452, 62, 452, 150, 30, METAL_DK)
    circle(452, 62, 24, METAL_DK)
    circle(445, 55, 8, METAL, 0.8)
    # hanging work lamp, top-left, warm bulb
    capsule(150, 62, 150, 118, 7, INK)
    polygon([(112, 158), (188, 158), (166, 116), (134, 116)], ACCENT)
    polygon([(112, 158), (188, 158), (182, 146), (118, 146)], CUP_DK)
    glow(150, 182, 130, LAMP, 0.5)
    circle(150, 168, 17, (255, 226, 150))
    circle(150, 168, 9, (255, 248, 220))
    # control strip, bottom-left: screen, buttons, blinking dots
    rect(36, 918, 330, 82, (18, 52, 72))
    rect(36, 918, 330, 6, PANEL)
    rect(54, 936, 128, 48, (16, 96, 92))
    for i, hgt in enumerate((14, 26, 19, 34, 23, 30)):
        rect(62 + i * 20, 978 - hgt, 12, hgt, (96, 240, 200), 0.9)
    for i, c in enumerate((ACCENT, LAMP, TEAL_ACC, (120, 220, 120))):
        circle(216 + i * 40, 952, 13, shade(c, 0.65))
        circle(216 + i * 40, 949, 11, c)
        circle(212 + i * 40, 945, 3.5, (255, 255, 255), 0.85)
    for i in range(6):
        circle(216 + i * 26, 982, 4, LAMP if i % 2 else TEAL_ACC)
    # sticky notes + a tiny paw-print photo pinned bottom-right wall
    polygon([(884, 838), (948, 830), (954, 892), (890, 900)], (255, 224, 130))
    polygon([(884, 838), (948, 830), (950, 848), (886, 856)], (244, 196, 92))
    for i in range(3):
        capsule(896, 862 + i * 13, 938 - i * 9, 858 + i * 13, 4,
                (150, 110, 60), 0.8)
    # floor shadow pool so the floating pose still grounds the frame
    ellipse(470, 962, 360, 44, (6, 26, 44), 0.45)


def porthole():
    global CLIP
    cx, cy = 748, 318
    # outer hull ring + bolts
    circle(cx, cy, 252, METAL_DK)
    circle(cx, cy, 240, METAL)
    circle(cx, cy, 228, shade(METAL, 0.78))
    for i in range(12):
        a = i * math.tau / 12 + 0.13
        bx, by = cx + 234 * math.cos(a), cy + 234 * math.sin(a)
        circle(bx, by, 10, METAL_DK)
        circle(bx - 3, by - 3, 3.6, (220, 238, 246))
    # space inside, everything clipped to the glass
    circle(cx, cy, 218, SPACE)
    CLIP = (S(cx), S(cy), S(218))
    vgrad(cx - 218, cy - 218, 436, 436, (16, 30, 78), (6, 10, 36))
    # deterministic star field
    seed = 1234567
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sx = cx - 210 + (seed % 420)
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sy = cy - 210 + (seed % 420)
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sr = 1.2 + (seed % 26) / 10.0
        circle(sx, sy, sr, (235, 244, 255), 0.55 + (seed % 45) / 100.0)
    star(612, 168, 13)
    star(892, 452, 10)
    star(660, 486, 8)
    # crescent moon, upper-left of the glass
    circle(612, 238, 30, (246, 240, 214))
    circle(628, 228, 26, (13, 24, 66))
    circle(600, 252, 5, (220, 212, 182), 0.8)
    # Earth: big blue marble lower-right, atmosphere rim first
    ex, ey, er = 782, 386, 168
    glow(ex, ey, er + 46, (96, 180, 255), 0.55)
    circle(ex, ey, er, EARTH)
    # ocean shading: darker limb on the lower-left
    ellipse(ex - 66, ey + 58, er * 0.92, er * 0.92, EARTH_DK, 0.45)
    ellipse(ex + 52, ey - 66, er * 0.78, er * 0.78, (110, 184, 248), 0.5)
    # continents as blobby overlapping discs, clipped to the planet
    CLIP = (S(ex), S(ey), S(er))
    land = [(716, 302, 46), (756, 274, 36), (696, 350, 32), (744, 356, 27),
            (838, 332, 42), (886, 384, 34), (822, 422, 37), (766, 454, 30),
            (708, 430, 24), (870, 302, 24), (792, 318, 22)]
    for lx, ly, lr in land:
        circle(lx, ly, lr, LAND)
        circle(lx - lr * 0.25, ly - lr * 0.3, lr * 0.62, shade(LAND, 1.14))
        circle(lx + lr * 0.3, ly + lr * 0.35, lr * 0.5, LAND_DK, 0.55)
    # sandy coasts and a desert patch for a less broccoli planet
    for lx, ly, lr in ((728, 330, 20), (848, 356, 17), (778, 438, 15),
                       (700, 392, 13)):
        circle(lx, ly, lr, (238, 206, 140), 0.9)
        circle(lx - 4, ly - 4, lr * 0.55, (248, 226, 168), 0.9)
    # polar cap + cloud swirls
    ellipse(ex + 6, ey - er + 16, 74, 30, (250, 252, 255), 0.95)
    clouds = [(720, 322, 48, 12), (818, 296, 56, 13), (770, 402, 64, 14),
              (858, 450, 46, 11), (706, 456, 42, 10), (830, 360, 38, 10),
              (748, 348, 34, 9)]
    for qx, qy, qrx, qry in clouds:
        ellipse(qx, qy, qrx, qry, (255, 255, 255), 0.62)
        ellipse(qx - qrx * 0.3, qy - qry * 0.7, qrx * 0.55, qry * 0.8,
                (255, 255, 255), 0.55)
    # terminator shadow sweeping the left limb
    ellipse(ex - er - 30, ey + 26, er * 0.96, er * 1.06, (8, 20, 58), 0.38)
    CLIP = (S(cx), S(cy), S(218))
    ring(ex, ey, er - 3, 7, (170, 222, 255), 0.75)
    # glass reflections
    ellipse(cx - 104, cy - 128, 96, 34, (255, 255, 255), 0.16, rot=-0.6)
    ellipse(cx + 128, cy + 142, 62, 20, (255, 255, 255), 0.10, rot=-0.6)
    CLIP = None
    ring(cx, cy, 218, 9, shade(METAL_DK, 0.8))
    ring(cx, cy, 211, 4, (210, 232, 242), 0.8)


def ear(cx, cy, rot, flop=False):
    """One tall corgi ear; the flopped one tips over in zero gravity."""
    pts = []
    for i in range(25):
        t = i / 24.0
        ang = math.pi * (0.08 + 0.84 * t)
        # teardrop: wide base, pointed tip
        rx = 54 * math.sin(ang) ** 0.8
        ry = 156 * (t - 0.5)
        pts.append((rx, ry))
    for i in range(24, -1, -1):
        t = i / 24.0
        ang = math.pi * (0.08 + 0.84 * t)
        rx = -54 * math.sin(ang) ** 0.8
        ry = 156 * (t - 0.5)
        pts.append((rx, ry))
    cs, sn = math.cos(rot), math.sin(rot)
    outer = [(cx + x * cs - y * sn, cy + x * sn + y * cs) for x, y in pts]
    polygon(outer, INK)
    inner_pts = [(x * 0.82, y * 0.88 + 6) for x, y in pts]
    inner = [(cx + x * cs - y * sn, cy + x * sn + y * cs)
             for x, y in inner_pts]
    polygon(inner, ORANGE)
    pink_pts = [(x * 0.48, y * 0.62 + 16) for x, y in pts]
    pink = [(cx + x * cs - y * sn, cy + x * sn + y * cs)
            for x, y in pink_pts]
    polygon(pink, (252, 178, 168))
    if flop:
        # cream tip folded over, the zero-g tell
        tipx = cx + (0 * cs - (-52) * sn)
        tipy = cy + (0 * sn + (-52) * cs)
        ellipse(tipx, tipy, 30, 20, CREAM, 1.0, rot=rot + 0.5)


def corgi():
    hx, hy = 402, 398          # head centre
    # curling safety tether from backpack drifting off-frame left
    tether = []
    for i in range(41):
        t = i / 40.0
        tether.append((238 - 250 * t, 660 - 120 * t
                       + 58 * math.sin(t * math.pi * 2.4)))
    polyline(tether, 13, INK)
    polyline(tether, 8, ACCENT)
    polyline([(x, y - 2) for x, y in tether], 3, (255, 170, 130), 0.9)
    # backpack peeking behind the left shoulder, antenna + blinking light
    ellipse(216, 612, 74, 118, INK, 1.0, rot=0.18)
    ellipse(216, 612, 66, 110, TEAL_ACC, 1.0, rot=0.18)
    ellipse(198, 576, 34, 62, shade(TEAL_ACC, 1.25), 0.8, rot=0.18)
    rect(182, 648, 66, 16, shade(TEAL_ACC, 0.7))
    capsule(196, 512, 158, 402, 7, METAL_DK)
    glow(156, 394, 30, (255, 90, 90), 0.6)
    circle(156, 394, 10, (255, 90, 90))
    circle(153, 391, 3.5, (255, 255, 255))
    # stubby tail wagging out the right side of the suit
    ellipse(612, 742, 52, 34, INK, 1.0, rot=-0.5)
    ellipse(612, 742, 44, 27, ORANGE, 1.0, rot=-0.5)
    ellipse(638, 724, 22, 15, CREAM, 1.0, rot=-0.5)
    # ---- suit body, tilted a touch as it floats
    ellipse(408, 700, 212, 196, INK, 1.0, rot=0.06)
    ellipse(408, 700, 202, 186, SUIT, 1.0, rot=0.06)
    ellipse(478, 756, 150, 128, SUIT_SH, 0.55, rot=0.06)
    ellipse(330, 624, 120, 96, (255, 255, 255), 0.75, rot=0.06)
    # belly patch of cream fur showing at the suit's open collar
    ellipse(408, 596, 96, 62, CREAM)
    # orange suit stripes down the sides
    capsule(238, 640, 262, 800, 30, ACCENT)
    capsule(578, 640, 556, 800, 30, ACCENT)
    capsule(238, 640, 262, 800, 12, (255, 160, 110), 0.8)
    # chest control panel with chunky candy buttons
    polygon([(330, 648), (486, 648), (500, 748), (316, 748)], INK)
    polygon([(338, 656), (478, 656), (490, 740), (326, 740)],
            (44, 84, 104))
    rect(352, 668, 112, 26, (18, 60, 66))
    for i, hgt in enumerate((9, 16, 12, 20, 14)):
        rect(360 + i * 21, 690 - hgt, 13, hgt, (110, 244, 205))
    for i, c in enumerate((ACCENT, LAMP, TEAL_ACC)):
        circle(362 + i * 46, 720, 16, shade(c, 0.6))
        circle(362 + i * 46, 717, 14, c)
        circle(357 + i * 46, 712, 4.5, (255, 255, 255), 0.9)
    # mission patch: little planet + noodle swirl on the chest
    circle(524, 664, 34, INK)
    circle(524, 664, 29, (30, 70, 130))
    circle(516, 670, 15, EARTH)
    ellipse(516, 670, 26, 7, NOODLE, 1.0, rot=-0.35)
    star(538, 646, 6)
    # belt + buckle
    capsule(258, 812, 558, 812, 34, INK)
    capsule(258, 812, 558, 812, 26, (70, 96, 116))
    rect(378, 792, 60, 40, LAMP)
    rect(390, 800, 36, 24, (70, 96, 116))
    # ---- stubby legs paddling in the air, orange boots
    for lx, ly, rot in ((300, 902, 0.5), (516, 896, -0.42)):
        ellipse(lx, ly, 58, 84, INK, 1.0, rot=rot)
        ellipse(lx, ly, 50, 76, SUIT, 1.0, rot=rot)
        bx = lx + 66 * math.sin(rot)
        by = ly + 66 * math.cos(rot)
        ellipse(bx, by, 56, 40, INK, 1.0, rot=rot)
        ellipse(bx, by, 48, 33, ACCENT, 1.0, rot=rot)
        ellipse(bx - 14, by - 12, 22, 12, (255, 170, 125), 0.9, rot=rot)
        for toe in (-1, 0, 1):
            capsule(bx + toe * 26 - 6, by + 16, bx + toe * 26 - 6,
                    by + 30, 5, CUP_DK, 0.8)
    # ---- left arm waving hello, paw out of the cuff
    capsule(252, 668, 168, 566, 78, INK)
    capsule(252, 668, 168, 566, 66, SUIT)
    capsule(196, 596, 168, 566, 70, ACCENT)
    circle(146, 540, 46, INK)
    circle(146, 540, 39, ORANGE)
    ellipse(146, 556, 24, 18, CREAM)
    for tx, ty in ((118, 516), (146, 506), (174, 516)):
        circle(tx, ty, 13, ORANGE)
        circle(tx, ty, 6, PINK)
    ellipse(146, 540, 15, 12, PINK)
    # ---- right arm reaching toward the ramen, paw grips chopsticks
    capsule(566, 676, 648, 612, 78, INK)
    capsule(566, 676, 648, 612, 66, SUIT)
    capsule(622, 632, 648, 612, 70, ACCENT)
    circle(668, 600, 44, INK)
    circle(668, 600, 37, ORANGE)
    ellipse(676, 614, 22, 16, CREAM)
    for tx, ty in ((646, 578), (674, 570), (700, 580)):
        circle(tx, ty, 12, ORANGE)
        circle(tx, ty, 5.5, PINK)
    # ================= head =================
    ear(286, 240, -0.30)                 # upright ear
    ear(524, 252, 1.02, flop=True)       # ear flopped sideways, zero-g
    ellipse(hx, hy, 188, 162, INK)
    ellipse(hx, hy, 179, 153, ORANGE)
    # forehead blaze + cream muzzle mask (classic corgi markings)
    ellipse(hx, hy - 96, 62, 74, CREAM)
    ellipse(hx, hy + 66, 128, 92, CREAM)
    ellipse(hx - 118, hy + 44, 52, 66, CREAM, 0.95, rot=0.3)
    ellipse(hx + 118, hy + 44, 52, 66, CREAM, 0.95, rot=-0.3)
    ellipse(hx - 92, hy - 62, 66, 52, ORANGE_LT, 0.85, rot=-0.4)
    ellipse(hx + 104, hy - 54, 58, 46, ORANGE_LT, 0.7, rot=0.4)
    # one cowlick of fur lifted straight up by zero gravity
    capsule(hx - 6, hy - 148, hx + 4, hy - 182, 17, ORANGE)
    capsule(hx + 4, hy - 182, hx + 30, hy - 188, 13, ORANGE)
    capsule(hx - 6, hy - 150, hx + 2, hy - 178, 7, ORANGE_LT)
    # rosy cheeks
    ellipse(hx - 128, hy + 58, 34, 21, PINK, 0.75, rot=-0.2)
    ellipse(hx + 128, hy + 58, 34, 21, PINK, 0.75, rot=0.2)
    # sparkling happy eyes, glancing toward the noodles (right)
    for ex in (hx - 74, hx + 74):
        ellipse(ex, hy - 6, 27, 34, INK)
        ellipse(ex + 7, hy - 2, 19, 26, (74, 44, 34))
        circle(ex + 13, hy - 16, 9, (255, 255, 255))
        circle(ex + 2, hy + 8, 5, (255, 255, 255), 0.95)
        circle(ex + 16, hy + 12, 3.2, (255, 236, 190))
        # upper lash line, a gentle arc
        capsule(ex - 25, hy - 26, ex - 4, hy - 37, 9, INK)
        capsule(ex - 4, hy - 37, ex + 24, hy - 28, 9, INK)
    # raised happy brows, arched high with delight
    capsule(hx - 104, hy - 62, hx - 76, hy - 82, 9, ORANGE_DK)
    capsule(hx - 76, hy - 82, hx - 48, hy - 74, 9, ORANGE_DK)
    capsule(hx + 48, hy - 74, hx + 76, hy - 82, 9, ORANGE_DK)
    capsule(hx + 76, hy - 82, hx + 104, hy - 62, 9, ORANGE_DK)
    # nose: glossy heart-ish blob
    ellipse(hx, hy + 44, 34, 25, INK)
    ellipse(hx, hy + 40, 27, 19, (66, 44, 58))
    ellipse(hx - 10, hy + 32, 10, 6, (255, 255, 255), 0.9, rot=-0.4)
    capsule(hx, hy + 64, hx, hy + 78, 7, INK)
    # wide open slurp smile with tongue lolling out
    ellipse(hx + 6, hy + 104, 62, 44, INK)
    ellipse(hx + 6, hy + 100, 55, 38, (122, 44, 52))
    ellipse(hx + 10, hy + 122, 38, 24, (238, 110, 128))
    ellipse(hx + 26, hy + 132, 26, 16, (248, 140, 152), 1.0, rot=0.35)
    capsule(hx + 16, hy + 112, hx + 34, hy + 140, 5, (214, 84, 104))
    # little fang
    polygon([(hx - 44, hy + 76), (hx - 28, hy + 76), (hx - 37, hy + 96)],
            (255, 255, 255))
    # smile creases
    capsule(hx - 66, hy + 82, hx - 52, hy + 96, 7, ORANGE_DK)
    capsule(hx + 74, hy + 80, hx + 62, hy + 96, 7, ORANGE_DK)
    # ---- glass bubble helmet over the whole head
    ring(hx, hy - 8, 232, 10, (190, 226, 240), 0.55)
    ring(hx, hy - 8, 226, 4, (255, 255, 255), 0.65)
    ellipse(hx - 128, hy - 148, 92, 34, (255, 255, 255), 0.20, rot=-0.62)
    ellipse(hx - 96, hy - 108, 44, 16, (255, 255, 255), 0.22, rot=-0.62)
    ellipse(hx + 158, hy + 128, 52, 18, (190, 226, 255), 0.16, rot=-0.62)
    # helmet collar ring where bubble meets suit
    ellipse(hx, hy + 198, 146, 30, INK)
    ellipse(hx, hy + 194, 138, 25, METAL)
    ellipse(hx, hy + 188, 138, 18, (214, 234, 242))
    for i in range(7):
        bx = hx - 108 + i * 36
        circle(bx, hy + 198, 7, METAL_DK)
        circle(bx - 2, hy + 196, 2.6, (240, 250, 255))


def ramen():
    # ---- weightless noodle spiral escaping the cup toward the mouth
    mouth = (456, 500)
    pts = []
    for i in range(61):
        t = i / 60.0
        x = 688 + (mouth[0] - 688) * t
        y = 648 + (mouth[1] - 648) * t
        # loopy sine perpendicular to travel: noodles with a mind of
        # their own, amplitude swelling mid-flight then settling at lips
        amp = 44 * math.sin(math.pi * min(1.0, t * 1.12))
        wob = math.sin(t * math.pi * 2.7) * amp
        pts.append((x + wob * 0.42, y + wob))
    polyline(pts, 21, NOODLE_DK)
    polyline(pts, 15, NOODLE)
    polyline([(x - 3, y - 4) for x, y in pts], 5, (255, 232, 170), 0.9)
    # a second, thinner runaway strand the chopsticks are chasing
    pts2 = []
    for i in range(41):
        t = i / 40.0
        x = 724 - 150 * t
        y = 636 - 96 * t + 40 * math.sin(t * math.pi * 3.4)
        pts2.append((x, y))
    polyline(pts2, 13, NOODLE_DK)
    polyline(pts2, 9, NOODLE)
    # one strand has wrapped itself around the flopped ear: pure slapstick
    ring(540, 300, 46, 11, NOODLE_DK, 1.0, a0=-0.4, a1=3.6)
    ring(540, 300, 46, 7, NOODLE, 1.0, a0=-0.4, a1=3.6)
    capsule(584, 332, 606, 392, 10, NOODLE_DK)
    capsule(584, 332, 606, 392, 7, NOODLE)
    circle(608, 400, 8, BROTH)
    # ---- chopsticks gripped in the paw, tips pinching at the strand
    capsule(646, 626, 788, 500, 13, (122, 78, 44))
    capsule(646, 626, 788, 500, 8, (168, 112, 62))
    capsule(672, 648, 824, 544, 13, (122, 78, 44))
    capsule(672, 648, 824, 544, 8, (186, 128, 72))
    circle(788, 500, 7, (96, 58, 32))
    circle(824, 544, 7, (96, 58, 32))
    # paw fingers re-drawn over the sticks so the grip reads
    for tx, ty in ((648, 596), (676, 588), (702, 598)):
        circle(tx, ty, 15, ORANGE)
        circle(tx, ty + 4, 7, PINK)
    # ---- the cup itself, tilted as it drifts, label facing camera
    cx, cy, rot = 724, 756, -0.14
    cs, sn = math.cos(rot), math.sin(rot)

    def tp(x, y):
        return (cx + x * cs - y * sn, cy + x * sn + y * cs)

    glow(cx, cy - 10, 190, (255, 190, 110), 0.35)
    body = [tp(-104, -84), tp(104, -84), tp(76, 104), tp(-76, 104)]
    polygon([tp(-112, -88), tp(112, -88), tp(84, 112), tp(-84, 112)], INK)
    polygon(body, (252, 246, 232))
    # red label band wrapping the cup
    band = [tp(-97, -34), tp(97, -34), tp(88, 52), tp(-88, 52)]
    polygon(band, CUP_RED)
    band_top = [tp(-97, -34), tp(97, -34), tp(95, -14), tp(-95, -14)]
    polygon(band_top, shade(CUP_RED, 1.18))
    band_bot = [tp(-90, 34), tp(90, 34), tp(88, 52), tp(-88, 52)]
    polygon(band_bot, CUP_DK)
    # side shading so the cup feels round
    shade_pts = [tp(52, -84), tp(104, -84), tp(76, 104), tp(40, 104)]
    polygon(shade_pts, (196, 150, 128), 0.35)
    light_pts = [tp(-104, -84), tp(-62, -84), tp(-48, 104), tp(-76, 104)]
    polygon(light_pts, (255, 255, 255), 0.55)
    # broth surface + noodle nest on top
    top = tp(0, -84)
    ellipse(top[0], top[1], 106, 30, INK, 1.0, rot=rot)
    ellipse(top[0], top[1], 99, 25, BROTH, 1.0, rot=rot)
    for nx, ny, nr in ((-52, -88, 30), (0, -96, 36), (54, -88, 30),
                       (-24, -80, 26), (28, -80, 26)):
        p = tp(nx, ny)
        ellipse(p[0], p[1], nr, nr * 0.42, NOODLE, 1.0, rot=rot)
        ellipse(p[0], p[1], nr * 0.62, nr * 0.26, NOODLE_DK, 0.8, rot=rot)
        ellipse(p[0], p[1], nr * 0.34, nr * 0.15, NOODLE, 1.0, rot=rot)
    # peas + carrot bits in the broth
    for px, py in ((-70, -86), (-8, -102), (66, -94), (18, -76)):
        p = tp(px, py)
        circle(p[0], p[1], 8, (96, 196, 96))
        circle(p[0] - 2, p[1] - 2, 3, (190, 244, 170))
    for px, py in ((-38, -98), (42, -104)):
        p = tp(px, py)
        polygon([(p[0] - 9, p[1]), (p[0], p[1] - 9), (p[0] + 9, p[1]),
                 (p[0], p[1] + 9)], (250, 130, 52))
    # big readable label, slightly following the cup tilt
    lp = tp(0, 8)
    text(lp[0], lp[1] - 16, "ZERO-G", 5.2, (255, 246, 224), rot=rot)
    text(lp[0], lp[1] + 26, "RAMEN", 5.2, (255, 224, 150), rot=rot)
    # little planet doodle under the label
    pp = tp(0, 78)
    circle(pp[0], pp[1], 15, EARTH)
    ellipse(pp[0], pp[1], 26, 7, NOODLE, 1.0, rot=rot - 0.3)
    # steam curling up into a heart-ish spiral
    steam = []
    for i in range(41):
        t = i / 40.0
        steam.append((660 + 46 * math.sin(t * math.pi * 2.6) - 30 * t,
                      636 - 150 * t))
    polyline(steam, 15, (255, 255, 255), 0.30)
    polyline(steam, 8, (255, 255, 255), 0.38)
    heart = []
    for i in range(41):
        t = i / 40.0 * math.tau
        hx = 16 * math.sin(t) ** 3
        hy = (13 * math.cos(t) - 5 * math.cos(2 * t)
              - 2 * math.cos(3 * t) - math.cos(4 * t))
        heart.append((622 + hx * 1.7, 452 - hy * 1.7))
    polyline(heart + [heart[0]], 9, PINK, 0.75)
    # slurp motion arcs rushing into the mouth
    ring(452, 498, 58, 7, (255, 226, 170), 0.8, a0=-0.9, a1=0.55)
    ring(452, 498, 82, 6, (255, 226, 170), 0.55, a0=-0.75, a1=0.4)


def floaters():
    """Zero-gravity garnish orbiting like tiny planets."""
    # broth droplets with highlights
    for x, y, r in ((596, 452, 15), (640, 700, 12), (566, 588, 10),
                    (852, 646, 14), (884, 760, 11), (520, 404, 9),
                    (206, 800, 12), (128, 700, 9)):
        circle(x, y, r, BROTH, 0.92)
        circle(x - r * 0.35, y - r * 0.4, r * 0.34, (255, 240, 200), 0.95)
    # peas
    for x, y in ((618, 512), (868, 566), (552, 668), (904, 848),
                 (176, 884)):
        circle(x, y, 13, (84, 182, 88))
        circle(x - 4, y - 5, 4.5, (196, 248, 176))
    # carrot cubes tumbling
    for x, y, rot in ((656, 428, 0.4), (892, 690, -0.3), (492, 620, 0.2)):
        cs, sn = math.cos(rot), math.sin(rot)
        pts = [(x + dx * cs - dy * sn, y + dx * sn + dy * cs)
               for dx, dy in ((-15, -15), (15, -15), (15, 15), (-15, 15))]
        polygon(pts, (250, 130, 52))
        inner = [(x + dx * cs - dy * sn, y + dx * sn + dy * cs)
                 for dx, dy in ((-8, -8), (8, -8), (8, 8), (-8, 8))]
        polygon(inner, (255, 166, 88))
    # half a ramen egg drifting by, yolk glowing like a small sun
    glow(884, 612, 66, (255, 190, 80), 0.45)
    ellipse(884, 612, 44, 34, INK, 1.0, rot=0.4)
    ellipse(884, 612, 38, 28, (255, 250, 238), 1.0, rot=0.4)
    circle(890, 606, 19, (250, 176, 48))
    circle(884, 600, 7, (255, 220, 140))
    # spring-onion rings
    for x, y in ((576, 348), (828, 486), (238, 452)):
        ring(x, y, 13, 7, (110, 214, 120))
        ring(x, y, 13, 3, (190, 248, 180))
    # floating spoon drifting away across the cabin, top-left
    capsule(96, 470, 150, 404, 11, METAL_DK)
    capsule(96, 470, 150, 404, 7, METAL)
    ellipse(164, 390, 24, 32, METAL_DK, 1.0, rot=0.7)
    ellipse(164, 390, 18, 26, (206, 228, 238), 1.0, rot=0.7)
    ellipse(160, 384, 9, 14, (255, 255, 255), 0.8, rot=0.7)
    # crumbs + sparkle dust everywhere the light catches
    seed = 987654
    for _ in range(46):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = 40 + seed % 944
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = 40 + seed % 944
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        circle(x, y, 2 + seed % 3, (255, 226, 170), 0.35)
    star(120, 300, 12, (255, 226, 160))
    star(944, 168, 11, (190, 226, 255))
    star(664, 140, 9, (255, 226, 160))
    star(96, 1010 - 60, 10, (190, 226, 255))


def finish():
    # gentle vignette: darken corners with translucent discs off-canvas
    for cx, cy in ((-160, -160), (1184, -160), (-160, 1184),
                   (1184, 1184)):
        for i in range(6, 0, -1):
            circle(cx, cy, 130 + i * 70, (4, 14, 30), 0.045)
    # warm rim light kiss on the porthole side of the helmet
    ring(402, 390, 232, 7, (170, 220, 255), 0.5, a0=-1.15, a1=0.75)


def render():
    cabin()
    porthole()
    corgi()
    ramen()
    floaters()
    finish()
    # box downsample 2048 -> 1024
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
            o += 3
    return bytes(out)


def write_png(path, rgb, w=1024, h=1024):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    if len(sys.argv) > 1:
        out = sys.argv[1]
    size = write_png(out, render())
    print(f"wrote {out} ({size} bytes, 1024x1024)")


if __name__ == "__main__":
    main()
