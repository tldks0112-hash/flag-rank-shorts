"""Flag ranking countdown Shorts renderer.
Usage: python3 render.py episode.json out.mp4 [flags_dir]
Episode JSON: title_line1, title_line2, hook, unit, value_format, source, outro,
items (rank 1 first): [{code, name, value}]
"""
import io, json, math, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import cairosvg

W, H, FPS = 1080, 1920, 30
import os as _os
def _pick(*paths):
    for p_ in paths:
        if _os.path.exists(p_):
            return p_
    raise SystemExit("No usable font found: " + ", ".join(paths))
FONT = _pick("/usr/share/fonts/opentype/inter/Inter-Black.otf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
FONT_B = _pick("/usr/share/fonts/opentype/inter/Inter-Bold.otf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
BG_TOP, BG_BOT = (12, 16, 38), (30, 12, 48)
GOLD, SILVER, BRONZE = (255, 200, 40), (210, 215, 225), (215, 140, 70)
ACCENT = (80, 200, 255)

def f(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)

def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3

def fmt(v, mode, unit):
    if mode == "millions":
        return f"{v/1e6:.2f}M {unit}"
    if mode == "millions0":
        return f"{v/1e6:,.0f}M {unit}".strip()
    if mode == "usd_trillions":
        return f"${v/1e12:.2f}T"
    if mode == "decimal1":
        return f"{v:,.1f}{unit}"
    if mode == "auto":
        if v < 10:
            return f"{v:.2f} {unit}"
        return f"{v:,.0f} {unit}"
    if unit.endswith("s") and round(v) == 1:
        unit = unit[:-1]
    return f"{v:,.0f} {unit}".strip()

def load_flag(code, flags_dir, w, h):
    png = cairosvg.svg2png(url=f"{flags_dir}/{code}.svg", output_width=w, output_height=h)
    return Image.open(io.BytesIO(png)).convert("RGBA").resize((w, h))

def gradient():
    a = np.linspace(0, 1, H)[:, None, None]
    top, bot = np.array(BG_TOP), np.array(BG_BOT)
    img = (top * (1 - a) + bot * a).astype(np.uint8)
    return Image.fromarray(np.repeat(img, W, axis=1), "RGB")

# Safe zone: nothing important under TikTok/Shorts overlays
# (right-side action buttons, top tabs, bottom caption/username area).
SAFE_L, SAFE_R, SAFE_T, SAFE_B = 40, 880, 230, 1500
CX = (SAFE_L + SAFE_R) // 2

import random as _rnd
_SCR = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

def aurora_layer(ts, lw=108, lh=192):
    """Slow-moving aurora blobs (cheap: computed at low res, upscaled)."""
    yy, xx = np.mgrid[0:lh, 0:lw].astype(np.float32)
    out = np.zeros((lh, lw, 3), np.float32)
    blobs = [((40, 110, 220), 0.18, 0.30, 0.7), ((150, 60, 220), 0.23, 0.55, 1.1),
             ((40, 180, 200), 0.15, 0.80, 1.6)]
    for col, spd, by, ph in blobs:
        cx = lw * (0.5 + 0.38 * math.sin(ts * spd * 2 + ph))
        cy = lh * (by + 0.06 * math.sin(ts * spd * 3 + ph * 2))
        r2 = ((xx - cx) ** 2) / (lw * 0.45) ** 2 + ((yy - cy) ** 2) / (lh * 0.16) ** 2
        out += np.exp(-r2)[..., None] * np.array(col, np.float32)
    out = np.clip(out * 0.38, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB").resize((W, H), Image.BILINEAR)

def scramble(name, prog, seed):
    """Scramble-decode text: letters lock in left to right as prog goes 0->1."""
    if prog >= 1:
        return name
    r = _rnd.Random(seed + int(prog * 30))
    n_lock = int(len(name) * prog)
    return "".join(c if (i < n_lock or not c.isalpha()) else r.choice(_SCR)
                   for i, c in enumerate(name))

def confetti(seed, n=90):
    r = _rnd.Random(seed)
    cols = [(255, 200, 40), (80, 200, 255), (255, 90, 120), (140, 255, 160), (255, 255, 255)]
    return [(r.uniform(SAFE_L, SAFE_R), r.uniform(-500, 0), r.uniform(-60, 60), r.uniform(500, 900),
             r.choice(cols), r.uniform(8, 16), r.uniform(0, 6.28)) for _ in range(n)]

def main(ep_path, out_path, flags_dir):
    ep = json.load(open(ep_path))
    items = ep["items"]
    n = len(items)
    vmax = max(i["value"] for i in items)
    FW, FH = 88, 66
    flags = {i["code"]: load_flag(i["code"], flags_dir, FW, FH) for i in items}
    big_flag = load_flag(items[0]["code"], flags_dir, 560, 420)
    bg = gradient()

    # timeline (seconds) - fast pacing for retention, quick first motion
    intro = 0.8
    step = 1.25
    suspense = 1.6          # "Guess #1" pause before the reveal (comment bait)
    t_reveal = [None] * n   # index 0 = rank 1
    t = intro
    for r in range(n - 1, 0, -1):
        t_reveal[r] = t
        t += step
    t += suspense
    t_reveal[0] = t
    t_end_list = t + 2.2
    total = t_end_list + 1.9

    top_y = 500
    row_h = min(96, (1462 - top_y) // n)
    def row_y(rank_idx):
        return top_y + rank_idx * row_h

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", out_path + ".wav",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", out_path]

    make_audio(out_path + ".wav", t_reveal, total)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    nameX, valX = 232, SAFE_R - 12
    CONF = confetti(len(items[0]["name"]) * 31 + n)
    nframes = int(total * FPS)
    for fi in range(nframes):
        ts = fi / FPS
        img = Image.fromarray(np.minimum(255, np.asarray(bg, np.uint16) +
                                         np.asarray(aurora_layer(ts), np.uint16)).astype(np.uint8), "RGB")
        d = ImageDraw.Draw(img, "RGBA")

        # title
        d.text((CX, 290), ep["title_line1"], font=f(72), fill="white", anchor="mm")
        d.text((CX, 370), ep["title_line2"], font=f(72), fill=ACCENT, anchor="mm")
        pulse = 0.5 + 0.5 * math.sin(ts * 6)
        if ts < t_reveal[0]:
            guessing = ts >= t_reveal[0] - suspense
            txt = "Guess #1 in the comments!" if guessing else ep["hook"]
            col = (255, 120, 90) if guessing else (255, 220, 90)
            d.text((CX, 450), txt, font=f(44, True),
                   fill=col + (int(150 + 105 * pulse),), anchor="mm")

        # rows
        for r in range(n):
            y = row_y(r)
            hgt = row_h - 10
            rank_col = GOLD if r == 0 else SILVER if r == 1 else BRONZE if r == 2 else (150, 160, 190)
            d.rounded_rectangle((SAFE_L, y, SAFE_R, y + hgt), 18, fill=(255, 255, 255, 18))
            d.text((86, y + hgt // 2), f"#{r+1}", font=f(40), fill=rank_col, anchor="mm")
            tr = t_reveal[r]
            if ts < tr:
                d.text((CX + 40, y + hgt // 2), "?", font=f(48),
                       fill=(255, 255, 255, 70), anchor="mm")
                continue
            p = ease((ts - tr) / 0.4)
            off = int((1 - p) * 700)
            it = items[r]
            fl = flags[it["code"]]
            img.paste(fl, (132 + off, y + (hgt - FH) // 2), fl)
            d = ImageDraw.Draw(img, "RGBA")
            sp = min(1.0, (ts - tr) / 0.45)
            d.text((nameX + off, y + 28), scramble(it["name"], sp, r * 97), font=f(36), fill="white", anchor="lm")
            pb = ease((ts - tr - 0.1) / 0.7)
            bar_max = SAFE_R - 20 - nameX
            bw = int(bar_max * it["value"] / vmax * pb)
            if bw > 0:
                d.rounded_rectangle((nameX + off, y + 56, nameX + off + bw, y + 74), 9,
                                    fill=rank_col + (230,))
            d.text((valX + off, y + 28), fmt(it["value"] * pb, ep["value_format"], ep["unit"]),
                   font=f(32, True), fill=(220, 230, 255), anchor="rm")
            fl_a = max(0.0, 1 - (ts - tr) / 0.5)
            if fl_a > 0:
                d.rounded_rectangle((SAFE_L, y, SAFE_R, y + hgt), 18,
                                    outline=rank_col + (int(255 * fl_a),), width=5)

        # #1 celebration overlay
        if t_reveal[0] + 0.8 <= ts < t_end_list:
            a = ease((ts - t_reveal[0] - 0.8) / 0.35)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, int(175 * a)))
            img.paste(ov, (0, 0), ov)
            s = 0.8 + 0.2 * a
            bf = big_flag.resize((int(560 * s), int(420 * s)))
            img.paste(bf, (CX - bf.width // 2, 660 + int((420 - bf.height) / 2)), bf)
            # light sweep across the flag
            sw = (ts - t_reveal[0] - 0.9) / 0.6
            if 0 <= sw <= 1:
                band = Image.new("L", bf.size, 0)
                bd = ImageDraw.Draw(band)
                x0 = int(-bf.width * 0.4 + sw * bf.width * 1.6)
                bd.polygon([(x0, 0), (x0 + 90, 0), (x0 + 90 - 160, bf.height), (x0 - 160, bf.height)], fill=120)
                white = Image.new("RGBA", bf.size, (255, 255, 255, 255))
                white.putalpha(band)
                img.paste(white, (CX - bf.width // 2, 660 + int((420 - bf.height) / 2)), white)
            d = ImageDraw.Draw(img, "RGBA")
            # confetti burst
            tc = ts - t_reveal[0] - 0.8
            for (x, y0, vx, vy, col, sz, rot) in CONF:
                yy_ = y0 + vy * tc
                if 0 < yy_ < 1480:
                    xx_ = x + vx * tc + 18 * math.sin(tc * 5 + rot)
                    d.rectangle((xx_, yy_, xx_ + sz, yy_ + sz * 0.5), fill=col + (int(230 * a),))
            d.text((CX, 600), "#1", font=f(100), fill=GOLD + (int(255 * a),), anchor="mm")
            d.text((CX, 1170), items[0]["name"].upper(), font=f(84),
                   fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((CX, 1265), fmt(items[0]["value"], ep["value_format"], ep["unit"]),
                   font=f(52, True), fill=ACCENT + (int(255 * a),), anchor="mm")

        # outro
        if ts >= t_end_list:
            a = ease((ts - t_end_list) / 0.35)
            ov = Image.new("RGBA", (W, H), (8, 8, 20, int(225 * a)))
            img.paste(ov, (0, 0), ov)
            d = ImageDraw.Draw(img, "RGBA")
            lines = wrap(ep["outro"], 17)
            for k, ln in enumerate(lines):
                d.text((CX, 680 + k * 100), ln, font=f(74),
                       fill=(255, 255, 255, int(255 * a)), anchor="mm")
            yb = 680 + len(lines) * 100
            d.text((CX, yb + 30), "Comment below!", font=f(50, True),
                   fill=GOLD + (int(255 * a),), anchor="mm")
            pul = 1 + 0.04 * math.sin(ts * 8)
            bw_, bh_ = int(520 * pul), int(110 * pul)
            by = yb + 130
            d.rounded_rectangle((CX - bw_ // 2, by, CX + bw_ // 2, by + bh_), 55,
                                fill=(230, 33, 23, int(255 * a)))
            d.text((CX, by + bh_ // 2), "SUBSCRIBE", font=f(58), fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((CX, by + bh_ + 60), "New world ranking every few days", font=f(36, True),
                   fill=(255, 255, 255, int(200 * a)), anchor="mm")

        d.text((CX, 1490), ep["source"], font=f(24, True),
               fill=(255, 255, 255, 120), anchor="mm")
        proc.stdin.write(img.tobytes())

    proc.stdin.close()
    proc.wait()

def wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        if len(cur) + len(w_) + 1 > width and cur:
            lines.append(cur); cur = w_
        else:
            cur = (cur + " " + w_).strip()
    lines.append(cur)
    return lines

def make_audio(path, t_reveal, total, sr=44100):
    """Synthesized SFX only (no copyrighted music): whoosh+tick per reveal,
    rising tension before #1, chord hit on #1, soft pulse bed."""
    N = int(total * sr)
    out = np.zeros(N)
    tt = np.arange(N) / sr
    # soft pulse bed (kick-like thump every 0.5s)
    for k in np.arange(0, total, 0.5):
        i = int(k * sr); L = int(0.18 * sr)
        if i + L > N: break
        e = np.exp(-np.linspace(0, 8, L))
        fr = 55 + 60 * np.exp(-np.linspace(0, 10, L))
        out[i:i+L] += 0.35 * e * np.sin(2 * np.pi * np.cumsum(fr) / sr)
    def add(t0, sig):
        i = int(t0 * sr)
        j = min(N, i + len(sig))
        if i < N: out[i:j] += sig[: j - i]
    for r, t0 in enumerate(t_reveal):
        if r == 0:
            # riser before #1
            L = int(1.4 * sr)
            x = np.linspace(0, 1, L)
            fr = 200 + 900 * x ** 2
            riser = 0.12 * x * np.sin(2 * np.pi * np.cumsum(fr) / sr)
            add(t0 - 1.4, riser)
            L = int(1.6 * sr); x = np.arange(L) / sr
            chord = sum(np.sin(2 * np.pi * fq * x) for fq in (523.25, 659.25, 783.99, 1046.5))
            add(t0, 0.18 * chord * np.exp(-x * 2.2))
        else:
            L = int(0.25 * sr); x = np.arange(L) / sr
            noise = np.random.default_rng(r).standard_normal(L) * np.exp(-x * 18) * 0.15
            tone = np.sin(2 * np.pi * (880 + r * 40) * x) * np.exp(-x * 25) * 0.25
            add(t0, noise + tone)
    out /= max(1e-9, np.abs(out).max()) / 0.8
    data = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(data.tobytes())

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "flags")
