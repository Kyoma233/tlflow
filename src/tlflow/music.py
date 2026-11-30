"""Generate original ambient music for the timelapse (warmer voicing, no third-party material)."""
import os, sys, wave, argparse
import numpy as np

SR = 48000


def f(note):
    names = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5,
             "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
    if isinstance(note, (int, float)):
        return float(note)
    name, octv = note[:-1], int(note[-1])
    return 440.0 * 2 ** ((names[name] + (octv - 4) * 12 - 9) / 12.0)


def env(n, attack, decay, sustain, release, sr=SR):
    a, d, r = max(int(attack * sr), 1), max(int(decay * sr), 1), max(int(release * sr), 1)
    s = max(n - a - d - r, 1)
    return np.concatenate([
        np.linspace(0, 1, a, endpoint=False),
        np.linspace(1, sustain, d, endpoint=False),
        np.full(s, sustain),
        np.linspace(sustain, 0, r),
    ])[:n]


def pad(freqs, dur, amp=0.16, detune=0.6, bright=0.5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    e = env(n, 1.6, 1.2, 0.75, 1.8)
    for fr in freqs:
        for h, w in [(1, 1.0), (2, 0.30 * bright), (3, 0.08 * bright), (4, 0.02 * bright)]:
            ph = np.random.RandomState(int(fr * 13 + h * 7)).rand() * 2 * np.pi
            for side, dt in ((0, -detune), (1, detune)):
                fr2 = fr * (1 + dt * 0.001 * (h + 1))
                out[:, side] += amp * w * e * np.sin(2 * np.pi * fr2 * t + ph + side * 0.4)
    return out


def bell(freq, dur=3.0, amp=0.30, pan=0.0):
    """Soft mallet / felt-piano voice: warm partials, gentle attack, long decay."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for h, w, dec in [(1, 1.0, 1.2), (2.01, 0.24, 0.8), (3.02, 0.06, 0.55), (4.06, 0.018, 0.4)]:
        sig += w * np.exp(-t / dec) * np.sin(2 * np.pi * freq * h * t)
    sig *= (1 - np.exp(-t / 0.030))
    sig += 0.12 * np.exp(-t / 0.9) * np.sin(2 * np.pi * freq * 0.5 * t + 0.7)
    l = np.sqrt((1 - pan) / 2) * 1.414
    r = np.sqrt((1 + pan) / 2) * 1.414
    return np.stack([sig * l, sig * r], axis=1) * amp


def shape(x, fc=2000.0, order=2, hshelf_db=-3.0, hshelf_f=4000.0,
          lshelf_db=1.5, lshelf_f=100.0):
    """Zero-phase spectral shaping: low-pass + high-shelf cut + low-shelf lift."""
    n = len(x)
    X = np.fft.rfft(x, axis=0)
    fr = np.maximum(np.fft.rfftfreq(n, 1 / SR), 1.0)
    resp = 1.0 / (1.0 + (fr / fc) ** order)
    w = 1.0 / (1.0 + (hshelf_f / fr) ** 4)
    resp *= 10 ** ((hshelf_db / 20.0) * (1.0 - w))
    w2 = 1.0 / (1.0 + (fr / lshelf_f) ** 4)
    resp *= 10 ** ((lshelf_db / 20.0) * w2)
    return np.fft.irfft(X * resp[:, None], n, axis=0)


def reverb(x, decay=2.2, mix=0.30):
    """Dark-impulse convolution reverb (IR low-passed so it does not add hiss)."""
    n = int(decay * SR)
    t = np.arange(n) / SR
    ir = np.random.RandomState(3).randn(n) * np.exp(-t / (decay / 3.0))
    ir[: int(0.02 * SR)] = 0
    ir = shape(ir[:, None].repeat(2, 1), fc=1600, order=2)[:, 0]
    ir /= np.abs(ir).sum() ** 0.5
    out = np.zeros_like(x)
    for c in range(2):
        L = len(x) + n - 1
        nfft = 1 << (L - 1).bit_length()
        out[:, c] = np.fft.irfft(np.fft.rfft(x[:, c], nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return x * (1 - mix) + out * mix * 1.6


def chord_notes(root, quality, octaves=(2, 3, 4)):
    base = f(root)
    ints = {"maj7": [0, 4, 7, 11], "m7": [0, 3, 7, 10], "maj": [0, 4, 7],
            "sus": [0, 5, 7, 10], "m": [0, 3, 7]}.get(quality, [0, 7])
    return [base * (2 ** o) * 2 ** (i / 12.0) for o in octaves for i in ints]


def make_style(style, dur):
    rng = np.random.RandomState(11)
    out = np.zeros((int(dur * SR), 2))
    if style == "warm":
        prog = [("D3", "maj7"), ("B2", "m7"), ("G2", "maj7"), ("A2", "sus")]
        seg = dur / len(prog)
        for i, (r, q) in enumerate(prog):
            s = int(i * seg * SR)
            p = pad(chord_notes(r, q, (2, 3)), seg + 1.2, amp=0.13, bright=0.55)
            e = min(s + len(p), len(out))
            out[s:e] += p[: e - s]
        for t0 in np.arange(0.7, dur - 1.4, 1.3):
            r, q = prog[min(int(t0 / seg), len(prog) - 1)]
            notes = chord_notes(r, q, (3, 4))
            b = bell(notes[rng.randint(len(notes))], 3.4, amp=0.24, pan=rng.uniform(-0.45, 0.45))
            s = int(t0 * SR)
            e = min(s + len(b), len(out))
            out[s:e] += b[: e - s]
    elif style == "air":
        prog = [("D2", "sus"), ("Bb1", "maj"), ("F2", "maj7")]
        seg = dur / len(prog)
        for i, (r, q) in enumerate(prog):
            s = int(i * seg * SR)
            p = pad(chord_notes(r, q, (2, 3)), seg + 2.0, amp=0.11, bright=0.30, detune=1.2)
            e = min(s + len(p), len(out))
            out[s:e] += p[: e - s]
        t = np.arange(len(out)) / SR
        sh = 0.010 * np.sin(2 * np.pi * f("A4") * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.12 * t))
        out += np.stack([sh, sh * 0.9], axis=1)
    else:
        prog = [("D3", "m7"), ("F2", "maj7"), ("C3", "maj"), ("G2", "sus")]
        seg = dur / len(prog)
        for i, (r, q) in enumerate(prog):
            s = int(i * seg * SR)
            p = pad(chord_notes(r, q, (2, 3)), seg + 0.8, amp=0.11, bright=0.45)
            e = min(s + len(p), len(out))
            out[s:e] += p[: e - s]
        for i, t0 in enumerate(np.arange(0.0, dur - 0.5, 0.52)):
            r, q = prog[min(int(t0 / seg), len(prog) - 1)]
            notes = chord_notes(r, q, (3, 4))
            b = bell(notes[(i * 3) % len(notes)], 1.6, amp=0.13 * (0.6 + 0.4 * (i % 2)),
                     pan=0.35 if i % 2 else -0.35)
            s = int(t0 * SR)
            e = min(s + len(b), len(out))
            out[s:e] += b[: e - s]
    return out


def finish(x, dur, fc=2600.0, hshelf_db=-2.0):
    x = shape(x, fc=fc, hshelf_db=hshelf_db)
    x = x[: int(dur * SR)]
    if len(x) < int(dur * SR):
        x = np.pad(x, ((0, int(dur * SR) - len(x)), (0, 0)))
    # 淡入淡出不能超过总长的 1/3（短视频也能安全处理）
    fi = min(int(0.9 * SR), max(1, len(x) // 3))
    fo = min(int(2.2 * SR), max(1, len(x) // 3))
    ramp = np.ones(len(x))
    ramp[:fi] = np.linspace(0, 1, fi) ** 1.5
    ramp[-fo:] = np.linspace(1, 0, fo) ** 1.4
    x *= ramp[:, None]
    peak = np.abs(x).max()
    return x / peak * 0.89 if peak > 0 else x


def write_wav(path, x):
    y = np.clip(x, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((y * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dur", type=float, default=10.92)
    ap.add_argument("--out", default=r"D:\延时成片\music")
    ap.add_argument("--tag", default="v2")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    SHAPE = {"warm": dict(fc=3300, hshelf_db=-1.5),
             "air": dict(fc=3600, hshelf_db=-0.5),
             "pulse": dict(fc=3000, hshelf_db=-1.5)}
    for style, label in [("warm", "A_温暖钢琴"), ("air", "B_空灵氛围"), ("pulse", "C_轻脉冲")]:
        x = make_style(style, args.dur)
        x = reverb(x, 2.2, 0.30)
        x = finish(x, args.dur, **SHAPE[style])
        p = os.path.join(args.out, "%s_%s.wav" % (label, args.tag))
        write_wav(p, x)
        print("%-10s peak %.2f rms %.3f  %s" % (label, np.abs(x).max(),
                                                float(np.sqrt((x ** 2).mean())), p))


SHAPE = {"warm": dict(fc=3300, hshelf_db=-1.5),
         "air": dict(fc=3600, hshelf_db=-0.5),
         "pulse": dict(fc=3000, hshelf_db=-1.5)}


def generate(path, style="air", dur=10.0, decay=2.2, mix=0.30):
    """生成一段与视频等长的原创配乐（无版权），首尾自动淡入淡出。"""
    if style not in SHAPE:
        raise ValueError("unknown music style: %s" % style)
    x = make_style(style, dur)
    x = reverb(x, decay, mix)
    x = finish(x, dur, **SHAPE[style])
    write_wav(path, x)
    return path


if __name__ == "__main__":
    main()



