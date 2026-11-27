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
FONT = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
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

def main(ep_path, out_path, flags_dir):
    ep = json.load(open(ep_path))
    items = ep["items"]
    n = len(items)
    vmax = max(i["value"] for i in items)
    flags = {i["code"]: load_flag(i["code"], flags_dir, 128, 96) for i in items}
    big_flag = load_flag(items[0]["code"], flags_dir, 640, 480)
    bg = gradient()

    # timeline (seconds)
    intro = 1.6
    step = 1.7
    suspense = 1.4          # extra pause before #1
    t_reveal = [None] * n   # index 0 = rank 1
    t = intro
    for r in range(n - 1, 0, -1):
        t_reveal[r] = t
        t += step
    t += suspense
    t_reveal[0] = t
    t_end_list = t + 2.6
    total = t_end_list + 2.4

    top_y, row_h = 470, 128
    def row_y(rank_idx):
        return top_y + rank_idx * row_h

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", out_path + ".wav",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", out_path]

    make_audio(out_path + ".wav", t_reveal, total)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    nframes = int(total * FPS)
    for fi in range(nframes):
        ts = fi / FPS
        img = bg.copy()
        d = ImageDraw.Draw(img, "RGBA")

        # title
        d.text((W // 2, 150), ep["title_line1"], font=f(84), fill="white", anchor="mm")
        d.text((W // 2, 245), ep["title_line2"], font=f(84), fill=ACCENT, anchor="mm")
        pulse = 0.5 + 0.5 * math.sin(ts * 6)
        if ts < t_reveal[0]:
            d.text((W // 2, 345), ep["hook"], font=f(52, True),
                   fill=(255, 220, 90, int(150 + 105 * pulse)), anchor="mm")

        # rows
        for r in range(n):
            y = row_y(r)
            rank_col = GOLD if r == 0 else SILVER if r == 1 else BRONZE if r == 2 else (150, 160, 190)
            d.rounded_rectangle((40, y, W - 40, y + row_h - 16), 22, fill=(255, 255, 255, 18))
            d.text((100, y + (row_h - 16) // 2), f"#{r+1}", font=f(54), fill=rank_col, anchor="mm")
            tr = t_reveal[r]
            if ts < tr:
                d.text((W // 2 + 60, y + (row_h - 16) // 2), "?", font=f(60),
                       fill=(255, 255, 255, 70), anchor="mm")
                continue
            p = ease((ts - tr) / 0.45)
            off = int((1 - p) * 700)
            it = items[r]
            fl = flags[it["code"]]
            img.paste(fl, (170 + off, y + 8), fl)
            d = ImageDraw.Draw(img, "RGBA")
            d.text((325 + off, y + 32), it["name"], font=f(46), fill="white", anchor="lm")
            # bar
            pb = ease((ts - tr - 0.15) / 0.8)
            bar_max = W - 40 - 325 - 30
            bw = int(bar_max * it["value"] / vmax * pb)
            if bw > 0:
                d.rounded_rectangle((325 + off, y + 68, 325 + off + bw, y + 96), 12,
                                    fill=rank_col + (230,))
            d.text((W - 70 + off, y + 32), fmt(it["value"] * pb, ep["value_format"], ep["unit"]),
                   font=f(38, True), fill=(220, 230, 255), anchor="rm")
            # flash on new reveal
            fl_a = max(0.0, 1 - (ts - tr) / 0.5)
            if fl_a > 0:
                d.rounded_rectangle((40, y, W - 40, y + row_h - 16), 22,
                                    outline=rank_col + (int(255 * fl_a),), width=6)

        # #1 celebration overlay
        if t_reveal[0] + 0.9 <= ts < t_end_list:
            a = ease((ts - t_reveal[0] - 0.9) / 0.4)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, int(170 * a)))
            img.paste(ov, (0, 0), ov)
            d = ImageDraw.Draw(img, "RGBA")
            s = 0.8 + 0.2 * a
            bf = big_flag.resize((int(640 * s), int(480 * s)))
            img.paste(bf, ((W - bf.width) // 2, 640), bf)
            d = ImageDraw.Draw(img, "RGBA")
            d.text((W // 2, 560), "#1", font=f(110), fill=GOLD + (int(255 * a),), anchor="mm")
            d.text((W // 2, 1230), items[0]["name"].upper(), font=f(96),
                   fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((W // 2, 1330), fmt(items[0]["value"], ep["value_format"], ep["unit"]),
                   font=f(56, True), fill=ACCENT + (int(255 * a),), anchor="mm")

        # outro
        if ts >= t_end_list:
            a = ease((ts - t_end_list) / 0.4)
            ov = Image.new("RGBA", (W, H), (8, 8, 20, int(225 * a)))
            img.paste(ov, (0, 0), ov)
            d = ImageDraw.Draw(img, "RGBA")
            lines = wrap(ep["outro"], 18)
            for k, ln in enumerate(lines):
                d.text((W // 2, 860 + k * 110), ln, font=f(84),
                       fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((W // 2, 860 + len(lines) * 110 + 60), "Comment below!", font=f(56, True),
                   fill=GOLD + (int(255 * a),), anchor="mm")
            # subscribe CTA (pulsing red button)
            pul = 1 + 0.04 * math.sin(ts * 8)
            bw_, bh_ = int(560 * pul), int(120 * pul)
            by = 860 + len(lines) * 110 + 200
            d.rounded_rectangle(((W - bw_) // 2, by, (W + bw_) // 2, by + bh_), 60,
                                fill=(230, 33, 23, int(255 * a)))
            d.text((W // 2, by + bh_ // 2), "SUBSCRIBE", font=f(64), fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((W // 2, by + bh_ + 70), "New world ranking every few days", font=f(40, True),
                   fill=(255, 255, 255, int(200 * a)), anchor="mm")

        d.text((W // 2, H - 60), ep["source"], font=f(30, True),
               fill=(255, 255, 255, 110), anchor="mm")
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
