#!/usr/bin/env python3
"""RouteOrRefund 44s demo video renderer.

Motion graphics rendered frame-by-frame with PIL and piped to ffmpeg
(H.264, 1920x1080, 30fps). Music bed is synthesized in-script (no external
audio). All on-screen numbers match ../ONCHAIN_PROOF.md exactly.

Render:  python3 video/render_video.py
Output:  video/route-or-refund-demo.mp4
Logos:   official assets in video/assets/ (see video/README.md for sources)
"""
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
OUT = os.path.join(HERE, "route-or-refund-demo.mp4")
W, H, FPS, DUR = 1920, 1080, 30, 44.0

BG = (10, 14, 23)
PANEL = (17, 24, 39)
PANEL2 = (15, 23, 42)
LINE = (38, 52, 82)
TEXT = (230, 237, 247)
MUTED = (147, 164, 189)
ACCENT = (124, 92, 255)
ACCENT2 = (0, 212, 166)
WARN = (255, 176, 32)
BAD = (255, 92, 122)
GOOD = (46, 230, 168)
RED = (220, 38, 38)
LIFI_BLUE = (92, 103, 255)
LIFI_PINK = (247, 194, 255)

FONT_DIR = "/usr/share/fonts/truetype/noto"
MONO_DIR = "/usr/share/fonts/truetype/dejavu"


def font(name, size):
    path = os.path.join(MONO_DIR if name.startswith("DejaVu") else FONT_DIR, name)
    return ImageFont.truetype(path, size)


F = {
    "huge": font("NotoSansDisplay-ExtraBold.ttf", 118),
    "h1": font("NotoSansDisplay-ExtraBold.ttf", 92),
    "h2": font("NotoSansDisplay-ExtraBold.ttf", 64),
    "h3": font("NotoSansDisplay-Bold.ttf", 44),
    "body": font("NotoSans-SemiBold.ttf", 36),
    "body_r": font("NotoSans-Regular.ttf", 34),
    "small": font("NotoSans-SemiBold.ttf", 27),
    "tiny": font("NotoSans-Regular.ttf", 23),
    "mono": font("DejaVuSansMono.ttf", 30),
    "mono_s": font("DejaVuSansMono.ttf", 24),
    "cap": font("NotoSans-Bold.ttf", 34),
    "num": font("NotoSansDisplay-ExtraBold.ttf", 76),
}

# ---------------------------------------------------------------- sprites
_cache = {}


SYMBOLS = set("✓✗→≤≥")
_sym_fonts = {}


def _segments(text, fnt):
    """Split text into (chunk, font) with DejaVu fallback for symbol glyphs
    that Noto Sans lacks (check/cross/arrow/inequalities)."""
    if fnt.size not in _sym_fonts:
        _sym_fonts[fnt.size] = ImageFont.truetype(
            os.path.join(MONO_DIR, "DejaVuSans-Bold.ttf"), fnt.size)
    sym = _sym_fonts[fnt.size]
    out, buf, cur = [], "", None
    for ch in text:
        f = sym if ch in SYMBOLS else fnt
        if cur is None or f is cur:
            buf += ch
            cur = f
        else:
            out.append((buf, cur))
            buf, cur = ch, f
    if buf:
        out.append((buf, cur))
    return out


def text_sprite(text, fnt, color):
    key = (text, fnt.path, fnt.size, color)
    if key not in _cache:
        d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        segs = _segments(text, fnt)
        widths = [d.textlength(chunk, font=f) for chunk, f in segs]
        ascent, descent = fnt.getmetrics()
        im = Image.new("RGBA", (int(sum(widths)) + 6, ascent + descent + 4), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        x = 2.0
        for (chunk, f), w in zip(segs, widths):
            dd.text((x, 2), chunk, font=f, fill=color + (255,), anchor="la")
            x += w
        _cache[key] = im
    return _cache[key]


def paste(frame, sprite, x, y, alpha=1.0):
    if alpha <= 0:
        return
    x, y = int(x), int(y)
    if alpha >= 0.999:
        frame.alpha_composite(sprite, (x, y))
    else:
        s = sprite.copy()
        a = s.getchannel("A").point(lambda v: int(v * alpha))
        s.putalpha(a)
        frame.alpha_composite(s, (x, y))


def draw_text(frame, text, fnt, color, x, y, alpha=1.0, anchor="l"):
    """anchor: l=left, c=center, r=right (x is that edge). Returns width."""
    s = text_sprite(text, fnt, color)
    if anchor == "c":
        x -= s.width // 2
    elif anchor == "r":
        x -= s.width
    paste(frame, s, x, y, alpha)
    return s.width


def text_w(text, fnt):
    return text_sprite(text, fnt, TEXT).width


def card_sprite(w, h, fill=PANEL, outline=LINE, radius=26, width=2):
    key = ("card", w, h, fill, outline, radius, width)
    if key not in _cache:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle(
            [width // 2, width // 2, w - width // 2 - 1, h - width // 2 - 1],
            radius=radius, fill=fill + (255,), outline=outline + (255,), width=width)
        _cache[key] = im
    return _cache[key]


def chip(frame, text, x, y, color, alpha=1.0, fnt=None):
    fnt = fnt or F["small"]
    w = text_w(text, fnt) + 44
    sprite_h = text_sprite(text, fnt, color).height
    h = sprite_h + 20
    paste(frame, card_sprite(w, h, fill=(13, 20, 36), outline=color, radius=h // 2), x, y, alpha)
    draw_text(frame, text, fnt, color, x + w // 2, y + (h - sprite_h) // 2, alpha, "c")
    return w


# ---------------------------------------------------------------- easing
def clamp01(v):
    return max(0.0, min(1.0, v))


def ease_out(v):
    v = clamp01(v)
    return 1 - (1 - v) ** 3


def ease_io(v):
    v = clamp01(v)
    return v * v * (3 - 2 * v)


def seg(t, start, dur=0.6):
    """0->1 eased progress of an element starting at `start`."""
    return ease_out((t - start) / dur)


def scene_alpha(t, start, end, fade=0.45):
    return clamp01(min((t - start) / fade, (end - t) / fade, 1.0))


def rise(t, start, dist=46, dur=0.6):
    return (1 - seg(t, start, dur)) * dist


# ---------------------------------------------------------------- background
def make_bg():
    im = Image.new("RGB", (W, H), BG)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(glow)
    d.ellipse([W - 900, -520, W + 300, 680], fill=(24, 17, 58))     # violet, top-right
    d.ellipse([-420, -260, 780, 940], fill=(0, 34, 29))              # teal, left
    d.ellipse([W // 2 - 500, H - 420, W // 2 + 700, H + 520], fill=(34, 9, 14))  # court red, bottom
    glow = glow.filter(ImageFilter.GaussianBlur(180))
    im = Image.fromarray(np.clip(np.asarray(im, np.int16) + np.asarray(glow, np.int16), 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for gx in range(120, W, 120):                                    # faint dot grid
        for gy in range(110, H, 120):
            d.ellipse([gx - 2, gy - 2, gx + 2, gy + 2], fill=(26, 36, 58))
    return im.convert("RGBA")


BG_IM = make_bg()


def load_logo(name, target_h):
    im = Image.open(os.path.join(ASSETS, name)).convert("RGBA")
    w = int(im.width * target_h / im.height)
    return im.resize((w, target_h), Image.LANCZOS)


LOGO_IC = load_logo("internet-court-logo.png", 62)          # official red wordmark
LOGO_GL = load_logo("genlayer-logo-white-crop.png", 62)     # official white logo
LOGO_LI = load_logo("lifi-logo-white-crop.png", 62)         # official white logo
LOGO_IC_BIG = load_logo("internet-court-logo.png", 84)
LOGO_GL_BIG = load_logo("genlayer-logo-white-crop.png", 84)
LOGO_LI_BIG = load_logo("lifi-logo-white-crop.png", 84)


def logo_row(frame, cx, y, alpha, big=False, gap=54):
    logos = [LOGO_IC_BIG, LOGO_GL_BIG, LOGO_LI_BIG] if big else [LOGO_IC, LOGO_GL, LOGO_LI]
    total = sum(l.width for l in logos) + gap * 2 + text_w("×", F["h3"]) * 2 + 36
    x = cx - total // 2
    for i, logo in enumerate(logos):
        paste(frame, logo, x, y, alpha)
        x += logo.width
        if i < 2:
            x += gap // 2
            draw_text(frame, "×", F["h3"], MUTED, x, y + 6, alpha)
            x += text_w("×", F["h3"]) + gap // 2 + 18


def caption(frame, text, alpha):
    if alpha <= 0:
        return
    w = text_w(text, F["cap"]) + 64
    paste(frame, card_sprite(w, 66, fill=(5, 8, 15), outline=(30, 42, 68), radius=18),
          (W - w) // 2, H - 104, alpha * 0.92)
    draw_text(frame, text, F["cap"], TEXT, W // 2, H - 104 + 14, alpha, "c")


def eyebrow(frame, text, x, y, alpha, color=ACCENT2, anchor="l"):
    draw_text(frame, text, F["small"], color, x, y, alpha, anchor)


# ---------------------------------------------------------------- scenes
def s_hook(fr, t):
    a = scene_alpha(t, 0, 4.6)
    if a <= 0:
        return
    logo_row(fr, W // 2, 92, a * seg(t, 0.15), big=False)
    lines = [
        ("An agent hired a router.", TEXT, 0.55),
        ("The router broke the mandate.", BAD, 1.45),
        ("Who decides the fee?", ACCENT2, 2.45),
    ]
    y = 300
    for text, color, start in lines:
        p = seg(t, start)
        draw_text(fr, text, F["h1"], color, W // 2, y + rise(t, start), a * p, "c")
        y += 128
    p = seg(t, 3.3)
    draw_text(fr, "RouteOrRefund — a mandate court for agent-to-agent routing",
              F["body"], MUTED, W // 2, y + 26 + rise(t, 3.3), a * p, "c")
    caption(fr, "Machine-speed money needs machine-speed adjudication.", a * seg(t, 0.8))


def mandate_rows():
    return [
        ("Route", "100 USDC · Base → Arbitrum · cheapest LI.FI route"),
        ("Total cost cap", "≤ 0.08%  (8 bps, spread + gas + fees)"),
        ("ETA cap", "≤ 60 seconds"),
        ("Worst-case output", "≥ 99.750000 USDC"),
        ("Executor fee escrow", "0.1 GEN locked in the Intelligent Contract"),
    ]


def s_mandate(fr, t):
    a = scene_alpha(t, 4.6, 10.2)
    if a <= 0:
        return
    lt = t - 4.6
    eyebrow(fr, "STEP 1 · THE MANDATE", 210, 108, a)
    draw_text(fr, "The principal sets the terms.", F["h2"], TEXT, 210, 152, a)
    cx, cy, cw, ch = 210, 268, 1500, 560
    paste(fr, card_sprite(cw, ch), cx, cy + rise(t, 4.8, 60), a * seg(t, 4.8))
    y = cy + 48
    for i, (k, v) in enumerate(mandate_rows()):
        p = seg(t, 5.15 + i * 0.55)
        yy = y + i * 102 + rise(t, 5.15 + i * 0.55, 26, 0.45)
        draw_text(fr, "✓", F["h3"], ACCENT2, cx + 52, yy - 4, a * p)
        draw_text(fr, k, F["small"], MUTED, cx + 116, yy + 4, a * p)
        draw_text(fr, v, F["body"], TEXT, cx + 560, yy - 2, a * p)
    caption(fr, "Natural-language mandate. Fee escrowed before the route runs.", a * seg(t, 5.2))


def s_quote(fr, t):
    a = scene_alpha(t, 10.2, 16.6)
    if a <= 0:
        return
    eyebrow(fr, "STEP 2 · THE EVIDENCE", 210, 108, a, color=LIFI_PINK)
    draw_text(fr, "The executor commits a real LI.FI quote.", F["h2"], TEXT, 210, 152, a)
    paste(fr, LOGO_LI, 1560, 118, a)
    cx, cy, cw, ch = 210, 268, 1500, 470
    paste(fr, card_sprite(cw, ch), cx, cy + rise(t, 10.4, 60), a * seg(t, 10.4))
    p = seg(t, 10.9, 1.1)
    out = 100 - 0.25 * p
    draw_text(fr, "Polymer Standard", F["h3"], TEXT, cx + 52, cy + 42, a * seg(t, 10.7))
    draw_text(fr, "tool: polymerStandard · fetched live from li.quest/v1/quote",
              F["small"], MUTED, cx + 52, cy + 104, a * seg(t, 10.9))
    draw_text(fr, f"100 USDC  →  {out:.6f} USDC", F["num"], TEXT, cx + 52, cy + 168, a)
    # comparison rows vs caps
    rows = [
        ("Total cost", "~25.2 bps", "cap 8 bps", False, 12.3),
        ("ETA", "1080 s", "cap 60 s", False, 13.1),
        ("Minimum output", "99.750000 USDC", "floor 99.750000", True, 13.9),
    ]
    y = cy + 300
    for i, (k, v, cap, ok, start) in enumerate(rows):
        pp = seg(t, start, 0.45)
        yy = y + i * 56
        draw_text(fr, "✓" if ok else "✗", F["body"], GOOD if ok else BAD, cx + 52, yy, a * pp)
        draw_text(fr, k, F["body"], MUTED, cx + 104, yy, a * pp)
        draw_text(fr, v, F["body"], TEXT, cx + 520, yy, a * pp)
        draw_text(fr, cap, F["small"], GOOD if ok else BAD, cx + 980, yy + 5, a * pp)
    p2 = seg(t, 14.8)
    chip(fr, "Evidence hash-bound on-chain · 55de72c2…", cx + 52, cy + ch + 34, ACCENT, a * p2)
    caption(fr, "Same route. Cost and ETA quietly breach the mandate.", a * seg(t, 11.0))


def s_dispute(fr, t):
    a = scene_alpha(t, 16.6, 20.2)
    if a <= 0:
        return
    eyebrow(fr, "STEP 3 · THE DISPUTE", W // 2, 150, a, color=WARN, anchor="c")
    # stamp
    p = seg(t, 17.0, 0.35)
    scale = 1.6 - 0.6 * p
    stamp = card_sprite(760, 150, fill=(40, 10, 18), outline=BAD, radius=20, width=5)
    sw, sh = int(760 * scale), int(150 * scale)
    paste(fr, stamp.resize((sw, sh), Image.LANCZOS), (W - sw) // 2, 300 - (sh - 150) // 2, a * p)
    draw_text(fr, "DISPUTE FILED", F["h1"], BAD, W // 2, 322, a * p, "c")
    lines = [
        "“Actual cost ~25.2 bps vs cap 8 bps.",
        "ETA 1080s vs cap 60s. Refund my executor fee.”",
    ]
    for i, line in enumerate(lines):
        pp = seg(t, 17.7 + i * 0.5)
        draw_text(fr, line, F["h3"], TEXT, W // 2, 540 + i * 68 + rise(t, 17.7 + i * 0.5, 24, 0.45), a * pp, "c")
    pp = seg(t, 18.8)
    draw_text(fr, "Only the principal can dispute. Only the executor can claim.",
              F["body"], MUTED, W // 2, 730, a * pp, "c")
    draw_text(fr, "Unrelated third-party attempts were rejected on-chain.",
              F["body"], MUTED, W // 2, 784, a * pp, "c")
    caption(fr, "The case goes to the Internet Court.", a * seg(t, 17.2))


def s_verdict(fr, t):
    a = scene_alpha(t, 20.2, 27.6)
    if a <= 0:
        return
    eyebrow(fr, "STEP 4 · THE VERDICT — GENLAYER VALIDATORS", 210, 108, a, color=ACCENT)
    paste(fr, LOGO_GL, 1490, 96, a)
    flags = [("cost", False), ("ETA", False), ("output", True), ("route", True)]
    x = 210
    for i, (name, ok) in enumerate(flags):
        p = seg(t, 20.7 + i * 0.5, 0.4)
        label = f"{'✓' if ok else '✗'} {name}"
        w = chip(fr, label, x, 196 + rise(t, 20.7 + i * 0.5, 30, 0.4), GOOD if ok else BAD, a * p, F["body"])
        x += w + 26
    p = seg(t, 22.9, 0.5)
    draw_text(fr, "PARTIAL_BREACH", F["huge"], WARN, 210, 300 + rise(t, 22.9, 40, 0.5), a * p)
    p = seg(t, 23.6, 0.5)
    draw_text(fr, "75% refund to the principal", F["h2"], TEXT, 210, 452, a * p)
    draw_text(fr, "Validators must agree on verdict, refund % and every flag.",
              F["body"], MUTED, 210, 548, a * seg(t, 24.1))
    # split bar
    bx, by, bw, bh = 210, 640, 1500, 84
    paste(fr, card_sprite(bw, bh, fill=(13, 20, 36), radius=18), bx, by, a * seg(t, 24.4))
    fill = ease_io(clamp01((t - 24.7) / 1.4))
    d = ImageDraw.Draw(fr)
    if fill > 0:
        d.rounded_rectangle([bx + 4, by + 4, bx + 4 + (bw * 0.75 - 8) * fill, by + bh - 5],
                            radius=14, fill=ACCENT2 + (255,))
        if fill > 0.72:
            d.rounded_rectangle([bx + bw * 0.75 + 4, by + 4,
                                 bx + bw * 0.75 + 4 + (bw * 0.25 - 8) * clamp01((fill - 0.72) / 0.28),
                                 by + bh - 5], radius=14, fill=ACCENT + (255,))
    p = seg(t, 25.6)
    draw_text(fr, "0.075 GEN → principal", F["body"], (6, 40, 32), bx + 36, by + 22, a * p)
    draw_text(fr, "0.025 GEN → executor", F["small"], TEXT, bx + bw - 28, by + 27, a * seg(t, 26.1), "r")
    draw_text(fr, "Escrow split settled on-chain · adjudication tx FINALIZED",
              F["small"], MUTED, 210, by + bh + 30, a * seg(t, 26.3))
    caption(fr, "GenLayer decides the money. Deterministic code moves it.", a * seg(t, 21.0))


def s_compliant(fr, t):
    a = scene_alpha(t, 27.6, 33.6)
    if a <= 0:
        return
    eyebrow(fr, "THE OTHER CASE · SAME ROUTE, HONEST CAPS", 210, 108, a, color=GOOD)
    draw_text(fr, "Meet the mandate, keep the fee.", F["h2"], TEXT, 210, 152, a)
    cx, cy, cw, ch = 210, 268, 1500, 470
    paste(fr, card_sprite(cw, ch), cx, cy + rise(t, 27.8, 60), a * seg(t, 27.8))
    rows = [
        ("Mandate caps", "cost ≤ 1.26% · ETA ≤ 36 min · output ≥ 99.750000 USDC"),
        ("LI.FI evidence", "Polymer Standard · 99.750000 USDC · ETA 1080 s · ~25.2 bps"),
        ("Criterion flags", "✓ cost   ✓ ETA   ✓ output   ✓ route"),
    ]
    for i, (k, v) in enumerate(rows):
        p = seg(t, 28.3 + i * 0.6)
        yy = cy + 52 + i * 92
        draw_text(fr, k, F["small"], MUTED, cx + 52, yy + 6, a * p)
        draw_text(fr, v, F["body"], TEXT, cx + 420, yy, a * p)
    p = seg(t, 30.3, 0.5)
    draw_text(fr, "COMPLIANT · 0% refund", F["h2"], GOOD, cx + 52, cy + 314, a * p)
    draw_text(fr, "Executor paid the full 0.1 GEN fee.", F["body"], TEXT, cx + 52, cy + 404, a * seg(t, 30.9))
    caption(fr, "Not a refund machine — a court. Both verdicts FINALIZED on-chain.", a * seg(t, 28.4))


def s_how(fr, t):
    a = scene_alpha(t, 33.6, 38.6)
    if a <= 0:
        return
    eyebrow(fr, "WHY IT NEEDS BOTH", W // 2, 150, a, anchor="c")
    steps = [
        ("LI.FI", "real route\nevidence", LIFI_BLUE),
        ("Hash-bound", "evidence judged =\nevidence committed", ACCENT),
        ("GenLayer jury", "validators judge\nmandate vs evidence", ACCENT),
        ("Escrow split", "verdict moves\nthe fee on-chain", ACCENT2),
    ]
    bw, bh, gap = 380, 300, 44
    total = bw * 4 + gap * 3
    x = (W - total) // 2
    for i, (title, body, color) in enumerate(steps):
        p = seg(t, 34.0 + i * 0.55, 0.5)
        xx = x + i * (bw + gap)
        yy = 280 + rise(t, 34.0 + i * 0.55, 54, 0.5)
        paste(fr, card_sprite(bw, bh), xx, yy, a * p)
        d = ImageDraw.Draw(fr)
        d.rounded_rectangle([xx + 34, yy + 36, xx + 94, yy + 46], radius=5, fill=color + (255,))
        draw_text(fr, title, F["h3"], TEXT, xx + 34, yy + 72, a * p)
        for j, line in enumerate(body.split("\n")):
            draw_text(fr, line, F["small"], MUTED, xx + 34, yy + 146 + j * 42, a * p)
        if i < 3:
            draw_text(fr, "→", F["h2"], MUTED, xx + bw + 2, yy + 108, a * seg(t, 34.3 + i * 0.55))
    p = seg(t, 36.4)
    draw_text(fr, "Remove GenLayer: no court.  Remove LI.FI: no evidence.",
              F["h3"], TEXT, W // 2, 690 + rise(t, 36.4, 30, 0.5), a * p, "c")
    caption(fr, "Reproducible: public repo, agent skill, live demo interface.", a * seg(t, 34.6))


def s_close(fr, t):
    a = scene_alpha(t, 38.6, 44.0, fade=0.5)
    if a <= 0:
        return
    if t > 43.55:  # hold last frame fully opaque for clean ending
        a = 1.0
    p = seg(t, 38.9, 0.7)
    draw_text(fr, "RouteOrRefund", F["huge"], TEXT, W // 2, 168 + rise(t, 38.9, 44, 0.7), a * p, "c")
    p = seg(t, 39.5)
    draw_text(fr, "Route it right, or refund the fee.", F["h3"], ACCENT2, W // 2, 330, a * p, "c")
    logo_row(fr, W // 2, 452, a * seg(t, 40.1), big=True)
    p = seg(t, 40.8)
    draw_text(fr, "Internet Court × LI.FI × GenLayer — Partner Demo Lab",
              F["body"], MUTED, W // 2, 600, a * p, "c")
    p = seg(t, 41.4)
    draw_text(fr, "Contract (GenLayer Studionet)", F["small"], MUTED, W // 2, 676, a * p, "c")
    draw_text(fr, "0xB191fb1936FE0615d0C6CbFfeC657aF488819ebd", F["mono"], TEXT, W // 2, 716, a * p, "c")
    p = seg(t, 42.0)
    draw_text(fr, "Escrow is Studionet test GEN. The LI.FI quote is hash-bound evidence;",
              F["tiny"], MUTED, W // 2, 806, a * p, "c")
    draw_text(fr, "the underlying swap is not executed with real funds in this demo.",
              F["tiny"], MUTED, W // 2, 842, a * p, "c")


SCENES = [s_hook, s_mandate, s_quote, s_dispute, s_verdict, s_compliant, s_how, s_close]


def render_frame(t):
    fr = BG_IM.copy()
    # slow drifting accent dot (subtle motion in negative space)
    d = ImageDraw.Draw(fr)
    for i in range(3):
        x = (t * (26 + i * 14) + i * 640) % (W + 200) - 100
        y = 120 + i * 420 + 40 * math.sin(t * 0.7 + i * 2.1)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(70, 90, 140, 160))
    for scene in SCENES:
        scene(fr, t)
    # progress bar
    d = ImageDraw.Draw(fr)
    d.rectangle([0, 0, W, 5], fill=(24, 34, 56, 255))
    d.rectangle([0, 0, int(W * t / DUR), 5], fill=ACCENT2 + (255,))
    return fr.convert("RGB")


# ---------------------------------------------------------------- audio
def synth_music(path):
    """Self-generated ambient pad: Am – F – C – G, soft pulse, fades."""
    sr = 44100
    n = int(sr * DUR)
    t = np.arange(n) / sr
    chords = [[110.0, 220.0, 261.63, 329.63],      # Am
              [87.31, 174.61, 220.0, 261.63],       # F
              [130.81, 196.0, 261.63, 329.63],      # C
              [98.0, 196.0, 246.94, 293.66]]        # G
    audio = np.zeros(n)
    bar = DUR / 8.0
    for i in range(8):
        start, end = int(i * bar * sr), int(min((i + 1) * bar, DUR) * sr)
        seg_t = t[start:end] - i * bar
        env = np.minimum(1, seg_t / 0.8) * np.minimum(1, (bar - seg_t) / 0.8)
        for f in chords[i % 4]:
            audio[start:end] += env * (0.055 * np.sin(2 * np.pi * f * seg_t)
                                       + 0.018 * np.sin(2 * np.pi * 2 * f * seg_t))
    # gentle heartbeat pulse each second
    for s in range(int(DUR)):
        i0 = int(s * sr)
        seg_t = t[i0:i0 + sr // 2] - s
        audio[i0:i0 + sr // 2] += 0.05 * np.exp(-seg_t * 14) * np.sin(2 * np.pi * 55 * seg_t)
    fade = np.minimum(1, t / 1.2) * np.minimum(1, (DUR - t) / 2.0)
    audio = np.clip(audio * fade, -0.9, 0.9)
    stereo = np.stack([audio, audio * 0.96], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def main():
    music = os.path.join(HERE, ".music.wav")
    synth_music(music)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", music,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", "-preset", "medium",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
        OUT,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(FPS * DUR)
    for i in range(total):
        frame = render_frame(i / FPS)
        proc.stdin.write(frame.tobytes())
        if i % 150 == 0:
            print(f"frame {i}/{total}", flush=True)
    proc.stdin.close()
    proc.wait()
    os.remove(music)
    if proc.returncode != 0:
        sys.exit(f"ffmpeg failed: {proc.returncode}")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
