#!/usr/bin/env python3
"""Redraws the Kenney input-prompt glyphs as vectors at an integer multiple of
the 16 px cell grid, for the Controls screen's hi-res atlas.

The 16 px pixel art cannot survive a 1080p/4K window (the quad is ~72/~144 px
there) and both neural and filtered upscales of it were rejected in print
(see tools/HUD_AUDIT.md 3.1): legends like TAB/SHIFT blur and the button
colours drift. This tool keeps the exact cell layout of
tools/build_input_glyphs.py (same picks, same light/dark columns, same wide
spans) but draws every family procedurally -- rounded key caps, pills, rings,
block arrows and TTF legends -- with the palette sampled off the vendored
Kenney tilemap, so colours match the pixel set the game shipped with.

Output: <out>/input_glyphs_hd.png (256*scale x 512*scale) plus an optional
preview sheet. The game loads it optionally (pc_input_glyphs_apply.c) and
falls back to the 1x pixel atlas when absent.

Usage:
  python3 build_input_glyphs_hd.py --scale 8 --out <dir> [--preview <png>]
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
import build_input_glyphs as B  # noqa: E402  (GLYPHS/pack: the cell layout)

TILE = 16
ATLAS_COLS = 8
ATLAS_ROWS = 32
SS = 4  # supersample; the sheet is box-filtered down to the target scale

# Palette sampled off tools/kenney_input_prompts_pixel/tilemap_packed.png
# (dominant colours of the key-cap, mouse, d-pad and face-button tiles).
OUT = (67, 74, 95, 255)      # outline / dark ink
LIT = (220, 225, 231, 255)   # light fill, dark-variant ink
MID = (149, 154, 177, 255)   # bevel / shadow / light-variant symbol ink
DFIL = (120, 128, 154, 255)  # dark fill
HI = (255, 255, 255, 255)    # highlight
INK = (112, 116, 133, 255)   # light key-cap legend ink
CYAN = (44, 197, 246, 255)
ORANGE = (255, 189, 32, 255)
GREEN = (104, 213, 60, 255)
RED = (252, 59, 69, 255)
MAGENTA = (243, 116, 227, 255)
BLUE = (95, 171, 255, 255)
XGREEN = (182, 213, 60, 255)
XGREEN_D = (136, 171, 20, 255)
XRED = (232, 62, 58, 255)
XRED_D = (168, 32, 36, 255)
XYELLOW = (255, 189, 32, 255)
XYELLOW_D = (196, 138, 8, 255)
XCYN = (44, 197, 246, 255)
XCYN_D = (10, 140, 182, 255)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/DejaVu Sans Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


class Ctx(object):
    """Draws in 16-unit cell space on a supersampled RGBA canvas."""

    def __init__(self, w_units, scale):
        self.k = scale * SS
        self.img = Image.new("RGBA", (int(w_units * self.k), int(16 * self.k)),
                             (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.fonts = {}

    def px(self, box):
        x0, y0, x1, y1 = box
        return [x0 * self.k, y0 * self.k, x1 * self.k, y1 * self.k]

    def rrect(self, box, r, fill=None, outline=None, width=1.0):
        self.d.rounded_rectangle(self.px(box), radius=r * self.k, fill=fill,
                                 outline=outline, width=int(width * self.k))

    def rect(self, box, fill):
        self.d.rectangle(self.px(box), fill=fill)

    def poly(self, pts, fill=None, outline=None, width=1.0):
        p = [(x * self.k, y * self.k) for x, y in pts]
        self.d.polygon(p, fill=fill, outline=outline,
                       width=int(width * self.k) if outline else 0)

    def line(self, pts, fill, width=1.2):
        p = [(x * self.k, y * self.k) for x, y in pts]
        self.d.line(p, fill=fill, width=int(width * self.k))

    def circle(self, box, fill=None, outline=None, width=1.0):
        self.d.ellipse(self.px(box), fill=fill, outline=outline,
                       width=int(width * self.k) if outline else 0)

    def arc(self, box, a0, a1, fill, width=1.2):
        self.d.arc(self.px(box), a0, a1, fill=fill, width=int(width * self.k))

    def font(self, size_units):
        key = round(size_units, 2)
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(FONT_PATH, int(size_units * self.k))
        return self.fonts[key]

    def text(self, s, cx, cy, max_w, max_h, fill):
        """Centres a legend at (cx, cy), shrinking to fit the box."""
        size = max_h * 1.38
        f = self.font(size)
        l, t, r, b = self.d.textbbox((0, 0), s, font=f)
        w = (r - l) / self.k
        h = (b - t) / self.k
        if w > max_w and w > 0:
            size = size * max_w / w
            f = self.font(size)
            l, t, r, b = self.d.textbbox((0, 0), s, font=f)
            w = (r - l) / self.k
            h = (b - t) / self.k
        x = cx * self.k - (l + r) / 2.0
        y = cy * self.k - (t + b) / 2.0
        self.d.text((x, y), s, font=f, fill=fill)

    def finish(self, scale):
        return self.img.resize((self.img.width // SS, self.img.height // SS),
                               Image.BOX)


def arrow(ctx, direction, tip, half, length, fill):
    """Block arrow: triangle head at `tip`, shaft `length` units behind it."""
    tx, ty = tip
    if direction == "up":
        head = [(tx, ty), (tx - half, ty + half), (tx + half, ty + half)]
        shaft = (tx - half * 0.45, ty + half * 0.8, tx + half * 0.45, ty + half + length)
    elif direction == "down":
        head = [(tx, ty), (tx - half, ty - half), (tx + half, ty - half)]
        shaft = (tx - half * 0.45, ty - half - length, tx + half * 0.45, ty - half * 0.8)
    elif direction == "left":
        head = [(tx, ty), (tx + half, ty - half), (tx + half, ty + half)]
        shaft = (tx + half * 0.8, ty - half * 0.45, tx + half + length, ty + half * 0.45)
    else:
        head = [(tx, ty), (tx - half, ty - half), (tx - half, ty + half)]
        shaft = (tx - half - length, ty - half * 0.45, tx - half * 0.8, ty + half * 0.45)
    ctx.poly(head, fill=fill)
    ctx.rect(shaft, fill)


def keycap(ctx, wide, dark, legend=None, symbol=None, arrow_dir=None, page=False):
    w = 30.0 if wide else 14.0
    fill = DFIL if dark else LIT
    ink = LIT if dark else INK
    ctx.rrect((1, 1, 1 + w, 14), 2.6, fill=OUT)
    ctx.rrect((3, 3, w - 1, 13), 1.6, fill=MID)
    ctx.rect((4, 3, w - 2, 10), fill=fill)
    if not dark:
        ctx.rect((4, 10, w - 2, 11), fill=HI)
    cx = 1 + w / 2.0
    if symbol == "space":
        ctx.rect((cx - 3, 7.6, cx + 3, 8.9), fill=ink)
        ctx.rect((cx - 3, 6.2, cx - 2.1, 8.9), fill=ink)
        ctx.rect((cx + 2.1, 6.2, cx + 3, 8.9), fill=ink)
    elif symbol == "enter":
        ctx.line([(cx + 3.4, 4.4), (cx + 3.4, 7.6), (cx - 2.6, 7.6)], ink, 1.3)
        arrow(ctx, "left", (cx - 4.2, 7.6), 1.9, 1.6, ink)
    elif symbol == "backspace":
        ctx.line([(cx - 1.6, 7.2), (cx + 4.0, 7.2)], ink, 1.3)
        arrow(ctx, "left", (cx - 3.6, 7.2), 2.0, 1.6, ink)
    elif arrow_dir:
        if page:
            ctx.text("PAGE", cx - 2.2, 6.6, w - 10, 5.0, ink)
            arrow(ctx, arrow_dir, _page_tip(arrow_dir, cx), 1.7, 1.2, ink)
        else:
            arrow(ctx, arrow_dir, _key_tip(arrow_dir, cx), 2.5, 2.0, ink)
    elif legend:
        ctx.text(legend, cx, 6.5, w - 6.5, 5.0, ink)


def _key_tip(direction, cx):
    return {"up": (cx, 3.6), "down": (cx, 9.6), "left": (cx - 3.4, 6.6),
            "right": (cx + 3.4, 6.6)}[direction]


def _page_tip(direction, cx):
    return {"up": (cx + 3.6, 4.6), "down": (cx + 3.6, 8.8)}[direction]


def mouse(ctx, dark, hl=None, wheel=None):
    fill = DFIL if dark else LIT
    ctx.rrect((2, 0, 14, 16), 5.6, fill=OUT)
    ctx.rrect((3.6, 1.6, 12.4, 14.4), 4.4, fill=fill)
    ctx.line([(8, 2.2), (8, 7.4)], MID, 1.1)
    if hl == "left":
        ctx.rrect((3.9, 1.9, 7.7, 7.2), 3.2, fill=CYAN)
    elif hl == "right":
        ctx.rrect((8.3, 1.9, 12.1, 7.2), 3.2, fill=CYAN)
    elif hl == "middle":
        ctx.rrect((6.7, 3.0, 9.3, 8.0), 1.3, fill=CYAN)
    if wheel == "up":
        ctx.rrect((6.8, 3.8, 9.2, 8.2), 1.2, fill=CYAN)
        arrow(ctx, "up", (8, 0.2), 2.0, 0.0, ORANGE)
    elif wheel == "down":
        ctx.rrect((6.8, 3.4, 9.2, 7.8), 1.2, fill=CYAN)
        arrow(ctx, "down", (8, 12.6), 2.0, 0.0, ORANGE)


def dpad(ctx, dark, direction, psc=False):
    fill = DFIL if dark else LIT
    if psc:
        boxes = {"up": (5, 0, 11, 6.4), "down": (5, 9.6, 11, 16),
                 "left": (0, 5, 6.4, 11), "right": (9.6, 5, 16, 11)}
        for name, box in boxes.items():
            ctx.rrect(box, 1.6, fill=OUT)
            x0, y0, x1, y1 = box
            ctx.rrect((x0 + 1.4, y0 + 1.4, x1 - 1.4, y1 - 1.4), 1.0, fill=fill)
        tips = {"up": (8, 1.5), "down": (8, 14.5), "left": (1.5, 8), "right": (14.5, 8)}
        arrow(ctx, direction, tips[direction], 1.6, 1.0, CYAN)
        return
    ctx.rrect((4, 0, 12, 16), 2.0, fill=OUT)
    ctx.rrect((0, 4, 16, 12), 2.0, fill=OUT)
    ctx.rrect((5.4, 1.4, 10.6, 14.6), 1.2, fill=fill)
    ctx.rrect((1.4, 5.4, 14.6, 10.6), 1.2, fill=fill)
    tips = {"up": (8, 1.4), "down": (8, 14.6), "left": (1.4, 8), "right": (14.6, 8)}
    arrow(ctx, direction, tips[direction], 2.4, 2.2, CYAN)


def stick(ctx, dark, direction=None, label="L"):
    fill = DFIL if dark else LIT
    ink = LIT if dark else MID
    ctx.circle((1.8, 2.6, 14.2, 15.0), fill=OUT)
    ctx.circle((3.4, 4.2, 12.6, 13.4), fill=fill)
    if not dark:
        ctx.arc((3.9, 4.7, 12.1, 12.9), 110, 200, HI, 0.7)
    ctx.text(label, 8, 8.8, 6, 5.4, ink)
    if direction:
        tips = {"up": (8, 0.4), "down": (8, 15.6), "left": (0.6, 8.8), "right": (15.4, 8.8)}
        arrow(ctx, direction, tips[direction], 1.8, 0.0, ORANGE)


def ring_button(ctx, dark, inner=None):
    ctx.circle((1.8, 1.8, 14.2, 14.2), fill=OUT)
    ctx.circle((3.4, 3.4, 12.6, 12.6), fill=inner if inner else (DFIL if dark else LIT))
    if not dark and inner is None:
        ctx.arc((3.9, 3.9, 12.1, 12.1), 110, 200, HI, 0.7)


def ps_face(ctx, dark, shape):
    colour = {"triangle": GREEN, "circle": RED, "square": MAGENTA, "cross": BLUE}[shape]
    ring_button(ctx, dark)
    if shape == "triangle":
        ctx.poly([(8, 4.8), (5.0, 10.6), (11.0, 10.6)], outline=colour, width=1.5)
    elif shape == "circle":
        ctx.circle((5.1, 5.0, 10.9, 10.8), outline=colour, width=1.5)
    elif shape == "square":
        ctx.poly([(5.3, 5.2), (10.7, 5.2), (10.7, 10.6), (5.3, 10.6)], outline=colour, width=1.5)
    else:
        ctx.line([(5.6, 5.4), (10.4, 10.4)], colour, 1.6)
        ctx.line([(10.4, 5.4), (5.6, 10.4)], colour, 1.6)


def parallelogram(ctx, dark, start=False):
    fill = DFIL if dark else LIT
    if start:
        outer = [(2.5, 1), (9.5, 1), (13.5, 14), (6.5, 14)]
        inner = [(4.0, 2.6), (8.4, 2.6), (11.6, 12.4), (7.2, 12.4)]
    else:
        outer = [(6.5, 1), (13.5, 1), (9.5, 14), (2.5, 14)]
        inner = [(7.6, 2.6), (12.0, 2.6), (8.8, 12.4), (4.4, 12.4)]
    ctx.poly(outer, fill=OUT)
    ctx.poly(inner, fill=fill)
    if not dark:
        ctx.poly([(inner[0][0], inner[0][1]), (inner[1][0], inner[1][1]),
                  (inner[1][0] - 0.5, 4.2), (inner[0][0] - 0.5, 4.2)], fill=HI)


def icon_bars(ctx, dark):
    ink = LIT if dark else INK
    for y in (5.2, 7.3, 9.4):
        ctx.rect((5.0, y, 11.0, y + 1.3), fill=ink)


def icon_share(ctx, dark):
    ink = LIT if dark else INK
    ctx.line([(8, 4.2), (8, 8.0)], ink, 1.3)
    arrow(ctx, "up", (8, 3.2), 1.9, 0.0, ink)
    ctx.line([(5.4, 7.0), (5.4, 10.6), (10.6, 10.6), (10.6, 7.0)], ink, 1.3)


def icon_view(ctx, dark):
    ink = LIT if dark else INK
    ctx.poly([(6.6, 4.4), (11.4, 4.4), (11.4, 9.2), (6.6, 9.2)], outline=ink, width=1.2)
    ctx.poly([(4.6, 6.4), (9.4, 6.4), (9.4, 11.2), (4.6, 11.2)], outline=ink, width=1.2)


def xbox_face(ctx, dark, letter, col, cold):
    ctx.circle((1.8, 1.8, 14.2, 14.2), fill=OUT)
    if dark:
        ctx.circle((3.4, 3.4, 12.6, 12.6), fill=DFIL)
        ctx.text(letter, 8, 8.0, 7, 6.0, col)
    else:
        ctx.circle((3.4, 3.4, 12.6, 12.6), fill=col)
        ctx.arc((3.4, 3.4, 12.6, 12.6), 20, 160, cold, 1.4)
        ctx.text(letter, 8, 8.0, 7, 6.0, cold)


def trigger(ctx, dark, legend):
    fill = DFIL if dark else LIT
    ink = LIT if dark else INK
    ctx.rrect((1, 1, 15, 14), 4.6, fill=OUT)
    ctx.rrect((2.4, 2.4, 13.6, 9.8), 3.2, fill=fill)
    ctx.rrect((3.0, 10.6, 13.0, 12.4), 0.9, fill=MID if not dark else OUT)
    if not dark:
        ctx.rect((4.6, 3.0, 11.4, 3.7), fill=HI)
    ctx.text(legend, 8, 6.4, 8.4, 4.6, ink)


def bumper(ctx, dark, legend):
    fill = DFIL if dark else LIT
    ink = LIT if dark else INK
    ctx.rrect((0.6, 3.0, 15.4, 13.4), 3.8, fill=OUT)
    ctx.rrect((1.8, 4.2, 14.2, 11.4), 2.8, fill=fill)
    if not dark:
        ctx.rect((3.4, 4.6, 12.6, 5.4), fill=HI)
    ctx.text(legend, 8, 8.0, 9.5, 4.6, ink)


def nin_shoulder(ctx, dark, legend):
    fill = DFIL if dark else LIT
    ink = LIT if dark else INK
    ctx.rrect((2.6, 0.8, 13.6, 14.0), 2.6, fill=OUT)
    ctx.rrect((3.8, 2.0, 12.4, 12.0), 1.6, fill=fill)
    if not dark:
        ctx.rect((4.6, 2.5, 11.6, 3.2), fill=HI)
    ctx.text(legend, 8.1, 7.0, 6.5, 5.4, ink)


KEY_LEGENDS = {
    "IG_KEY_ESC": "ESC", "IG_KEY_TAB": "TAB", "IG_KEY_SHIFT": "SHIFT",
    "IG_KEY_CTRL": "CTRL", "IG_KEY_ALT": "ALT", "IG_KEY_CAPS": "CAPS",
    "IG_KEY_DELETE": "DEL", "IG_KEY_INSERT": "INSERT", "IG_KEY_HOME": "HOME",
    "IG_KEY_END": "END", "IG_KEY_PRINT": "PRINT", "IG_KEY_SCROLL": "SCROLL",
    "IG_KEY_PAUSE": "PAUSE", "IG_KEY_NUMLOCK": "NUM",
    "IG_KEY_F1": "F1", "IG_KEY_F2": "F2", "IG_KEY_F3": "F3", "IG_KEY_F4": "F4",
    "IG_KEY_F5": "F5", "IG_KEY_F6": "F6", "IG_KEY_F7": "F7", "IG_KEY_F8": "F8",
    "IG_KEY_F9": "F9", "IG_KEY_F10": "F10", "IG_KEY_F11": "F11", "IG_KEY_F12": "F12",
    "IG_KEY_MINUS": "-", "IG_KEY_PLUS": "+", "IG_KEY_EQUALS": "=",
    "IG_KEY_LBRACKET": "[", "IG_KEY_RBRACKET": "]", "IG_KEY_BACKSLASH": "\\",
    "IG_KEY_APOSTROPHE": "'", "IG_KEY_SEMICOLON": ";", "IG_KEY_ASTERISK": "*",
    "IG_KEY_GRAVE": "`", "IG_KEY_COMMA": ",", "IG_KEY_PERIOD": ".",
    "IG_KEY_SLASH": "/",
}
BUMPERS = {"IG_PS_L1": "L1", "IG_PS_R1": "R1", "IG_XBOX_LB": "LB",
           "IG_XBOX_RB": "RB", "IG_DECK_L1": "L1", "IG_DECK_R1": "R1"}
TRIGGERS = {"IG_PS_L2": "L2", "IG_PS_R2": "R2", "IG_XBOX_LT": "LT",
            "IG_XBOX_RT": "RT", "IG_NIN_ZL": "ZL", "IG_NIN_ZR": "ZR",
            "IG_DECK_L2": "L2", "IG_DECK_R2": "R2"}
KEY_SYMBOLS = {"IG_KEY_SPACE": "space", "IG_KEY_ENTER": "enter",
               "IG_KEY_BACKSPACE": "backspace"}
KEY_ARROWS = {"IG_KEY_UP": "up", "IG_KEY_DOWN": "down", "IG_KEY_LEFT": "left",
              "IG_KEY_RIGHT": "right"}
PAGE_ARROWS = {"IG_KEY_PAGEUP": "up", "IG_KEY_PAGEDOWN": "down"}


def render(name, dark, wide, scale):
    ctx = Ctx(32 if wide else 16, scale)
    n = name
    if n in KEY_SYMBOLS:
        keycap(ctx, wide, dark, symbol=KEY_SYMBOLS[n])
    elif n in KEY_ARROWS:
        keycap(ctx, wide, dark, arrow_dir=KEY_ARROWS[n])
    elif n in PAGE_ARROWS:
        keycap(ctx, wide, dark, page=True, arrow_dir=PAGE_ARROWS[n])
    elif n in KEY_LEGENDS:
        keycap(ctx, wide, dark, legend=KEY_LEGENDS[n])
    elif n in BUMPERS:
        bumper(ctx, dark, BUMPERS[n])
    elif n in TRIGGERS:
        trigger(ctx, dark, TRIGGERS[n])
    elif n.startswith("IG_KEY_"):
        keycap(ctx, wide, dark, legend=n[7:])
    elif n == "IG_MOUSE":
        mouse(ctx, dark)
    elif n == "IG_MOUSE_LEFT":
        mouse(ctx, dark, hl="left")
    elif n == "IG_MOUSE_RIGHT":
        mouse(ctx, dark, hl="right")
    elif n == "IG_MOUSE_MIDDLE":
        mouse(ctx, dark, hl="middle")
    elif n == "IG_MOUSE_WHEEL_UP":
        mouse(ctx, dark, wheel="up")
    elif n == "IG_MOUSE_WHEEL_DOWN":
        mouse(ctx, dark, wheel="down")
    elif n == "IG_PAD_EMPTY":
        ring_button(ctx, dark)
    elif n.startswith("IG_PSC_DPAD_"):
        dpad(ctx, dark, n[12:].lower(), psc=True)
    elif n.startswith("IG_DPAD_"):
        dpad(ctx, dark, n[8:].lower())
    elif n.startswith("IG_LS_"):
        stick(ctx, dark, n[6:].lower())
    elif n == "IG_L3":
        stick(ctx, dark, label="L")
    elif n == "IG_R3":
        stick(ctx, dark, label="R")
    elif n == "IG_PSC_SELECT":
        parallelogram(ctx, dark, False)
    elif n == "IG_PSC_START":
        parallelogram(ctx, dark, True)
    elif n == "IG_PS_SHARE":
        ring_button(ctx, dark)
        icon_share(ctx, dark)
    elif n in ("IG_PS_OPTIONS", "IG_XBOX_MENU", "IG_DECK_MENU"):
        ring_button(ctx, dark)
        icon_bars(ctx, dark)
    elif n in ("IG_XBOX_VIEW", "IG_DECK_VIEW"):
        ring_button(ctx, dark)
        icon_view(ctx, dark)
    elif n in ("IG_PS_TRIANGLE", "IG_PS_CIRCLE", "IG_PS_SQUARE", "IG_PS_CROSS"):
        ps_face(ctx, dark, n[6:].lower())
    elif n in ("IG_XBOX_A", "IG_XBOX_B", "IG_XBOX_X", "IG_XBOX_Y"):
        letter = n[8:]
        col, cold = {"A": (XGREEN, XGREEN_D), "B": (XRED, XRED_D),
                     "X": (XCYN, XCYN_D), "Y": (XYELLOW, XYELLOW_D)}[letter]
        xbox_face(ctx, dark, letter, col, cold)
    elif n in ("IG_NIN_A", "IG_NIN_B", "IG_NIN_X", "IG_NIN_Y"):
        ring_button(ctx, dark)
        ctx.text(n[7:], 8, 8.0, 7, 6.0, LIT if dark else MID)
    elif n in ("IG_NIN_L", "IG_NIN_R"):
        nin_shoulder(ctx, dark, n[7:])
    elif n == "IG_NIN_MINUS":
        ring_button(ctx, dark)
        ctx.rect((5.0, 7.3, 11.0, 8.7), fill=LIT if dark else MID)
    elif n == "IG_NIN_PLUS":
        ring_button(ctx, dark)
        ink = LIT if dark else MID
        ctx.rect((5.0, 7.3, 11.0, 8.7), fill=ink)
        ctx.rect((7.3, 5.0, 8.7, 11.0), fill=ink)
    elif n in ("IG_DECK_A", "IG_DECK_B", "IG_DECK_X", "IG_DECK_Y"):
        what = n[8:]
        col = {"A": XGREEN, "B": XRED, "X": XCYN, "Y": XYELLOW}[what]
        ring_button(ctx, dark, inner=DFIL)
        ctx.text(what, 8, 8.0, 7, 6.0, MID if dark else col)
    else:
        sys.exit("no vector renderer for " + n)
    return ctx.finish(scale)


def build(scale, preview_path=None):
    placed = B.pack()
    cell = TILE * scale
    atlas = Image.new("RGBA", (ATLAS_COLS * 2 * cell, ATLAS_ROWS * cell), (0, 0, 0, 0))
    for name, _light, _dark, wide, col, row in placed:
        for variant, off in ((False, 0), (True, ATLAS_COLS)):
            g = render(name, variant, wide, scale)
            atlas.alpha_composite(g, ((col + off) * cell, row * cell))
    if preview_path:
        preview(placed, atlas, scale, preview_path)
    return placed, atlas


def preview(placed, atlas, scale, path):
    cell = TILE * scale
    sc = max(1, 96 // cell)
    pad = 8
    label_w = 130
    cols = 2
    span_cell = cell * sc
    entry_w = label_w + 2 * (2 * span_cell) + 3 * pad
    entry_h = span_cell + pad
    rows = (len(placed) + cols - 1) // cols
    img = Image.new("RGBA", (cols * entry_w, rows * entry_h + pad), (70, 80, 100, 255))
    d = ImageDraw.Draw(img)
    for i, (name, _l, _dk, wide, col, row) in enumerate(placed):
        ex = (i % cols) * entry_w
        ey = (i // cols) * entry_h + pad
        span = (2 if wide else 1) * cell
        d.text((ex + pad, ey + 10), name[3:], fill="white")
        for v, off in enumerate((0, ATLAS_COLS)):
            c = atlas.crop(((col + off) * cell, row * cell,
                            (col + off) * cell + span, row * cell + cell))
            if sc != 1:
                c = c.resize((span * sc, cell * sc), Image.LANCZOS)
            img.alpha_composite(c, (ex + label_w + v * (2 * span_cell + pad), ey))
    img.convert("RGB").save(path)


def main():
    scale = 8
    out = None
    preview_path = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--scale":
            scale = int(args[i + 1]); i += 2
        elif args[i] == "--out":
            out = args[i + 1]; i += 2
        elif args[i] == "--preview":
            preview_path = args[i + 1]; i += 2
        else:
            sys.exit("usage: build_input_glyphs_hd.py [--scale N] [--out DIR] [--preview PNG]")
    if out is None and preview_path is None:
        sys.exit("nothing to do: pass --out and/or --preview")
    global FONT_PATH
    FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
    if FONT_PATH is None:
        sys.exit("no bold TTF found; expected one of: " + ", ".join(FONT_CANDIDATES))
    placed, atlas = build(scale, preview_path)
    if out:
        os.makedirs(out, exist_ok=True)
        atlas.save(os.path.join(out, "input_glyphs_hd.png"))
        print("wrote %s (%dx%d, %d glyphs)" % (
            os.path.join(out, "input_glyphs_hd.png"), atlas.width, atlas.height,
            len(placed)))


FONT_PATH = None

if __name__ == "__main__":
    main()
