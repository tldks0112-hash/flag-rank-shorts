"""'Find the odd one out' puzzle Shorts renderer.
Usage: python3 render_odd.py SEED out.mp4
Each video: 3 levels (Easy / Medium / Hard), each a grid of look-alike
characters with exactly one different one, countdown, then reveal.
Fully procedural: the seed makes every episode unique.
"""
import math, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
# (common, odd) look-alike pairs, roughly easy -> hard
PAIRS_EASY = [("O", "Q"), ("E", "F"), ("C", "G"), ("M", "N"), ("P", "R"), ("V", "Y"), ("3", "8")]
PAIRS_MED = [("8", "B"), ("5", "S"), ("2", "Z"), ("m", "n"), ("b", "d"), ("u", "v"), ("6", "G")]
PAIRS_HARD = [("0", "O"), ("1", "I"), ("rn", "m"), ("vv", "w"), ("cl", "d"), ("q", "g"), ("h", "n")]
LEVELS = [("EASY", (6, 9), 5.0, (90, 220, 120)),
          ("MEDIUM", (8, 12), 6.0, (255, 190, 50)),
          ("HARD", (9, 14), 7.0, (255, 80, 90))]
BG1, BG2 = (14, 20, 44), (8, 40, 60)

def f(sz, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, sz)

def grad():
    a = np.linspace(0, 1, H)[:, None, None]
    g = (np.array(BG1) * (1 - a) + np.array(BG2) * a).astype(np.uint8)
    return Image.fromarray(np.repeat(g, W, axis=1), "RGB")

def ease(t):
    t = max(0.0, min(1.0, t)); return 1 - (1 - t) ** 3

def build(seed):
    rng = random.Random(seed)
    lv = []
    for (name, (cols, rows), secs, col), pool in zip(LEVELS, (PAIRS_EASY, PAIRS_MED, PAIRS_HARD)):
        common, odd = rng.choice(pool)
        pos = (rng.randrange(cols), rng.randrange(rows))
        lv.append(dict(name=name, cols=cols, rows=rows, secs=secs, color=col,
                       common=common, odd=odd, pos=pos))
    return lv

def main(seed, out):
    seed = int(seed)
    levels = build(seed)
    bg = grad()
    # timeline
    intro, reveal_t, gap = 1.8, 1.6, 0.4
    segs, t = [], intro
    for L in levels:
        segs.append((t, t + L["secs"], t + L["secs"] + reveal_t)); t += L["secs"] + reveal_t + gap
    outro_start = t; total = t + 2.6
    make_audio(out + ".wav", segs, total)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", out + ".wav",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    grid_top, grid_bot, margin = 470, 1640, 70
    for fi in range(int(total * FPS)):
        ts = fi / FPS
        img = bg.copy(); d = ImageDraw.Draw(img, "RGBA")
        d.text((W // 2, 150), "FIND THE", font=f(88), fill="white", anchor="mm")
        d.text((W // 2, 250), "ODD ONE OUT", font=f(96), fill=(255, 210, 60), anchor="mm")
        if ts < intro:
            a = ease(ts / 0.5)
            d.text((W // 2, 900), "Only 1% find", font=f(90), fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((W // 2, 1010), "all 3", font=f(90), fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((W // 2, 1150), "Ready?", font=f(70, True), fill=(80, 200, 255, int(255 * a)), anchor="mm")
        for i, (L, (s0, s1, s2)) in enumerate(zip(levels, segs)):
            if not (s0 <= ts < s2 + gap): continue
            d.text((W // 2, 360), f"LEVEL {i+1}  ·  {L['name']}", font=f(56, True), fill=L["color"], anchor="mm")
            cols, rows = L["cols"], L["rows"]
            cw = (W - 2 * margin) / cols; ch = (grid_bot - grid_top) / rows
            fs = int(min(cw, ch) * (0.78 if len(L["common"]) == 1 else 0.5))
            fnt = f(fs)
            pa = ease((ts - s0) / 0.3)
            for c in range(cols):
                for r in range(rows):
                    ch_ = L["odd"] if (c, r) == L["pos"] else L["common"]
                    x = margin + cw * (c + 0.5); y = grid_top + ch * (r + 0.5)
                    d.text((x, y), ch_, font=fnt, fill=(235, 240, 255, int(255 * pa)), anchor="mm")
            if ts < s1:
                # timer bar + seconds
                frac = 1 - (ts - s0) / L["secs"]
                d.rounded_rectangle((margin, 420, W - margin, 440), 10, fill=(255, 255, 255, 40))
                d.rounded_rectangle((margin, 420, margin + int((W - 2 * margin) * frac), 440), 10, fill=L["color"] + (255,))
                d.text((W // 2, 1730), str(math.ceil(s1 - ts)), font=f(110), fill="white", anchor="mm")
            else:
                c, r = L["pos"]; x = margin + cw * (c + 0.5); y = grid_top + ch * (r + 0.5)
                a = ease((ts - s1) / 0.35); rad = max(cw, ch) * (0.75 + 0.3 * (1 - a))
                d.ellipse((x - rad, y - rad, x + rad, y + rad), outline=(255, 70, 70, int(255 * a)), width=12)
                d.text((W // 2, 1730), f"It was \"{L['odd']}\"!", font=f(80), fill=(255, 220, 90, int(255 * a)), anchor="mm")
        if ts >= outro_start:
            a = ease((ts - outro_start) / 0.4)
            ov = Image.new("RGBA", (W, H), (6, 8, 20, int(230 * a))); img.paste(ov, (0, 0), ov)
            d = ImageDraw.Draw(img, "RGBA")
            for k, ln in enumerate(["How many", "did you get?"]):
                d.text((W // 2, 860 + k * 115), ln, font=f(96), fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((W // 2, 1150), "Comment 1, 2 or 3!", font=f(62, True), fill=(255, 210, 60, int(255 * a)), anchor="mm")
        p.stdin.write(img.tobytes())
    p.stdin.close(); p.wait()

def make_audio(path, segs, total, sr=44100):
    N = int(total * sr); out = np.zeros(N)
    def add(t0, sig):
        i = int(t0 * sr); j = min(N, i + len(sig))
        if 0 <= i < N: out[i:j] += sig[: j - i]
    for (s0, s1, s2) in segs:
        k = s0
        while k < s1 - 0.05:
            L = int(0.06 * sr); x = np.arange(L) / sr
            last = s1 - k <= 3.0
            add(k, (0.35 if last else 0.2) * np.sin(2 * np.pi * (1500 if last else 1000) * x) * np.exp(-x * 60))
            k += 1.0
        L = int(1.2 * sr); x = np.arange(L) / sr
        add(s1, 0.25 * sum(np.sin(2 * np.pi * fq * x) for fq in (659.25, 830.6, 987.8)) * np.exp(-x * 3))
    out /= max(1e-9, np.abs(out).max()) / 0.8
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
