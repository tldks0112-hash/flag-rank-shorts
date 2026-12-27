"""World Ranked — "A vs B" quiz Shorts renderer (format v3, 2026-12-27).
Usage: python3 render_vs.py episode.json out.mp4 [flags_dir]

Why: after 3 weak weeks the countdown template (v2) stopped getting Shorts-feed
reach on YouTube and converted ~0 TikTok viewers into followers. v3 turns the
same verified ranking data into an interactive quiz: two flags per round, the
viewer picks one during a 3-2-1 countdown, then the answer is revealed. Viewers
keep score ("comment your score"), and each episode is "PART N" of a series so
the outro can ask them to follow for the next part.

Episode JSON:
  format: "vs"
  series        short series name shown in the header, e.g. "WHO EARNS MORE?"
  part          series part number (int)
  question      the question asked every round, e.g. "Which country pays MORE?"
  winner        "higher" (default) or "lower"
  value_format, unit, source, outro
  rounds: [{a:{code,name,value}, b:{code,name,value}, note?}]   (4-6 rounds;
          the last one is shown as FINAL ROUND, make it the surprising one)
"""
import json, math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw

from render import (W, H, FPS, GOLD, ACCENT, HOT, SAFE_L, SAFE_R, CX, f, ease, back, fmt,
                    load_flag, rounded, gradient, aurora_layer, wrap, text_fit)

BPM = 100
BEAT = 60 / BPM
GREEN = (70, 225, 120)
INTRO_B, ROUND_B, OUTRO_B = 3, 8, 6        # beats
SLIDE_B, COUNT_B = 1, 4                    # within a round: slide-in, countdown, then reveal
LOOP_BLEND = 0.4

# layout
CARD_A = (SAFE_L, 470, SAFE_R, 890)
CARD_B = (SAFE_L, 1040, SAFE_R, 1460)
VS_Y = 965
FW, FH = 330, 248


def timeline(n):
    starts = [(INTRO_B + k * ROUND_B) * BEAT for k in range(n)]
    t_outro = (INTRO_B + n * ROUND_B) * BEAT
    return starts, t_outro, t_outro + OUTRO_B * BEAT


def main(ep_path, out_path, flags_dir):
    ep = json.load(open(ep_path))
    rounds = ep["rounds"]
    n = len(rounds)
    lower = ep.get("winner", "higher") == "lower"
    starts, t_outro, total = timeline(n)
    vf, unit = ep["value_format"], ep.get("unit", "")
    flags = {}
    for r in rounds:
        for s in ("a", "b"):
            c = r[s]["code"]
            if c not in flags:
                flags[c] = rounded(load_flag(c, flags_dir, FW, FH), 16)
    win = []
    for r in rounds:
        a, b = r["a"]["value"], r["b"]["value"]
        if a == b:
            raise SystemExit(f"tie in round {r}")
        win.append("a" if (a > b) != lower else "b")
    bg = gradient()
    q_lines = wrap(ep["question"].upper(), 22)[:2]

    wav = out_path + ".wav"
    make_audio(wav, starts, t_outro, total)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-af", "acompressor=threshold=-22dB:ratio=4:attack=5:release=80:makeup=2,volume=12dB,alimiter=limit=0.7",
           "-ar", "44100", "-c:a", "aac", "-b:a", "160k", "-shortest", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def card(img, d, box, it, ts_in, revealed, is_win, rev_age, side):
        x0, y0, x1, y1 = box
        p = back(ts_in / 0.35)
        off = int((1 - min(1, p)) * (W if side == "a" else -W))
        x0o, x1o = x0 + off, x1 + off
        col = (255, 255, 255, 22)
        d.rounded_rectangle((x0o, y0, x1o, y1), 30, fill=col, outline=(255, 255, 255, 50), width=2)
        fl = flags[it["code"]]
        img.paste(fl, (CX - FW // 2 + off, y0 + 22), fl)
        d = ImageDraw.Draw(img, "RGBA")
        text_fit(d, (CX + off, y0 + 305), it["name"].upper(), 60, x1 - x0 - 60,
                 fill="white", anchor="mm", stroke_width=4, stroke_fill=(5, 5, 15))
        if not revealed:
            d.text((CX + off, y0 + 370), "???", font=f(58), fill=(255, 255, 255, 110), anchor="mm")
            return d
        pv = ease(rev_age / 0.5)
        vcol = GREEN if is_win else (170, 175, 195)
        d.text((CX, y0 + 370), fmt(it["value"] * pv, vf, unit), font=f(62), fill=vcol, anchor="mm",
               stroke_width=4, stroke_fill=(5, 5, 15))
        if is_win:
            a = ease(rev_age / 0.25)
            d.rounded_rectangle((x0, y0, x1, y1), 30, outline=GREEN + (int(255 * a),), width=8)
            # check badge
            s = back(rev_age / 0.35)
            r_ = int(48 * s)
            bx, by = x1 - 70, y0 + 70
            if r_ > 2:
                d.ellipse((bx - r_, by - r_, bx + r_, by + r_), fill=GREEN + (255,))
                k = r_ / 48
                d.line([(bx - 22 * k, by + 2 * k), (bx - 6 * k, by + 18 * k), (bx + 24 * k, by - 16 * k)],
                       fill=(255, 255, 255, 255), width=max(2, int(10 * k)), joint="curve")
        else:
            a = ease(rev_age / 0.3)
            ov = Image.new("RGBA", (x1 - x0, y1 - y0), (5, 5, 20, int(120 * a)))
            m = Image.new("L", ov.size, 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, ov.width - 1, ov.height - 1), 30, fill=255)
            ov.putalpha(Image.fromarray((np.asarray(m, np.float32) * a * 120 / 255).astype(np.uint8)))
            img.paste(ov, (x0, y0), ov)
            d = ImageDraw.Draw(img, "RGBA")
        return d

    def header(d, ts, k, loop_frame):
        series = f'{ep["series"]}  ·  PART {ep.get("part", 1)}'
        d.text((CX, 262), series, font=f(30, True), fill=ACCENT, anchor="mm")
        pi = 1 if loop_frame else back(ts / 0.35)
        for i, ln in enumerate(q_lines):
            sz = max(10, int(58 * (0.6 + 0.4 * pi)))
            col = (255, 255, 255) if i < len(q_lines) - 1 else (255, 220, 70)
            text_fit(d, (CX, 322 + i * 64), ln, sz, SAFE_R - SAFE_L, fill=col, anchor="mm",
                     stroke_width=6, stroke_fill=(5, 5, 15))
        # progress dots
        y = 440
        gap = 46
        x0 = CX - gap * (n - 1) / 2
        for i in range(n):
            cx_ = x0 + i * gap
            if k is not None and i < k:
                fill = GREEN + (255,)
            elif k is not None and i == k:
                fill = (GOLD if i < n - 1 else HOT) + (255,)
            else:
                fill = (255, 255, 255, 60)
            rr = 13 if (k is not None and i == k) else 10
            d.ellipse((cx_ - rr, y - rr, cx_ + rr, y + rr), fill=fill)

    def draw_frame(ts, loop_frame=False):
        img = Image.fromarray(np.minimum(255, np.asarray(bg, np.uint16) +
                                         np.asarray(aurora_layer(ts), np.uint16)).astype(np.uint8), "RGB")
        d = ImageDraw.Draw(img, "RGBA")
        k = None
        if not loop_frame:
            for i, s in enumerate(starts):
                if ts >= s:
                    k = i
            if ts >= t_outro:
                k = n
        header(d, ts, k, loop_frame)

        if loop_frame or k is None:
            # intro: promise + challenge
            pul = 0.5 + 0.5 * math.sin(ts * 7)
            a = 1 if loop_frame else ease((ts - 0.15) / 0.3)
            d.rounded_rectangle((SAFE_L, 470, SAFE_R, 1460), 30, fill=(255, 255, 255, 16),
                                outline=(255, 255, 255, 40), width=2)
            d.text((CX, 640), f"{n} ROUNDS", font=f(110), fill=(255, 255, 255, int(255 * a)), anchor="mm",
                   stroke_width=5, stroke_fill=(5, 5, 15))
            d.text((CX, 790), "Pick a flag before the", font=f(50, True), fill=(255, 255, 255, int(230 * a)), anchor="mm")
            d.text((CX, 855), "timer runs out!", font=f(50, True), fill=(255, 255, 255, int(230 * a)), anchor="mm")
            d.text((CX, 1010), "VS", font=f(150), fill=HOT + (int(255 * a),), anchor="mm",
                   stroke_width=6, stroke_fill=(5, 5, 15))
            d.text((CX, 1200), f"Can you get {n}/{n}?", font=f(72), anchor="mm",
                   fill=GOLD + (int((170 + 85 * pul) * a),), stroke_width=5, stroke_fill=(5, 5, 15))
        elif k < n:
            r = rounds[k]
            age = ts - starts[k]
            t_rev = (SLIDE_B + COUNT_B) * BEAT
            revealed = age >= t_rev
            ra = age - t_rev
            d = card(img, d, CARD_A, r["a"], age, revealed, win[k] == "a", ra, "a")
            d = card(img, d, CARD_B, r["b"], age - 0.08, revealed, win[k] == "b", ra, "b")
            # round label
            lab = "FINAL ROUND" if k == n - 1 else f"ROUND {k+1}/{n}"
            lc = HOT if k == n - 1 else GOLD
            if age < 0.9:
                la = ease(age / 0.2) * (1 - ease((age - 0.6) / 0.3))
                tw = d.textlength(lab, font=f(64)) + 70
                d.rounded_rectangle((CX - tw / 2, VS_Y - 52, CX + tw / 2, VS_Y + 52), 26,
                                    fill=lc + (int(245 * la),))
                d.text((CX, VS_Y), lab, font=f(64), fill=(15, 10, 30, int(255 * la)), anchor="mm")
            elif not revealed:
                # countdown in the VS slot
                left = t_rev - age
                num = int(math.ceil(left / (COUNT_B * BEAT / 3)))
                num = max(1, min(3, num))
                ph = 1 - ((left / (COUNT_B * BEAT / 3)) % 1)
                s = 1 + 0.25 * math.exp(-ph * 6)
                rr = int(62 * s)
                d.ellipse((CX - rr, VS_Y - rr, CX + rr, VS_Y + rr), fill=HOT + (255,),
                          outline=(255, 255, 255, 255), width=5)
                d.text((CX, VS_Y), str(num), font=f(int(84 * s)), fill="white", anchor="mm")
                d.text((CX - 250, VS_Y), "VS", font=f(54), fill=(255, 255, 255, 120), anchor="mm")
                d.text((CX + 250, VS_Y), "VS", font=f(54), fill=(255, 255, 255, 120), anchor="mm")
            else:
                note = r.get("note")
                a = ease(ra / 0.25)
                if note:
                    tw = d.textlength(note, font=f(46, True)) + 70
                    d.rounded_rectangle((CX - tw / 2, VS_Y - 40, CX + tw / 2, VS_Y + 40), 22,
                                        fill=HOT + (int(240 * a),))
                    d.text((CX, VS_Y), note, font=f(46, True), fill=(255, 255, 255, int(255 * a)), anchor="mm")
                else:
                    d.text((CX, VS_Y), "VS", font=f(80), fill=(255, 255, 255, int(150 * a)), anchor="mm")
        else:
            # outro: score + follow for next part
            age = ts - t_outro
            a = ease(age / 0.3)
            pul = 1 + 0.06 * math.sin(ts * 9)
            d.rounded_rectangle((SAFE_L, 470, SAFE_R, 1460), 30, fill=(14, 12, 34, int(245 * a)),
                                outline=GOLD + (int(220 * a),), width=4)
            lines = wrap(ep.get("outro", "How many did you get right?"), 18)[:2]
            for i, ln in enumerate(lines):
                text_fit(d, (CX, 590 + i * 84), ln, 70, SAFE_R - SAFE_L - 60,
                         fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((CX, 850), f"?/{n}", font=f(170), fill=GOLD + (int(255 * a),), anchor="mm",
                   stroke_width=6, stroke_fill=(5, 5, 15))
            d.text((CX, 1010), "Comment your score!", font=f(54, True), fill=(255, 255, 255, int(240 * a)), anchor="mm")
            bw, bh = 600 * pul, 120 * pul
            d.rounded_rectangle((CX - bw / 2, 1200 - bh / 2, CX + bw / 2, 1200 + bh / 2), 60,
                                fill=HOT + (int(250 * a),))
            d.text((CX, 1200), f"FOLLOW FOR PART {ep.get('part', 1) + 1}", font=f(int(54 * pul)),
                   fill=(255, 255, 255, int(255 * a)), anchor="mm")
            d.text((CX, 1340), "New quiz every few days", font=f(34, True),
                   fill=(255, 255, 255, int(170 * a)), anchor="mm")

        d.text((CX, 1492), ep["source"], font=f(22, True), fill=(255, 255, 255, 120), anchor="mm")
        return img.convert("RGB")

    frame0 = np.asarray(draw_frame(0.0, loop_frame=True), np.float32)
    for fi in range(int(total * FPS)):
        ts = fi / FPS
        fr = draw_frame(ts)
        lb = (ts - (total - LOOP_BLEND)) / LOOP_BLEND
        if lb > 0:
            fr = Image.fromarray((np.asarray(fr, np.float32) * (1 - lb) + frame0 * lb).astype(np.uint8))
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    proc.wait()
    os.remove(wav)


# ---------------- audio (synthesized, royalty-free) ----------------
def make_audio(path, starts, t_outro, total, sr=44100):
    N = int(total * sr)
    music = np.zeros(N); sfx = np.zeros(N)

    def add(buf, t0, sig, g=1.0):
        i = int(t0 * sr)
        if i >= N or i + len(sig) <= 0: return
        j = min(N, i + len(sig)); s0 = max(0, -i)
        buf[max(0, i):j] += g * sig[s0: j - i]
    env = lambda L, k: np.exp(-np.linspace(0, k, L))
    x_ = lambda L: np.arange(L) / sr
    roots = [110.0, 87.31, 130.81, 98.0]
    triads = [(220, 261.63, 329.63), (174.61, 220, 261.63), (261.63, 329.63, 392), (196, 246.94, 293.66)]
    cnt = [(s + SLIDE_B * BEAT, s + (SLIDE_B + COUNT_B) * BEAT) for s in starts]
    for b in range(int(total / BEAT) + 1):
        t0 = b * BEAT
        counting = any(a <= t0 < z - 1e-6 for a, z in cnt)
        ch = (b // 4) % 4
        L = int(0.22 * sr); e = env(L, 9)
        fr = 50 + 90 * np.exp(-np.linspace(0, 14, L))
        add(music, t0, (0.5 if counting else 0.9) * e * np.sin(2 * np.pi * np.cumsum(fr) / sr))
        if not counting:
            for h in (0, 0.5):
                L = int(BEAT * 0.45 * sr); x = x_(L)
                sig = np.sign(np.sin(2 * np.pi * roots[ch] * x)) * 0.5 + np.sin(2 * np.pi * roots[ch] * x)
                add(music, t0 + h * BEAT, 0.16 * sig * env(L, 4))
            if b % 2 == 1:
                L = int(0.12 * sr)
                add(music, t0, 0.22 * np.random.default_rng(b + 999).standard_normal(L) * env(L, 10))
        L = int(0.05 * sr)
        add(music, t0 + BEAT / 2, 0.12 * np.random.default_rng(b).standard_normal(L) * env(L, 6))
        tri = triads[ch]
        for s in range(4):
            fq = tri[s % 3] * (2 if s == 3 else 1)
            L = int(BEAT / 4 * 0.9 * sr); x = x_(L)
            sig = (np.sin(2 * np.pi * fq * x) + 0.3 * np.sin(4 * np.pi * fq * x)) * env(L, 7)
            add(music, t0 + s * BEAT / 4, (0.04 if counting else 0.08) * sig)
    step = COUNT_B * BEAT / 3
    for k, s in enumerate(starts):
        # whoosh on card slide-in
        L = int(0.35 * sr); x = np.linspace(0, 1, L)
        add(sfx, s, 0.25 * np.random.default_rng(k).standard_normal(L) * np.sin(np.pi * x) ** 2)
        # clock ticks 3-2-1
        c0, rev = cnt[k]
        for j in range(3):
            L = int(0.08 * sr); x = x_(L)
            add(sfx, c0 + j * step, 0.4 * np.sin(2 * np.pi * (1200 + 200 * j) * x) * np.exp(-x * 60))
        # reveal: correct-answer chime
        L = int(0.9 * sr); x = x_(L)
        chord = sum(np.sin(2 * np.pi * fq * x) for fq in (523.25, 659.25, 783.99, 1046.5))
        add(sfx, rev, (0.26 if k == len(starts) - 1 else 0.18) * chord * np.exp(-x * 4))
        L = int(0.4 * sr)
        fr = 45 + 120 * np.exp(-np.linspace(0, 10, L))
        add(sfx, rev, 0.9 * env(L, 6) * np.sin(2 * np.pi * np.cumsum(fr) / sr))
    L = int(0.6 * sr); x = x_(L)
    add(sfx, t_outro, 0.2 * (np.sin(2 * np.pi * 659.25 * x) + np.sin(2 * np.pi * 987.77 * x)) * env(L, 5))
    music /= max(1e-9, np.abs(music).max())
    out = 0.55 * music + sfx
    fade = int(0.3 * sr)
    out[-fade:] *= np.linspace(1, 0.4, fade)
    out /= max(1e-9, np.abs(out).max()) / 0.85
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "flags")
