"""Flag ranking countdown Shorts renderer (v2).
Usage: python3 render.py episode.json out.mp4 [flags_dir]

Episode JSON:
  title_line1, title_line2   short title (fallback when no question)
  question (optional)        hook question pinned at the top, e.g.
                             "Which country has the most millionaires?"
  unit, value_format, source, outro
  items (rank 1 first): [{code, name, value, note?}]
    note (optional): short twist callout shown on that reveal, e.g. "Beats China!"

v2 changes (from competitor analysis, 2026-11-29):
  - big question hook pinned on top from frame 0 (no sound needed to get it)
  - spotlight panel: each reveal shows a big flag + world map with the country
    highlighted (map Shorts dominate the niche's outliers)
  - synthesized background beat (100 BPM, royalty-free, made in code);
    every reveal lands on a beat, #3/#2 slow down, beat drops out for "Guess #1"
  - optional "note" twist callout (pattern interrupt mid-video)
  - outro = comment prompt over the finished board, last 0.4s blends back to
    frame 0 so the Short loops seamlessly
"""
import io, json, math, os, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import cairosvg

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))

def _pick(*paths):
    for p_ in paths:
        if os.path.exists(p_):
            return p_
    raise SystemExit("No usable font found: " + ", ".join(paths))
FONT = _pick("/usr/share/fonts/opentype/inter/Inter-Black.otf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
FONT_B = _pick("/usr/share/fonts/opentype/inter/Inter-Bold.otf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
BG_TOP, BG_BOT = (12, 16, 38), (30, 12, 48)
GOLD, SILVER, BRONZE = (255, 200, 40), (210, 215, 225), (215, 140, 70)
ACCENT = (80, 200, 255)
HOT = (255, 110, 80)

_fc = {}
def f(size, bold=False):
    k = (size, bold)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FONT_B if bold else FONT, size)
    return _fc[k]

def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3

def back(t):
    """ease-out-back (small overshoot) for pop-ins"""
    t = max(0.0, min(1.0, t)); c = 1.7
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2

def fmt(v, mode, unit):
    if mode == "millions":
        return f"{v/1e6:.2f}M {unit}"
    if mode == "millions0":
        return f"{v/1e6:,.0f}M {unit}".strip()
    if mode == "usd_trillions":
        return f"${v/1e12:.2f}T"
    if mode == "usd_billions":
        return f"${v:,.1f}B"
    if mode == "usd2":
        return f"${v:,.2f}"
    if mode == "usd":
        return f"${v:,.0f}"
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

def rounded(img, r):
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, img.width - 1, img.height - 1), r, fill=255)
    out = img.copy(); out.putalpha(m)
    return out

def gradient():
    a = np.linspace(0, 1, H)[:, None, None]
    top, bot = np.array(BG_TOP), np.array(BG_BOT)
    img = (top * (1 - a) + bot * a).astype(np.uint8)
    return Image.fromarray(np.repeat(img, W, axis=1), "RGB")

# Safe zone: nothing important under TikTok/Shorts overlays
SAFE_L, SAFE_R, SAFE_T, SAFE_B = 40, 880, 230, 1500
CX = (SAFE_L + SAFE_R) // 2

_SCR = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

def aurora_layer(ts, lw=108, lh=192):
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
    if prog >= 1:
        return name
    r = random.Random(seed + int(prog * 30))
    n_lock = int(len(name) * prog)
    return "".join(c if (i < n_lock or not c.isalpha()) else r.choice(_SCR)
                   for i, c in enumerate(name))

def confetti(seed, n=90):
    r = random.Random(seed)
    cols = [(255, 200, 40), (80, 200, 255), (255, 90, 120), (140, 255, 160), (255, 255, 255)]
    return [(r.uniform(SAFE_L, SAFE_R), r.uniform(-500, 0), r.uniform(-60, 60), r.uniform(500, 900),
             r.choice(cols), r.uniform(8, 16), r.uniform(0, 6.28)) for _ in range(n)]

def wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        if len(cur) + len(w_) + 1 > width and cur:
            lines.append(cur); cur = w_
        else:
            cur = (cur + " " + w_).strip()
    lines.append(cur)
    return lines

def text_fit(d, xy, s, size, max_w, **kw):
    """Draw text, shrinking the font until it fits max_w."""
    while size > 20 and d.textlength(s, font=f(size, kw.get("bold", False))) > max_w:
        size -= 2
    bold = kw.pop("bold", False)
    d.text(xy, s, font=f(size, bold), **kw)

# ---------------- world map ----------------
LAT_T, LAT_B = 80.0, -56.0

class WorldMap:
    def __init__(self, w):
        self.data = json.load(open(os.path.join(HERE, "assets", "world.json")))
        self.w = w
        self.h = int(w * (LAT_T - LAT_B) / 360)
        self.base = Image.new("RGBA", (w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(self.base)
        for c in self.data.values():
            for ring in c["p"]:
                d.polygon([self.xy(x, y) for x, y in ring], fill=(120, 135, 175, 120))

    def xy(self, lon, lat):
        return ((lon + 180) / 360 * self.w, (LAT_T - lat) / (LAT_T - LAT_B) * self.h)

    def key(self, code):
        code = code.lower()
        return code if code in self.data else code.split("-")[0]

    def highlighted(self, code, col):
        img = self.base.copy()
        k = self.key(code)
        if k in self.data:
            glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            for ring in self.data[k]["p"]:
                pts = [self.xy(x, y) for x, y in ring]
                gd.polygon(pts, fill=col + (255,), outline=(255, 255, 255, 255))
                if len(pts) > 2:
                    gd.line(pts + [pts[0]], fill=(255, 255, 255, 255), width=2)
            img.alpha_composite(glow)
        return img

    def center(self, code):
        k = self.key(code)
        return self.xy(*self.data[k]["c"]) if k in self.data else None

# ---------------- timeline ----------------
BPM = 100
BEAT = 60 / BPM

def timeline(n):
    t = BEAT                       # first reveal on beat 2 (title punch is the first motion)
    t_rev = [None] * n
    for r in range(n - 1, 0, -1):
        t_rev[r] = t
        t += BEAT * (3 if r <= 2 else 2)   # #3 and #2 hold longer (climax pacing)
    t_guess = t
    t_rev[0] = t + BEAT * 4        # beat drops out, "Guess #1"
    t_outro = t_rev[0] + BEAT * 5
    total = t_outro + BEAT * 5
    return t_rev, t_guess, t_outro, total

LOOP_BLEND = 0.4

def main(ep_path, out_path, flags_dir):
    ep = json.load(open(ep_path))
    items = ep["items"]
    n = len(items)
    vmax = max(i["value"] for i in items)
    t_rev, t_guess, t_outro, total = timeline(n)

    FW, FH = 64, 48
    SFW, SFH = 300, 225
    flags = {i["code"]: load_flag(i["code"], flags_dir, FW, FH) for i in items}
    sflags = {i["code"]: rounded(load_flag(i["code"], flags_dir, SFW, SFH), 14) for i in items}
    big_flag = load_flag(items[0]["code"], flags_dir, 520, 390)

    MAPW = 500
    wm = WorldMap(MAPW)
    rank_col = lambda r: GOLD if r == 0 else SILVER if r == 1 else BRONZE if r == 2 else (120, 200, 255)
    maps = {r: wm.highlighted(items[r]["code"], rank_col(r)) for r in range(n)}
    big_map = wm.highlighted(items[0]["code"], GOLD).resize((560, int(wm.h * 560 / MAPW)))
    bg = gradient()

    question = ep.get("question") or f'{ep["title_line1"]} {ep["title_line2"]}'
    q_lines = wrap(question.upper(), 20)[:3]
    q_size = 66 if len(q_lines) <= 2 else 56

    # layout
    SP_T, SP_B = 455, 905          # spotlight panel
    LIST_T = 925
    row_h = (1478 - LIST_T) // n
    row_y = lambda r: LIST_T + r * row_h
    FLAG_X, FLAG_Y = 62, 560
    MAP_X, MAP_Y = SAFE_R - MAPW - 10, 560 + (SFH - wm.h) // 2

    wav = out_path + ".wav"
    make_audio(wav, t_rev, t_guess, t_outro, total,
               [r for r in range(n) if items[r].get("note")])
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-af", "acompressor=threshold=-22dB:ratio=4:attack=5:release=80:makeup=2,volume=12dB,alimiter=limit=0.7", "-ar", "44100",
           "-c:a", "aac", "-b:a", "160k", "-shortest", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    CONF = confetti(len(items[0]["name"]) * 31 + n)

    def current(ts):
        """index of the item in the spotlight (latest revealed, before #1)"""
        cur = None
        for r in range(n - 1, 0, -1):
            if ts >= t_rev[r]:
                cur = r
        return cur

    def draw_frame(ts, loop_frame=False):
        img = Image.fromarray(np.minimum(255, np.asarray(bg, np.uint16) +
                                         np.asarray(aurora_layer(ts), np.uint16)).astype(np.uint8), "RGB")
        d = ImageDraw.Draw(img, "RGBA")
        beat_ph = (ts / BEAT) % 1
        bump = 1 + 0.035 * math.exp(-beat_ph * 6) if t_guess > ts or ts >= t_rev[0] else 1

        # --- pinned question hook (first motion: punch-in at t=0)
        pi = back(ts / 0.35) if not loop_frame else 1
        for k, ln in enumerate(q_lines):
            sz = max(10, int(q_size * (0.6 + 0.4 * pi) * bump))
            y = 300 + k * (q_size + 8) - (len(q_lines) - 1) * (q_size + 8) // 2
            col = (255, 255, 255) if k < len(q_lines) - 1 else (255, 220, 70)
            text_fit(d, (CX, y), ln, sz, SAFE_R - SAFE_L, fill=col, anchor="mm",
                     stroke_width=6, stroke_fill=(5, 5, 15))

        # --- spotlight panel
        d.rounded_rectangle((SAFE_L, SP_T, SAFE_R, SP_B), 28, fill=(255, 255, 255, 16),
                            outline=(255, 255, 255, 40), width=2)
        cur = None if loop_frame else current(ts)
        guessing = (not loop_frame) and t_guess <= ts < t_rev[0]
        if cur is None and not guessing:
            img.paste(wm.base, (MAP_X, MAP_Y), wm.base)
            d = ImageDraw.Draw(img, "RGBA")
            d.rounded_rectangle((FLAG_X, FLAG_Y, FLAG_X + SFW, FLAG_Y + SFH), 14, fill=(255, 255, 255, 25))
            pul = 0.5 + 0.5 * math.sin(ts * 7)
            d.text((FLAG_X + SFW // 2, FLAG_Y + SFH // 2), "?", font=f(150),
                   fill=(255, 255, 255, int(120 + 100 * pul)), anchor="mm")
            d.text((CX, 505), f"TOP {n}", font=f(56), fill=ACCENT, anchor="mm")
            d.text((CX, 850), "Wait for #1...", font=f(46, True),
                   fill=(255, 220, 90, int(160 + 95 * pul)), anchor="mm")
        elif guessing:
            img.paste(wm.base, (MAP_X, MAP_Y), wm.base)
            d = ImageDraw.Draw(img, "RGBA")
            pul = 0.5 + 0.5 * math.sin(ts * 10)
            d.rounded_rectangle((FLAG_X, FLAG_Y, FLAG_X + SFW, FLAG_Y + SFH), 14,
                                fill=GOLD + (int(40 + 40 * pul),), outline=GOLD + (200,), width=4)
            d.text((FLAG_X + SFW // 2, FLAG_Y + SFH // 2), "#1", font=f(120), fill=GOLD, anchor="mm")
            d.text((CX, 505), "WHO IS #1?", font=f(60), fill=GOLD, anchor="mm")
            d.text((CX, 850), "Guess in the comments!", font=f(48, True),
                   fill=HOT + (int(170 + 85 * pul),), anchor="mm")
            # countdown 3-2-1 on the map
            left = t_rev[0] - ts
            num = int(math.ceil(left / (BEAT * 4 / 3)))
            if 1 <= num <= 3:
                d.text((MAP_X + MAPW // 2, MAP_Y + wm.h // 2), str(num), font=f(130),
                       fill=(255, 255, 255, 230), anchor="mm", stroke_width=6, stroke_fill=(5, 5, 15))
        else:
            it = items[cur]; age = ts - t_rev[cur]
            p = back(age / 0.3)
            col = rank_col(cur)
            # map + pulsing ring
            img.paste(maps[cur], (MAP_X, MAP_Y), maps[cur])
            d = ImageDraw.Draw(img, "RGBA")
            c = wm.center(it["code"])
            if c:
                cx_, cy_ = MAP_X + c[0], MAP_Y + c[1]
                for k in range(2):
                    rr = 10 + ((age * 1.6 + k * 0.5) % 1) * 46
                    al = int(255 * (1 - ((age * 1.6 + k * 0.5) % 1)))
                    d.ellipse((cx_ - rr, cy_ - rr, cx_ + rr, cy_ + rr), outline=(255, 255, 255, al), width=4)
                d.ellipse((cx_ - 7, cy_ - 7, cx_ + 7, cy_ + 7), fill=col + (255,))
            # flag pop
            sw, sh = max(2, int(SFW * p)), max(2, int(SFH * p))
            fl = sflags[it["code"]].resize((sw, sh))
            img.paste(fl, (FLAG_X + (SFW - sw) // 2, FLAG_Y + (SFH - sh) // 2), fl)
            d = ImageDraw.Draw(img, "RGBA")
            name = scramble(it["name"].upper(), min(1, age / 0.4), cur * 97)
            d.text((SAFE_L + 30, 507), f"#{cur+1}", font=f(64), fill=col, anchor="lm")
            text_fit(d, (SAFE_L + 160, 507), name, 60, SAFE_R - SAFE_L - 180, fill="white", anchor="lm")
            pv = ease(age / 0.6)
            d.text((CX, 822), fmt(it["value"] * pv, ep["value_format"], ep["unit"]),
                   font=f(54), fill=ACCENT, anchor="mm")
            if it.get("note") and age > 0.25:
                na = ease((age - 0.25) / 0.2)
                s = it["note"]
                tw = d.textlength(s, font=f(34, True)) + 50
                d.rounded_rectangle((CX - tw / 2, 858, CX + tw / 2, 894), 17, fill=HOT + (int(240 * na),))
                d.text((CX, 876), s, font=f(30, True), fill=(255, 255, 255, int(255 * na)), anchor="mm")

        # --- ranking board
        for r in range(n):
            y = row_y(r); hgt = row_h - 8
            rc = rank_col(r) if r < 3 else (150, 160, 190)
            d.rounded_rectangle((SAFE_L, y, SAFE_R, y + hgt), 14, fill=(255, 255, 255, 18))
            d.text((88, y + hgt // 2), f"#{r+1}", font=f(34), fill=rc, anchor="mm")
            tr = t_rev[r]
            if loop_frame or ts < tr:
                d.text((CX + 40, y + hgt // 2), "?", font=f(40), fill=(255, 255, 255, 70), anchor="mm")
                continue
            pr = ease((ts - tr - 0.15) / 0.35)
            off = int((1 - pr) * 120)
            it = items[r]
            fl = flags[it["code"]]
            img.paste(fl, (140 + off, y + (hgt - FH) // 2), fl)
            d = ImageDraw.Draw(img, "RGBA")
            nameX = 222
            text_fit(d, (nameX + off, y + hgt // 2 - 9), it["name"], 32, 330,
                     fill=(255, 255, 255, int(255 * pr)), anchor="lm")
            pb = ease((ts - tr - 0.15) / 0.6)
            bar_max = SAFE_R - 20 - nameX
            bw = int(bar_max * it["value"] / vmax * pb)
            if bw > 0:
                d.rounded_rectangle((nameX + off, y + hgt - 16, nameX + off + bw, y + hgt - 6), 5,
                                    fill=rc + (230,))
            d.text((SAFE_R - 14 + off, y + hgt // 2 - 9), fmt(it["value"] * pb, ep["value_format"], ep["unit"]),
                   font=f(28, True), fill=(220, 230, 255, int(255 * pr)), anchor="rm")
            fa = max(0.0, 1 - (ts - tr) / 0.5)
            if fa > 0:
                d.rounded_rectangle((SAFE_L, y, SAFE_R, y + hgt), 14, outline=rc + (int(255 * fa),), width=4)

        # --- #1 celebration
        if (not loop_frame) and t_rev[0] <= ts < t_outro:
            a = ease((ts - t_rev[0]) / 0.3)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, int(185 * a)))
            img.paste(ov, (0, 0), ov)
            s = 0.7 + 0.3 * back((ts - t_rev[0]) / 0.4)
            bf = big_flag.resize((max(2, int(520 * s)), max(2, int(390 * s))))
            fy = 640 + (390 - bf.height) // 2
            img.paste(bf, (CX - bf.width // 2, fy), bf)
            sw_ = (ts - t_rev[0] - 0.3) / 0.6
            if 0 <= sw_ <= 1:
                band = Image.new("L", bf.size, 0)
                bd = ImageDraw.Draw(band)
                x0 = int(-bf.width * 0.4 + sw_ * bf.width * 1.6)
                bd.polygon([(x0, 0), (x0 + 90, 0), (x0 - 70, bf.height), (x0 - 160, bf.height)], fill=120)
                white = Image.new("RGBA", bf.size, (255, 255, 255, 255)); white.putalpha(band)
                img.paste(white, (CX - bf.width // 2, fy), white)
            bm = big_map.copy(); bm.putalpha(bm.getchannel("A").point(lambda v: int(v * a)))
            img.paste(bm, (CX - bm.width // 2, 1300), bm)
            d = ImageDraw.Draw(img, "RGBA")
            c = wm.center(items[0]["code"])
            if c:
                sc = 560 / MAPW
                cx_, cy_ = CX - bm.width // 2 + c[0] * sc, 1300 + c[1] * sc
                ph = ((ts - t_rev[0]) * 1.6) % 1
                rr = 10 + ph * 50
                d.ellipse((cx_ - rr, cy_ - rr, cx_ + rr, cy_ + rr), outline=(255, 255, 255, int(255 * (1 - ph))), width=4)
            tc = ts - t_rev[0]
            for (x, y0, vx, vy, col, sz, rot) in CONF:
                yy_ = y0 + vy * tc
                if 0 < yy_ < 1480:
                    xx_ = x + vx * tc + 18 * math.sin(tc * 5 + rot)
                    d.rectangle((xx_, yy_, xx_ + sz, yy_ + sz * 0.5), fill=col + (int(230 * a),))
            d.text((CX, 575), "#1", font=f(110), fill=GOLD + (int(255 * a),), anchor="mm",
                   stroke_width=5, stroke_fill=(5, 5, 15))
            text_fit(d, (CX, 1115), items[0]["name"].upper(), 88, SAFE_R - SAFE_L,
                     fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((CX, 1210), fmt(items[0]["value"], ep["value_format"], ep["unit"]),
                   font=f(58, True), fill=ACCENT + (int(255 * a),), anchor="mm")
            if items[0].get("note"):
                d.text((CX, 1268), items[0]["note"], font=f(34, True), fill=HOT + (int(255 * a),), anchor="mm")

        # --- outro: comment prompt over the finished board (spotlight area)
        if (not loop_frame) and ts >= t_outro:
            a = ease((ts - t_outro) / 0.3)
            d.rounded_rectangle((SAFE_L, SP_T, SAFE_R, SP_B), 28, fill=(14, 12, 34, int(250 * a)),
                                outline=GOLD + (int(200 * a),), width=3)
            lines = wrap(ep.get("outro", "Is your country on the list?"), 20)[:2]
            for k, ln in enumerate(lines):
                text_fit(d, (CX, 560 + k * 80), ln, 66, SAFE_R - SAFE_L - 40,
                         fill=(255, 255, 255, int(255 * a)), anchor="mm")
            pul = 1 + 0.05 * math.sin(ts * 9)
            d.text((CX, 745), "Comment your flag below", font=f(int(46 * pul), True),
                   fill=GOLD + (int(255 * a),), anchor="mm")
            d.text((CX, 835), "Follow for a new world ranking every few days", font=f(30, True),
                   fill=(255, 255, 255, int(190 * a)), anchor="mm")

        d.text((CX, 1492), ep["source"], font=f(22, True), fill=(255, 255, 255, 120), anchor="mm")
        return img.convert("RGB")

    frame0 = np.asarray(draw_frame(0.0, loop_frame=True), np.float32)
    nframes = int(total * FPS)
    for fi in range(nframes):
        ts = fi / FPS
        fr = draw_frame(ts)
        lb = (ts - (total - LOOP_BLEND)) / LOOP_BLEND
        if lb > 0:   # blend into the first frame so the Short loops seamlessly
            fr = Image.fromarray((np.asarray(fr, np.float32) * (1 - lb) + frame0 * lb).astype(np.uint8))
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    proc.wait()
    os.remove(wav)

# ---------------- audio (all synthesized, royalty-free) ----------------
def make_audio(path, t_rev, t_guess, t_outro, total, note_ranks, sr=44100):
    N = int(total * sr)
    music = np.zeros(N); sfx = np.zeros(N)
    def add(buf, t0, sig, g=1.0):
        i = int(t0 * sr)
        if i >= N or i + len(sig) <= 0: return
        j = min(N, i + len(sig)); s0 = max(0, -i)
        buf[max(0, i):j] += g * sig[s0: j - i]
    def env(L, k): return np.exp(-np.linspace(0, k, L))
    x_ = lambda L: np.arange(L) / sr
    # A minor: Am F C G (one chord per 4 beats)
    roots = [110.0, 87.31, 130.81, 98.0]
    triads = [(220, 261.63, 329.63), (174.61, 220, 261.63), (261.63, 329.63, 392), (196, 246.94, 293.66)]
    nb = int(total / BEAT) + 1
    for b in range(nb):
        t0 = b * BEAT
        dropped = t_guess <= t0 < t_rev[0] - 1e-6
        ch = (b // 4) % 4
        # kick
        if not dropped:
            L = int(0.22 * sr); e = env(L, 9)
            fr = 50 + 90 * np.exp(-np.linspace(0, 14, L))
            add(music, t0, 0.9 * e * np.sin(2 * np.pi * np.cumsum(fr) / sr))
            # bass (8th notes)
            for h in (0, 0.5):
                L = int(BEAT * 0.45 * sr); x = x_(L)
                sig = np.sign(np.sin(2 * np.pi * roots[ch] * x)) * 0.5 + np.sin(2 * np.pi * roots[ch] * x)
                add(music, t0 + h * BEAT, 0.16 * sig * env(L, 4))
            # hats on off-beats, clap on 2 and 4
            L = int(0.05 * sr)
            add(music, t0 + BEAT / 2, 0.12 * np.random.default_rng(b).standard_normal(L) * env(L, 6))
            if b % 2 == 1:
                L = int(0.12 * sr)
                add(music, t0, 0.22 * np.random.default_rng(b + 999).standard_normal(L) * env(L, 10))
        # pluck arpeggio (16ths), quieter during the drop
        tri = triads[ch]
        for s in range(4):
            fq = tri[s % 3] * (2 if s == 3 else 1)
            L = int(BEAT / 4 * 0.9 * sr); x = x_(L)
            sig = (np.sin(2 * np.pi * fq * x) + 0.3 * np.sin(4 * np.pi * fq * x)) * env(L, 7)
            add(music, t0 + s * BEAT / 4, (0.05 if dropped else 0.08) * sig)
    # SFX
    for r, t0 in enumerate(t_rev):
        if r == 0:
            L = int((t_rev[0] - t_guess) * sr); x = np.linspace(0, 1, L)
            fr = 180 + 1000 * x ** 2
            add(sfx, t_guess, 0.22 * x * np.sin(2 * np.pi * np.cumsum(fr) / sr))
            L = int(2.0 * sr); x = x_(L)
            chord = sum(np.sin(2 * np.pi * fq * x) for fq in (440, 523.25, 659.25, 880))
            add(sfx, t0, 0.22 * chord * np.exp(-x * 1.8))
            L = int(0.5 * sr)
            fr = 45 + 120 * np.exp(-np.linspace(0, 10, L))
            add(sfx, t0, 1.2 * env(L, 6) * np.sin(2 * np.pi * np.cumsum(fr) / sr))
        else:
            L = int(0.25 * sr); x = x_(L)
            noise = np.random.default_rng(r).standard_normal(L) * np.exp(-x * 18) * 0.18
            tone = np.sin(2 * np.pi * (880 + (10 - r) * 45) * x) * np.exp(-x * 25) * 0.35
            add(sfx, t0, noise + tone)
            if r in note_ranks:   # "!" ding for twist callouts
                L = int(0.35 * sr); x = x_(L)
                add(sfx, t0 + 0.25, 0.3 * (np.sin(2 * np.pi * 1318.5 * x) + np.sin(2 * np.pi * 1760 * x)) * env(L, 8))
    # outro sting
    L = int(0.6 * sr); x = x_(L)
    add(sfx, t_outro, 0.2 * (np.sin(2 * np.pi * 659.25 * x) + np.sin(2 * np.pi * 987.77 * x)) * env(L, 5))
    music /= max(1e-9, np.abs(music).max())
    out = 0.55 * music + sfx
    fade = int(0.3 * sr)
    out[-fade:] *= np.linspace(1, 0.4, fade)
    out /= max(1e-9, np.abs(out).max()) / 0.85
    data = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(data.tobytes())

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "flags")
