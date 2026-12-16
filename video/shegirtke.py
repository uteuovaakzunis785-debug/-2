"""Шегіртке: жер астындағы жайлы үй — 16 секундтық 2D анимация (720x1280).

Іске қосу:  python3 shegirtke.py  ->  shegirtke.mp4
            python3 shegirtke.py --en  ->  grasshopper.mp4 (English)
Қажет: pycairo, numpy, ffmpeg.
"""
import math
import random
import subprocess
import sys
import wave

import cairo
import numpy as np

W, H = 720, 1280
FPS = 24
DUR = 16.0
NFRAMES = int(DUR * FPS)
EN = "--en" in sys.argv
ARGS = [a for a in sys.argv[1:] if a != "--en"]
OUT = ARGS[0] if ARGS else ("grasshopper.mp4" if EN else "shegirtke.mp4")
TITLE = (("Sweet dreams,", 560), ("little grasshopper!", 625)) if EN else (("Тәтті түс,", 560), ("шегіртке!", 625))

TAU = math.tau


# ----------------------------------------------------------------- helpers
def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def lerp(a, b, u):
    if isinstance(a, tuple):
        return tuple(lerp(x, y, u) for x, y in zip(a, b))
    return a + (b - a) * u


def kf(t, keys):
    """Keyframes [(time, value), ...] with smoothstep easing."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return lerp(v0, v1, smooth((t - t0) / (t1 - t0)))
    return keys[-1][1]


def rgb(ctx, c, a=1.0):
    ctx.set_source_rgba(c[0], c[1], c[2], a)


def ellipse(ctx, x, y, rx, ry, rot=0.0):
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(rot)
    ctx.scale(rx, ry)
    ctx.arc(0, 0, 1, 0, TAU)
    ctx.restore()


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -TAU / 4, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, TAU / 4)
    ctx.arc(x + r, y + h - r, r, TAU / 4, TAU / 2)
    ctx.arc(x + r, y + r, r, TAU / 2, TAU * 3 / 4)
    ctx.close_path()


def fill_stroke(ctx, fill, stroke=None, lw=2.5, alpha=1.0):
    rgb(ctx, fill, alpha)
    if stroke:
        ctx.fill_preserve()
        rgb(ctx, stroke, alpha)
        ctx.set_line_width(lw)
        ctx.stroke()
    else:
        ctx.fill()


def limb(ctx, p1, p2, w, fill, stroke):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    ln = math.hypot(dx, dy)
    ellipse(ctx, (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, ln / 2 + w * 0.35, w / 2,
            math.atan2(dy, dx))
    fill_stroke(ctx, fill, stroke, 2.2)


def ik(shoulder, target, l1, l2, bend):
    sx, sy = shoulder
    dx, dy = target[0] - sx, target[1] - sy
    d = max(1e-3, min(math.hypot(dx, dy), l1 + l2 - 0.5))
    base = math.atan2(dy, dx)
    cosA = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    A = math.acos(max(-1, min(1, cosA)))
    a1 = base + bend * A
    elbow = (sx + l1 * math.cos(a1), sy + l1 * math.sin(a1))
    hand = (sx + d * math.cos(base), sy + d * math.sin(base))
    return elbow, hand


# ----------------------------------------------------------------- palette
GREEN = (0.47, 0.78, 0.27)
GREEN_D = (0.27, 0.55, 0.15)
GREEN_L = (0.78, 0.92, 0.48)
OUTL = (0.16, 0.32, 0.09)
WOOD = (0.55, 0.33, 0.17)
WOOD_D = (0.36, 0.2, 0.09)
MOSS = (0.36, 0.55, 0.2)
MOSS_L = (0.5, 0.7, 0.3)
PINK = (0.93, 0.7, 0.72)
PINK_D = (0.8, 0.52, 0.56)
COPPER = (0.78, 0.45, 0.22)

RNG = random.Random(7)
WALL_DOTS = [(RNG.uniform(60, 660), RNG.uniform(440, 1110), RNG.uniform(3, 9), RNG.uniform(0.05, 0.14))
             for _ in range(170)]
SOIL_DOTS = [(RNG.uniform(0, W), RNG.uniform(345, H), RNG.uniform(3, 12), RNG.random())
             for _ in range(220)]
MOSS_DOTS = [(RNG.uniform(0, 1), RNG.uniform(0, 1), RNG.uniform(4, 9), RNG.random()) for _ in range(260)]
BOOK_COLORS = [(0.75, 0.3, 0.25), (0.25, 0.45, 0.65), (0.85, 0.7, 0.3), (0.4, 0.6, 0.35),
               (0.6, 0.35, 0.55), (0.9, 0.55, 0.3), (0.3, 0.5, 0.5)]
SHELF_BOOKS = []
for shelf_y in (780, 880, 980):
    x = 82
    while x < 186:
        w = RNG.uniform(9, 15)
        h = RNG.uniform(42, 60)
        SHELF_BOOKS.append([x, shelf_y, w, h, RNG.choice(BOOK_COLORS)])
        x += w + 1.5
# the book she takes (on the middle shelf)
TAKEN = SHELF_BOOKS[[i for i, b in enumerate(SHELF_BOOKS) if b[1] == 880][3]]
TAKEN[3] = 56
TAKEN[4] = (0.85, 0.3, 0.3)
TAKEN_POS = (TAKEN[0] + TAKEN[2] / 2, 880 - 28)

GRASS = [(x, RNG.uniform(14, 34), RNG.uniform(-0.35, 0.35)) for x in np.arange(0, W + 8, 7)]


# ----------------------------------------------------------------- world
def draw_surface(ctx, kind, t):
    if kind == "forest":
        g = cairo.LinearGradient(0, 0, 0, 330)
        g.add_color_stop_rgb(0, 0.72, 0.86, 0.6)
        g.add_color_stop_rgb(1, 0.38, 0.6, 0.32)
        ctx.set_source(g)
        ctx.rectangle(0, 0, W, 335)
        ctx.fill()
        for i, (x, w) in enumerate([(40, 50), (210, 70), (470, 60), (640, 45)]):
            ctx.set_source_rgba(0.3, 0.42, 0.25, 0.35 + 0.1 * (i % 2))
            ctx.rectangle(x, 0, w, 330)
            ctx.fill()
        for i in range(5):  # sun rays
            ctx.set_source_rgba(1, 0.95, 0.7, 0.07)
            ctx.move_to(500 + i * 40, 0)
            ctx.line_to(300 + i * 60, 330)
            ctx.line_to(330 + i * 60, 330)
            ctx.line_to(530 + i * 40, 0)
            ctx.fill()
        # walking boots
        for k, (phase, speed, x0) in enumerate([(0, 1, -150), (0.5, 1, -40)]):
            x = x0 + t * 110
            step = math.sin((t * 2.2 + phase) * math.pi)
            lift = max(0, step) * 26
            for side in (0, 1):
                bx = x + side * 120 + (step if side else -step) * 20
                by = 322 - (lift if side == 0 else max(0, -step) * 26)
                ctx.set_source_rgb(0.22, 0.27, 0.42)
                ctx.rectangle(bx + 4, 0, 44, by - 55)
                ctx.fill()
                ctx.set_source_rgb(0.4, 0.24, 0.12)
                rrect(ctx, bx, by - 60, 52, 60, 10)
                ctx.fill()
                ellipse(ctx, bx + 62, by - 14, 30, 16)
                ctx.fill()
                ctx.set_source_rgb(0.2, 0.12, 0.06)
                ctx.rectangle(bx - 2, by - 6, 96, 7)
                ctx.fill()
        # grass edge
        ctx.set_source_rgb(0.3, 0.55, 0.2)
        ctx.rectangle(0, 318, W, 26)
        ctx.fill()
        for x, h, a in GRASS:
            sw = math.sin(t * 2 + x * 0.05) * 0.08
            ctx.set_source_rgb(0.33, 0.62, 0.22)
            ctx.move_to(x - 4, 330)
            ctx.line_to(x + math.sin(a + sw) * h, 330 - h)
            ctx.line_to(x + 4, 330)
            ctx.fill()
    else:  # city
        g = cairo.LinearGradient(0, 0, 0, 300)
        g.add_color_stop_rgb(0, 0.78, 0.82, 0.86)
        g.add_color_stop_rgb(1, 0.6, 0.58, 0.56)
        ctx.set_source(g)
        ctx.rectangle(0, 0, W, 300)
        ctx.fill()
        for i, (x, w, c) in enumerate([(0, 150, (0.62, 0.45, 0.38)), (160, 130, (0.55, 0.55, 0.6)),
                                       (300, 170, (0.7, 0.58, 0.45)), (480, 120, (0.5, 0.42, 0.4)),
                                       (610, 120, (0.65, 0.6, 0.55))]):
            rgb(ctx, c, 0.75)
            ctx.rectangle(x, 0, w, 300)
            ctx.fill()
            for r in range(4):
                for cidx in range(2):
                    ctx.set_source_rgba(1, 0.9, 0.7, 0.35)
                    ctx.rectangle(x + 20 + cidx * (w / 2), 20 + r * 65, w / 4, 35)
                    ctx.fill()
        ctx.set_source_rgb(0.62, 0.62, 0.6)
        ctx.rectangle(0, 288, W, 42)
        ctx.fill()
        ctx.set_source_rgba(0.4, 0.4, 0.4, 0.5)
        ctx.set_line_width(2)
        for x in range(0, W, 90):
            ctx.move_to(x + 20, 288)
            ctx.line_to(x, 330)
        ctx.stroke()
        # pedestrians' feet
        for k, (x0, sp, col, ph) in enumerate([(-100, 140, (0.15, 0.15, 0.18), 0),
                                               (500, -120, (0.35, 0.22, 0.15), 0.3),
                                               (250, 90, (0.25, 0.2, 0.3), 0.7)]):
            x = x0 + sp * t
            step = math.sin((t * 2.6 + ph) * math.pi)
            dirn = 1 if sp > 0 else -1
            for side in (0, 1):
                bx = x + side * 50 + (step if side else -step) * 16 * dirn
                by = 300 - (max(0, step) if side == 0 else max(0, -step)) * 18
                ctx.set_source_rgba(col[0] + 0.15, col[1] + 0.15, col[2] + 0.2, 1)
                ctx.rectangle(bx, 0, 30, by - 18)
                ctx.fill()
                rgb(ctx, col)
                ellipse(ctx, bx + 15 + 14 * dirn, by - 10, 28, 11)
                ctx.fill()
        ctx.set_source_rgb(0.5, 0.5, 0.5)
        ctx.rectangle(0, 326, W, 14)
        ctx.fill()


def draw_soil(ctx):
    g = cairo.LinearGradient(0, 330, 0, H)
    g.add_color_stop_rgb(0, 0.42, 0.26, 0.13)
    g.add_color_stop_rgb(1, 0.27, 0.16, 0.08)
    ctx.set_source(g)
    ctx.rectangle(0, 336, W, H - 336)
    ctx.fill()
    for x, y, r, k in SOIL_DOTS:
        ctx.set_source_rgba(0.6, 0.45, 0.32, 0.25) if k > 0.5 else ctx.set_source_rgba(0.15, 0.08, 0.03, 0.25)
        ellipse(ctx, x, y, r, r * 0.7)
        ctx.fill()
    ctx.set_source_rgba(0.55, 0.38, 0.22, 0.6)
    ctx.set_line_width(3)
    for x in (90, 300, 560):
        ctx.move_to(x, 336)
        ctx.curve_to(x + 30, 380, x - 20, 400, x + 15, 430)
        ctx.stroke()


def burrow_path(ctx):
    rrect(ctx, 48, 425, 624, 705, 230)


def draw_room(ctx, t, state):
    burrow_path(ctx)
    g = cairo.RadialGradient(360, 820, 40, 360, 820, 420)
    g.add_color_stop_rgb(0, 0.86, 0.58, 0.32)
    g.add_color_stop_rgb(1, 0.52, 0.3, 0.15)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.save()
    ctx.clip()
    for x, y, r, a in WALL_DOTS:
        ctx.set_source_rgba(0.35, 0.18, 0.06, a)
        ellipse(ctx, x, y, r, r * 0.75)
        ctx.fill()
    # floor
    ctx.set_source_rgba(0.38, 0.22, 0.1, 0.55)
    ctx.rectangle(0, 1075, W, 80)
    ctx.fill()
    # window
    ellipse(ctx, 560, 580, 54, 54)
    g2 = cairo.LinearGradient(0, 526, 0, 634)
    g2.add_color_stop_rgb(0, 0.65, 0.85, 0.95)
    g2.add_color_stop_rgb(1, 0.85, 0.95, 0.8)
    ctx.set_source(g2)
    ctx.fill_preserve()
    rgb(ctx, WOOD_D)
    ctx.set_line_width(8)
    ctx.stroke()
    ctx.set_line_width(4)
    ctx.move_to(560, 528); ctx.line_to(560, 632)
    ctx.move_to(508, 580); ctx.line_to(612, 580)
    ctx.stroke()
    # clock
    ellipse(ctx, 430, 590, 30, 30)
    fill_stroke(ctx, (0.97, 0.93, 0.82), WOOD_D, 5)
    ctx.set_source_rgb(0.2, 0.15, 0.1)
    ctx.set_line_width(2.5)
    a = t * 0.8
    ctx.move_to(430, 590); ctx.line_to(430 + 18 * math.sin(a), 590 - 18 * math.cos(a))
    ctx.move_to(430, 590); ctx.line_to(430 + 11 * math.sin(a / 12 + 2), 590 - 11 * math.cos(a / 12 + 2))
    ctx.stroke()
    # picture frame
    rrect(ctx, 225, 600, 70, 56, 6)
    fill_stroke(ctx, (0.95, 0.88, 0.7), WOOD_D, 5)
    ctx.set_source_rgb(0.5, 0.72, 0.4)
    ctx.move_to(230, 650); ctx.curve_to(250, 620, 270, 640, 290, 615); ctx.line_to(290, 652); ctx.close_path(); ctx.fill()
    ellipse(ctx, 275, 618, 7, 7); ctx.set_source_rgb(0.95, 0.75, 0.3); ctx.fill()
    # wall sconce glow (right)
    glow(ctx, 630, 760, 120, 0.25 + 0.03 * math.sin(t * 5))
    rrect(ctx, 622, 745, 16, 30, 5)
    fill_stroke(ctx, (1, 0.9, 0.6), WOOD_D, 2)

    draw_shelf(ctx, state)
    # rug
    for i, c in enumerate([(0.75, 0.5, 0.3), (0.9, 0.75, 0.55), (0.8, 0.55, 0.35), (0.92, 0.8, 0.6)]):
        ellipse(ctx, 450, 1095, 210 - i * 40, 28 - i * 5.5)
        rgb(ctx, c)
        ctx.fill()
    draw_sofa(ctx)
    ctx.restore()
    # rim
    burrow_path(ctx)
    ctx.set_source_rgb(0.28, 0.15, 0.06)
    ctx.set_line_width(20)
    ctx.stroke()
    burrow_path(ctx)
    ctx.set_source_rgba(0.75, 0.5, 0.3, 0.6)
    ctx.set_line_width(4)
    ctx.stroke()


def glow(ctx, x, y, r, a):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, 1, 0.85, 0.5, a)
    g.add_color_stop_rgba(1, 1, 0.85, 0.5, 0)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, TAU)
    ctx.fill()


def draw_shelf(ctx, state):
    rgb(ctx, WOOD_D)
    rrect(ctx, 70, 690, 130, 390, 6)
    ctx.fill()
    ctx.set_source_rgb(0.42, 0.25, 0.12)
    ctx.rectangle(78, 698, 114, 374)
    ctx.fill()
    for b in SHELF_BOOKS:
        if b is TAKEN and state["book_taken"]:
            continue
        x, sy, w, h, c = b
        rgb(ctx, c)
        ctx.rectangle(x, sy - h, w, h)
        ctx.fill()
        ctx.set_source_rgba(1, 1, 1, 0.35)
        ctx.rectangle(x + 2, sy - h + 8, w - 4, 3)
        ctx.fill()
    for sy in (780, 880, 980, 1072):
        rgb(ctx, WOOD)
        ctx.rectangle(72, sy, 126, 9)
        ctx.fill()
    # plant on top
    ctx.set_source_rgb(0.7, 0.4, 0.25)
    rrect(ctx, 118, 662, 30, 30, 4)
    ctx.fill()
    for a in (-0.6, -0.2, 0.25, 0.65):
        ctx.set_source_rgb(0.35, 0.62, 0.28)
        ellipse(ctx, 133 + math.sin(a) * 18, 650 - math.cos(a) * 12, 7, 16, a)
        ctx.fill()


def moss_block(ctx, x, y, w, h, r):
    rrect(ctx, x, y, w, h, r)
    rgb(ctx, MOSS)
    ctx.fill_preserve()
    ctx.save()
    ctx.clip()
    for u, v, rr, k in MOSS_DOTS:
        c = MOSS_L if k > 0.55 else (0.28, 0.45, 0.15)
        ctx.set_source_rgba(c[0], c[1], c[2], 0.7)
        ellipse(ctx, x + u * w, y + v * h, rr, rr * 0.8)
        ctx.fill()
    ctx.restore()
    rrect(ctx, x, y, w, h, r)
    ctx.set_source_rgba(0.18, 0.3, 0.1, 0.8)
    ctx.set_line_width(3)
    ctx.stroke()


def draw_sofa(ctx):
    moss_block(ctx, 355, 870, 270, 140, 40)        # back
    moss_block(ctx, 345, 985, 290, 80, 26)         # seat
    moss_block(ctx, 315, 935, 60, 130, 28)         # armrests
    moss_block(ctx, 605, 935, 60, 130, 28)
    for x in (360, 610):
        rgb(ctx, WOOD_D)
        ctx.rectangle(x, 1062, 12, 16)
        ctx.fill()
    for (x, y, a) in [(400, 945, -0.15), (575, 945, 0.15)]:
        rrect_rot(ctx, x, y, 60, 50, 16, a)
        fill_stroke(ctx, (0.93, 0.8, 0.7), (0.7, 0.55, 0.45), 2.5)


def rrect_rot(ctx, cx, cy, w, h, r, a):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(a)
    rrect(ctx, -w / 2, -h / 2, w, h, r)
    ctx.restore()


def draw_table(ctx, t, state):
    # lamp on the table
    lx = 312
    glow(ctx, lx, 870, 190, 0.32 + 0.02 * math.sin(t * 4))
    rgb(ctx, WOOD_D)
    ctx.rectangle(lx - 3, 880, 6, 90)
    ctx.fill()
    ellipse(ctx, lx, 970, 14, 5)
    ctx.fill()
    ctx.move_to(lx - 20, 838); ctx.line_to(lx + 20, 838); ctx.line_to(lx + 36, 888); ctx.line_to(lx - 36, 888)
    ctx.close_path()
    fill_stroke(ctx, (1.0, 0.92, 0.7), (0.8, 0.65, 0.4), 2)
    # table
    rgb(ctx, WOOD_D)
    ctx.rectangle(284, 985, 12, 92)
    ctx.fill()
    ellipse(ctx, 290, 1077, 30, 6)
    ctx.fill()
    ellipse(ctx, 290, 980, 58, 14)
    fill_stroke(ctx, WOOD, WOOD_D, 3)
    ellipse(ctx, 290, 977, 44, 9)
    ctx.set_source_rgba(1, 0.98, 0.94, 0.9)
    ctx.fill()
    if state["teapot_on_table"]:
        teapot(ctx, 315, 962, 0.0, 0.8)
    acorn_cup(ctx, 266, 970, 1.0)
    if state["steam"] > 0:
        steam(ctx, 266, 950, t, state["steam"])


def acorn_cup(ctx, x, y, s):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.set_line_width(2)
    ctx.arc(14, -6, 7, -1.4, 1.4)
    rgb(ctx, (0.45, 0.27, 0.12))
    ctx.set_line_width(3)
    ctx.stroke()
    ctx.move_to(-15, -16)
    ctx.curve_to(-15, 4, 15, 4, 15, -16)
    ctx.close_path()
    fill_stroke(ctx, (0.62, 0.4, 0.2), (0.38, 0.22, 0.1), 2)
    ctx.set_source_rgba(0.4, 0.22, 0.1, 0.6)
    ctx.set_line_width(1.2)
    for i in range(-12, 14, 5):
        ctx.move_to(i, -14); ctx.line_to(i + 3, -4)
    ctx.stroke()
    ellipse(ctx, 0, -16, 15, 4)
    fill_stroke(ctx, (0.55, 0.3, 0.12), (0.38, 0.22, 0.1), 1.5)
    ctx.restore()


def teapot(ctx, x, y, tilt, s=1.0):
    """x,y = handle position."""
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.rotate(tilt)
    # handle
    ctx.arc(-6, -2, 12, -1.6, 1.6)
    rgb(ctx, (0.55, 0.3, 0.12))
    ctx.set_line_width(5)
    ctx.stroke()
    # spout
    ctx.move_to(-40, 0); ctx.curve_to(-55, -2, -58, -12, -64, -20); ctx.line_to(-58, -22)
    ctx.curve_to(-52, -12, -48, -10, -38, -12); ctx.close_path()
    fill_stroke(ctx, COPPER, (0.45, 0.22, 0.08), 2)
    ellipse(ctx, -24, 0, 24, 19)
    g = cairo.RadialGradient(-30, -8, 2, -24, 0, 26)
    g.add_color_stop_rgb(0, 0.98, 0.72, 0.45)
    g.add_color_stop_rgb(1, 0.62, 0.32, 0.14)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.set_source_rgb(0.45, 0.22, 0.08)
    ctx.set_line_width(2)
    ctx.stroke()
    ellipse(ctx, -24, -18, 11, 4)
    fill_stroke(ctx, COPPER, (0.45, 0.22, 0.08), 1.5)
    ellipse(ctx, -24, -23, 3.5, 3.5)
    fill_stroke(ctx, COPPER, (0.45, 0.22, 0.08), 1.5)
    ctx.restore()


def teapot_spout(x, y, tilt, s=1.0):
    px, py = -61 * s, -21 * s
    c, sn = math.cos(tilt), math.sin(tilt)
    return (x + px * c - py * sn, y + px * sn + py * c)


def steam(ctx, x, y, t, a):
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(3):
        ph = (t * 0.6 + i / 3) % 1.0
        alpha = a * 0.45 * math.sin(ph * math.pi)
        ctx.set_source_rgba(1, 1, 1, alpha)
        ctx.set_line_width(4 - ph * 2)
        yy = y - ph * 70
        xx = x + (i - 1) * 7
        ctx.move_to(xx, yy)
        for k in range(1, 7):
            ctx.line_to(xx + math.sin(t * 3 + k * 0.9 + i * 2) * 6, yy - k * 9)
        ctx.stroke()


def book(ctx, x, y, s, openness, page_flip=-1.0, rot=0.0):
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(rot)
    ctx.scale(s, s)
    cover = (0.85, 0.3, 0.3)
    if openness <= 0.02:
        rrect(ctx, -14, -26, 28, 52, 3)
        fill_stroke(ctx, cover, (0.5, 0.15, 0.15), 2)
        ctx.set_source_rgba(1, 0.9, 0.6, 0.9)
        ellipse(ctx, 0, -4, 7, 7)
        ctx.fill()
    else:
        w = 8 + 32 * openness
        for side in (-1, 1):
            ctx.move_to(0, -24)
            ctx.line_to(side * w, -28)
            ctx.line_to(side * w, 22)
            ctx.line_to(0, 26)
            ctx.close_path()
            fill_stroke(ctx, (0.99, 0.96, 0.88), (0.5, 0.4, 0.3), 1.5)
            if openness > 0.6:
                ctx.set_source_rgba(0.5, 0.72, 0.85, 0.8)
                ctx.rectangle(side * w * 0.15 if side > 0 else -w * 0.85, -20, w * 0.7, 20)
                ctx.fill()
                ctx.set_source_rgba(0.45, 0.7, 0.3, 0.9)
                ellipse(ctx, side * w * 0.5, -6, w * 0.25, 5)
                ctx.fill()
                ctx.set_source_rgba(0.3, 0.3, 0.3, 0.5)
                ctx.set_line_width(1.2)
                for k in range(3):
                    ctx.move_to(side * w * 0.15, 6 + k * 5)
                    ctx.line_to(side * w * 0.85, 6 + k * 5)
                ctx.stroke()
        if 0 <= page_flip <= 1:
            px = math.cos(page_flip * math.pi) * w
            ctx.move_to(0, -24); ctx.line_to(px, -28 - 6 * math.sin(page_flip * math.pi))
            ctx.line_to(px, 22); ctx.line_to(0, 26); ctx.close_path()
            fill_stroke(ctx, (1, 0.99, 0.94), (0.5, 0.4, 0.3), 1.5)
        rgb(ctx, cover)
        ctx.rectangle(-w - 2, 22, 2 * w + 4, 5)
        ctx.fill()
    ctx.restore()


def blanket(ctx, cx, top, bottom, t):
    if bottom - top < 4:
        return
    x0, x1 = cx - 85, cx + 120
    ctx.move_to(x0, bottom)
    ctx.line_to(x0 + 6, top + 12)
    steps = 12
    for i in range(steps + 1):
        x = x0 + 6 + (x1 - x0 - 12) * i / steps
        ctx.line_to(x, top + 6 * math.sin(i * 1.3) + 4)
    ctx.line_to(x1, bottom)
    ctx.curve_to(x1 - 40, bottom + 18, x0 + 40, bottom + 18, x0, bottom)
    ctx.close_path()
    rgb(ctx, PINK)
    ctx.fill_preserve()
    ctx.save()
    ctx.clip()
    ctx.set_source_rgba(*PINK_D, 0.7)
    ctx.set_line_width(2)
    for x in np.arange(x0, x1, 12):
        for y in np.arange(top, bottom + 20, 12):
            ctx.move_to(x, y); ctx.line_to(x + 6, y + 6); ctx.line_to(x + 12, y)
    ctx.stroke()
    ctx.restore()
    ctx.set_source_rgba(0.65, 0.4, 0.45, 0.9)
    ctx.set_line_width(2.5)
    ctx.move_to(x0, bottom)
    ctx.line_to(x0 + 6, top + 12)
    for i in range(steps + 1):
        x = x0 + 6 + (x1 - x0 - 12) * i / steps
        ctx.line_to(x, top + 6 * math.sin(i * 1.3) + 4)
    ctx.line_to(x1, bottom)
    ctx.stroke()


# ----------------------------------------------------------------- grasshopper
def grasshopper(ctx, p, t):
    """Local coords: origin at feet (standing) or hips (sitting); up is -y."""
    ctx.save()
    ctx.translate(p["x"], p["y"])
    ctx.scale(p["s"], p["s"])
    sitting = p["sitting"]
    yo = -30 if sitting else 0  # sitting: hips at origin, shift body down 30
    ctx.translate(0, -yo)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)

    # wings behind
    for s in (-1, 1):
        ctx.move_to(s * 14, -170)
        ctx.curve_to(s * 48, -150, s * 46, -70, s * 30, -36)
        ctx.curve_to(s * 22, -70, s * 18, -130, s * 14, -170)
        fill_stroke(ctx, GREEN_D, OUTL, 2)
    # hind legs (big, folded)
    for s in (-1, 1):
        if sitting:
            hip, knee, foot = (s * 22, -50), (s * 50, -48), (s * 56, -10)
        else:
            hip, knee, foot = (s * 22, -70), (s * 46, -150), (s * 50, -4)
        limb(ctx, knee, foot, 9, GREEN, OUTL)
        limb(ctx, hip, knee, 26, GREEN, OUTL)
        ctx.set_source_rgba(*GREEN_D, 0.8)
        ctx.set_line_width(2)
        mx, my = (hip[0] + knee[0]) / 2, (hip[1] + knee[1]) / 2
        for k in (-1, 0, 1):
            ctx.move_to(mx - 7 + k * 0, my + k * 12 - 4)
            ctx.line_to(mx, my + k * 12 + 3)
            ctx.line_to(mx + 7, my + k * 12 - 4)
        ctx.stroke()
        ellipse(ctx, foot[0] + s * 6, foot[1] + 2, 10, 5)
        fill_stroke(ctx, GREEN_D, OUTL, 2)
    # middle legs
    if not sitting:
        for s in (-1, 1):
            limb(ctx, (s * 12, -52), (s * 22, -26), 7, GREEN, OUTL)
            limb(ctx, (s * 22, -26), (s * 18, -2), 7, GREEN, OUTL)
    # abdomen
    ellipse(ctx, 0, -88, 31, 56)
    fill_stroke(ctx, GREEN, OUTL)
    ellipse(ctx, 0, -84, 19, 46)
    rgb(ctx, GREEN_L, 0.85)
    ctx.fill()
    ctx.set_source_rgba(*GREEN_D, 0.6)
    ctx.set_line_width(2)
    for k in range(5):
        y = -120 + k * 15
        ctx.move_to(-18, y); ctx.curve_to(-6, y + 5, 6, y + 5, 18, y)
    ctx.stroke()
    # thorax
    ellipse(ctx, 0, -158, 30, 28)
    fill_stroke(ctx, GREEN, OUTL)
    ctx.move_to(-26, -168); ctx.curve_to(-10, -180, 10, -180, 26, -168)
    ctx.set_source_rgba(*GREEN_D, 0.7)
    ctx.set_line_width(3)
    ctx.stroke()

    # arms (IK)
    hands = {}
    for s, key in ((-1, "L"), (1, "R")):
        sh = (s * 25, -160)
        tgt = p["hand" + key]
        elbow, hand = ik(sh, tgt, 40, 40, -s if tgt[1] < -150 else s)
        limb(ctx, sh, elbow, 9, GREEN, OUTL)
        limb(ctx, elbow, hand, 8, GREEN, OUTL)
        hands[key] = hand

    # held items
    if p.get("held_book"):
        b = p["held_book"]
        book(ctx, b[0], b[1], b[2], b[3], b[4] if len(b) > 4 else -1)
    if p.get("held_teapot") is not None:
        hx, hy = hands["L"]
        teapot(ctx, hx, hy, p["held_teapot"], 1.0)

    for key in ("L", "R"):
        ellipse(ctx, hands[key][0], hands[key][1], 7, 7)
        fill_stroke(ctx, GREEN, OUTL, 2)

    # head
    ctx.save()
    ctx.translate(0, -182)
    ctx.rotate(p["tilt"])
    ctx.translate(0, 182)
    perk = p["perk"]
    wob = math.sin(t * 2.3) * 0.05
    ctx.set_source_rgb(*OUTL)
    ctx.set_line_width(3)
    for s in (-1, 1):
        ctx.move_to(s * 12, -262)
        ctx.curve_to(s * 14, -320 - perk * 20, s * (40 + 10 * math.sin(t * 2 + s)), -350 - perk * 30,
                     s * (75 + 20 * wob - perk * 20), -355 - perk * 40 + 10 * (1 - perk) * (0.6 if p["sleep"] else 0))
        ctx.stroke()
    ellipse(ctx, 0, -224, 50, 46)
    g = cairo.RadialGradient(-15, -245, 5, 0, -224, 55)
    g.add_color_stop_rgb(0, 0.62, 0.88, 0.38)
    g.add_color_stop_rgb(1, 0.42, 0.72, 0.22)
    ctx.set_source(g)
    ctx.fill_preserve()
    rgb(ctx, OUTL)
    ctx.set_line_width(2.5)
    ctx.stroke()
    # cheeks
    for s in (-1, 1):
        ellipse(ctx, s * 33, -203, 9, 5)
        ctx.set_source_rgba(1, 0.55, 0.55, 0.45)
        ctx.fill()
    # eyes
    eo = p["eye"]
    lx, ly = p["look"]
    for s in (-1, 1):
        ex, ey = s * 20, -229
        rx, ry = 15, 19
        ellipse(ctx, ex, ey, rx, ry)
        ctx.set_source_rgb(1, 1, 1)
        ctx.fill()
        ctx.save()
        ellipse(ctx, ex, ey, rx, ry)
        ctx.clip()
        ix, iy = ex + lx * 5, ey + ly * 7
        ellipse(ctx, ix, iy, 10.5, 12)
        ctx.set_source_rgb(0.45, 0.27, 0.1)
        ctx.fill()
        ellipse(ctx, ix, iy, 5.5, 6.5)
        ctx.set_source_rgb(0.08, 0.05, 0.03)
        ctx.fill()
        ellipse(ctx, ix - 3.5, iy - 4.5, 3, 3)
        ctx.set_source_rgb(1, 1, 1)
        ctx.fill()
        # eyelid
        lid = (1 - min(eo, 1)) * (2 * ry + 2)
        if lid > 0.5:
            ctx.rectangle(ex - rx - 2, ey - ry - 2, 2 * rx + 4, lid)
            ctx.set_source_rgb(0.5, 0.78, 0.29)
            ctx.fill()
        ctx.restore()
        ellipse(ctx, ex, ey, rx, ry)
        rgb(ctx, OUTL)
        ctx.set_line_width(2)
        ctx.stroke()
        if lid > 0.5:
            ly2 = ey - ry - 2 + lid
            ctx.set_line_width(2.8)
            if eo < 0.08:
                ctx.move_to(ex - rx + 2, ey + 4)
                ctx.curve_to(ex - 5, ey + 11, ex + 5, ey + 11, ex + rx - 2, ey + 4)
            else:
                ctx.move_to(ex - rx + 1, ly2)
                ctx.line_to(ex + rx - 1, ly2)
            ctx.stroke()
        # brow
        ctx.set_line_width(2.5)
        by = ey - ry - 7 - p["brow"] * 6
        ctx.move_to(ex - 8, by + 2); ctx.curve_to(ex - 3, by - 2, ex + 3, by - 2, ex + 8, by + 2)
        ctx.stroke()
    # mouth
    rgb(ctx, (0.35, 0.12, 0.08))
    m = p["mouth"]
    if m == "o":
        ellipse(ctx, 0, -195, 5.5, 7)
        ctx.fill()
    else:
        ctx.set_line_width(2.5)
        w = 9 if m == "smile" else 5
        ctx.move_to(-w, -199); ctx.curve_to(-w / 2, -193, w / 2, -193, w, -199)
        ctx.stroke()
    # flower
    fx, fy = 28, -262
    for k in range(5):
        a = k * TAU / 5 + 0.3
        ellipse(ctx, fx + math.cos(a) * 6.5, fy + math.sin(a) * 6.5, 5.5, 5.5)
        ctx.set_source_rgb(0.98, 0.62, 0.75)
        ctx.fill()
    ellipse(ctx, fx, fy, 3.5, 3.5)
    ctx.set_source_rgb(1, 0.85, 0.3)
    ctx.fill()
    ctx.restore()
    ctx.restore()


def blink(t, offset=0.0):
    ph = (t + offset) % 2.7
    return 0.0 if 2.55 < ph < 2.67 else 1.0


# ----------------------------------------------------------------- timeline
def state_at(t):
    st = dict(book_taken=False, teapot_on_table=True, steam=0.0, blanket=None, zzz=0.0)
    gh = dict(sitting=False, s=1.0, tilt=0.0, perk=0.0, sleep=False, eye=blink(t), look=(0.0, 0.0),
              mouth="smile", brow=0.0, held_book=None, held_teapot=None)
    rest_L, rest_R = (-42, -92), (42, -92)

    if t < 3.0:  # S1: wide, forest, takes a book
        st["surface"] = "forest"
        cam = (kf(t, [(0, 360), (3, 330)]), kf(t, [(0, 640), (3, 720)]), kf(t, [(0, 1.0), (3, 1.12)]))
        gh.update(x=185, y=1080)
        target = (TAKEN_POS[0] - 185, TAKEN_POS[1] - 1080)
        chest = (-4, -118)
        gh["handL"] = kf(t, [(0, rest_L), (0.7, rest_L), (1.3, target), (1.5, target), (2.2, (chest[0] - 18, chest[1]))])
        gh["handR"] = kf(t, [(0, rest_R), (1.6, rest_R), (2.2, (chest[0] + 18, chest[1]))])
        gh["look"] = kf(t, [(0, (0, 0)), (0.6, (-0.8, -0.4)), (1.5, (-0.8, -0.3)), (2.2, (0, 0.6)), (2.7, (0.2, 0.2))])
        gh["tilt"] = kf(t, [(0, 0), (1.0, -0.08), (2.2, 0.06)])
        if t >= 1.5:
            st["book_taken"] = True
            hl = gh["handL"]
            gh["held_book"] = ((hl[0] + 18 + (chest[0] - hl[0] - 18) * 0) if t > 2.2 else hl[0] + 6, hl[1], 1.0, 0.0)
            if t > 2.2:
                gh["held_book"] = (chest[0], chest[1], 1.0, 0.0)
        st["steam"] = 0.0
    elif t < 6.0:  # S2: close-up, pouring tea
        st["surface"] = "forest"
        st["book_taken"] = True
        st["teapot_on_table"] = False
        cam = (kf(t, [(3, 330), (6, 315)]), kf(t, [(3, 930), (6, 940)]), kf(t, [(3, 2.3), (6, 2.6)]))
        gh.update(x=400, y=1080)
        pour_hand = (-74, -186)
        gh["handL"] = kf(t, [(3.0, (-60, -128)), (3.6, pour_hand), (5.2, pour_hand), (5.8, (-62, -140))])
        tilt = kf(t, [(3.0, 0.0), (3.6, -0.6), (5.2, -0.6), (5.7, 0.0)])
        gh["held_teapot"] = tilt
        gh["handR"] = (40, -96)
        gh["look"] = kf(t, [(3, (-0.9, 0.7)), (5.2, (-0.9, 0.8)), (5.6, (0, 0.1))])
        gh["tilt"] = kf(t, [(3, -0.1), (5.2, -0.12), (5.7, 0.05)])
        st["pour"] = 1.0 if 3.6 < t < 5.15 else 0.0
        st["pour_tilt"] = tilt
        st["steam"] = kf(t, [(3.8, 0.0), (4.6, 1.0)])
    else:
        st["book_taken"] = True
        st["steam"] = 1.0
        st["surface"] = "forest" if t < 9.0 else "city"
        gh.update(x=482, y=1003, sitting=True)
        seat = 1003
        if t < 9.0:  # S3: sits, blanket, opens book
            cam = (kf(t, [(6, 450), (9, 460)]), kf(t, [(6, 900), (9, 880)]), kf(t, [(6, 1.55), (9, 1.7)]))
            btop = kf(t, [(6.0, seat + 40), (7.0, seat - 78)])
            gh["handL"] = kf(t, [(6.0, (-40, 10)), (7.0, (-34, -72)), (7.2, (-34, -72)), (7.8, (-24, -95))])
            gh["handR"] = kf(t, [(6.0, (40, 10)), (7.0, (34, -72)), (7.2, (34, -72)), (7.8, (24, -95))])
            op = kf(t, [(7.7, 0.0), (8.3, 1.0)])
            if t > 7.2:
                gh["held_book"] = (0, kf(t, [(7.2, -60), (7.8, -100)]), 1.0, op)
            gh["look"] = kf(t, [(6, (0.3, 0.6)), (7.2, (0, 0.3)), (8.2, (0, 0.9)), (8.6, (-0.5, 0.9)), (9, (0.5, 0.9))])
            gh["blanket"] = None
            st["blanket"] = (btop, seat + 55)
        else:
            btop = seat - 78
            st["blanket"] = (btop, seat + 55)
            if t < 11.0:  # S4: wide city
                cam = (kf(t, [(9, 360), (11, 400)]), kf(t, [(9, 620), (11, 720)]), kf(t, [(9, 1.0), (11, 1.18)]))
                flip = (t - 9.9) / 0.6
                gh["held_book"] = (0, -100, 1.0, 1.0, flip if 0 <= flip <= 1 else -1)
                gh["handL"] = (-26, -95)
                gh["handR"] = (26, -95)
                gh["look"] = kf(t, [(9, (-0.5, 0.9)), (9.8, (0.5, 0.9)), (10.5, (-0.5, 0.9)), (11, (0.3, 0.9))])
            elif t < 14.0:  # S5: face close-up, emotions, sleepy
                cam = (kf(t, [(11, 482), (14, 482)]), kf(t, [(11, 862), (14, 875)]), kf(t, [(11, 3.0), (14, 3.4)]))
                bl = kf(t, [(11, -100), (13.0, -100), (14.0, -80)])
                gh["held_book"] = (0, bl, 1.0, 1.0)
                gh["handL"] = (-26, bl + 5)
                gh["handR"] = (26, bl + 5)
                gh["look"] = kf(t, [(11, (0, 0.9)), (11.7, (0, 0.9)), (12.1, (0.6, -0.8)), (12.5, (0.0, -0.2)),
                                    (13.0, (0, 0.2))])
                gh["brow"] = kf(t, [(11.7, 0.0), (12.1, 0.6), (12.5, 1.0), (13.0, 0.0)])
                gh["perk"] = kf(t, [(12.2, 0.0), (12.5, 1.0), (13.0, 0.2)])
                surprise = 12.45 < t < 13.0
                gh["mouth"] = "o" if surprise else ("smile" if t < 12.45 else "soft")
                eye = kf(t, [(12.3, 1.0), (12.5, 1.15), (13.0, 1.0), (13.4, 0.45), (13.55, 0.7), (14.0, 0.0)])
                gh["eye"] = eye * (blink(t) if t < 12.3 else 1.0)
                gh["tilt"] = kf(t, [(13.0, 0.0), (14.0, 0.16)])
            else:  # S6: asleep, pull back
                cam = (kf(t, [(14, 470), (15.8, 360)]), kf(t, [(14, 860), (15.8, 650)]), kf(t, [(14, 2.0), (15.8, 1.0)]))
                gh["held_book"] = (0, -78, 1.0, 1.0)
                gh["handL"] = (-26, -74)
                gh["handR"] = (26, -74)
                gh["eye"] = 0.0
                gh["mouth"] = "soft"
                gh["sleep"] = True
                gh["tilt"] = 0.16 + 0.02 * math.sin(t * 2)
                st["zzz"] = 1.0
    st["cam"] = cam
    st["gh"] = gh
    return st


def draw_frame(t):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    st = state_at(t)
    cx, cy, z = st["cam"]
    ctx.save()
    ctx.translate(W / 2, H / 2)
    ctx.scale(z, z)
    ctx.translate(-cx, -cy)
    draw_soil(ctx)
    draw_surface(ctx, st["surface"], t)
    draw_room(ctx, t, st)
    draw_table(ctx, t, st)
    gh = st["gh"]
    grasshopper(ctx, gh, t)
    if st.get("pour"):
        # stream from spout to cup
        hx, hy = ik((-25, -160), gh["handL"], 40, 40, 1)[1]
        sx, sy = teapot_spout(gh["x"] + hx, gh["y"] + hy, st["pour_tilt"])
        ctx.set_source_rgba(0.72, 0.42, 0.18, 0.9)
        ctx.set_line_width(3.5)
        ctx.move_to(sx, sy)
        ctx.curve_to(sx - 2, sy + 10, 266, 935, 266 + math.sin(t * 30) * 0.8, 955)
        ctx.stroke()
    if st["blanket"]:
        blanket(ctx, gh["x"], st["blanket"][0], st["blanket"][1], t)
        # keep the book and hands above the blanket
        if gh["held_book"]:
            b = gh["held_book"]
            book(ctx, gh["x"] + b[0], gh["y"] + 30 + b[1], 1.0, b[3], b[4] if len(b) > 4 else -1)
            for key in ("handL", "handR"):
                hx, hy = gh[key]
                ellipse(ctx, gh["x"] + hx, gh["y"] + 30 + hy, 7, 7)
                fill_stroke(ctx, GREEN, OUTL, 2)
    if st["zzz"]:
        hx, hy = gh["x"] + 40, gh["y"] - 210
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        for i in range(3):
            ph = ((t - 14) * 0.7 + i / 3) % 1.0
            ctx.set_font_size(14 + ph * 18)
            ctx.set_source_rgba(1, 1, 1, math.sin(ph * math.pi) * 0.9)
            ctx.move_to(hx + ph * 50 + math.sin(ph * 6) * 6, hy - ph * 90)
            ctx.show_text("Z")
    ctx.restore()

    # warm grade + vignette
    ctx.set_source_rgba(1, 0.75, 0.4, 0.06)
    ctx.paint()
    g = cairo.RadialGradient(W / 2, H / 2, H * 0.3, W / 2, H / 2, H * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0.08, 0.03, 0, 0.55)
    ctx.set_source(g)
    ctx.paint()

    # fades and ending title
    dark = max(kf(t, [(0, 1.0), (0.5, 0.0)]), kf(t, [(14.9, 0.0), (15.7, 0.55)]))
    if dark > 0:
        ctx.set_source_rgba(0.05, 0.02, 0.0, dark)
        ctx.paint()
    ta = kf(t, [(15.0, 0.0), (15.6, 1.0)])
    if ta > 0:
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(46)
        for line, y in TITLE:
            ext = ctx.text_extents(line)
            x = W / 2 - ext.width / 2 - ext.x_bearing
            ctx.set_source_rgba(0, 0, 0, 0.5 * ta)
            ctx.move_to(x + 3, y + 3)
            ctx.show_text(line)
            ctx.set_source_rgba(1, 0.93, 0.75, ta)
            ctx.move_to(x, y)
            ctx.show_text(line)
    return surf


# ----------------------------------------------------------------- audio
def make_audio(path, sr=44100):
    n = int(DUR * sr)
    t = np.arange(n) / sr
    out = np.zeros(n)

    def tone(start, midi, dur, amp, box=True):
        f = 440 * 2 ** ((midi - 69) / 12)
        i0 = int(start * sr)
        i1 = min(n, i0 + int((dur + 1.5) * sr))
        tt = np.arange(i1 - i0) / sr
        env = np.exp(-tt * (2.6 if box else 0.7)) * np.minimum(1, tt / 0.005)
        if not box:
            env *= np.minimum(1, tt / 0.4)
        w = np.sin(TAU * f * tt) + (0.35 * np.sin(TAU * 2 * f * tt) + 0.12 * np.sin(TAU * 3 * f * tt) if box else 0)
        out[i0:i1] += amp * env * w

    beat = 0.5
    melody = [76, 79, 81, 79, 76, 74, 72, 74, 76, 76, 74, 72, 74, None, None, None,
              72, 76, 79, 77, 76, 74, 72, 71, 72, 74, 76, 74, 72, None, None, None]
    for i, m in enumerate(melody):
        if m:
            tone(i * beat, m, beat, 0.18)
    chords = [[48, 55, 64], [45, 52, 60], [41, 48, 57], [43, 50, 59],
              [48, 55, 64], [45, 52, 60], [41, 48, 57], [48, 55, 64]]
    for i, ch in enumerate(chords):
        for m in ch:
            tone(i * 2.0, m, 2.0, 0.06, box=False)
    rng = np.random.default_rng(1)
    noise = rng.standard_normal(n)
    # soft room ambience
    amb = np.convolve(noise, np.ones(60) / 60, mode="same") * 0.05
    out += amb
    # tea pouring 3.6 - 5.15 s
    spec = np.fft.rfft(noise)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    spec *= np.exp(-((freqs - 1800) / 900) ** 2)
    pour = np.fft.irfft(spec, n)
    pour /= np.abs(pour).max()
    env = np.clip((t - 3.6) / 0.15, 0, 1) * np.clip((5.15 - t) / 0.2, 0, 1)
    out += pour * env * 0.12 * (1 + 0.3 * np.sin(TAU * 7 * t))
    fade = np.clip(t / 0.4, 0, 1) * np.clip((DUR - t) / 1.0, 0, 1)
    out *= fade
    out /= np.abs(out).max() * 1.15
    data = (np.stack([out, out], axis=1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(data.tobytes())


def main():
    if "--still" in sys.argv:
        for ts in sys.argv[sys.argv.index("--still") + 1:]:
            draw_frame(float(ts)).write_to_png(f"still_{ts}.png")
        return
    make_audio("audio.wav")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", "audio.wav", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "160k", "-shortest",
         "-movflags", "+faststart", OUT],
        stdin=subprocess.PIPE)
    for i in range(NFRAMES):
        surf = draw_frame(i / FPS)
        proc.stdin.write(bytes(surf.get_data()))
    proc.stdin.close()
    proc.wait()
    print("done", OUT)


if __name__ == "__main__":
    main()
