#!/usr/bin/env python3
"""Процедурный саундтрек под ролик: всё синтезируется кодом, без сэмплов.

  python3 music.py teaser.json out/teaser-music.wav

Тайминги берутся из того же JSON, что и видео (FIRST/OFF/TAIL как в t3d.js),
каждая склейка попадает на бит при bpm из JSON (длины клипов кратны доле).
Нужны: numpy, scipy, soundfile.
"""
import json, sys
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
import soundfile as sf

SR = 48000
DRIVE = 1.5
rng = np.random.default_rng(7)

cfg = json.load(open(sys.argv[1]))
out = sys.argv[2]
BPM = cfg.get("bpm", 128)
B = 60 / BPM
POWER_ON, FIRST, OFF, TAIL = 1.4, 2.1, 0.9, 1.6
durs = [c["dur"] for c in cfg["clips"]]
cut_s = np.cumsum([0] + durs)
CUTS = [int(round(c / B)) for c in cut_s]          # в долях от FIRST
NB = CUTS[-1]                                       # конец клипов
END = FIRST + cut_s[-1]
TOTAL = END + OFF + TAIL
N = int((TOTAL + 0.5) * SR)

# Разметка по долям: интро -> дроп на первом наезде -> дробь на быстрых
# склейках -> пещера (полутемп) -> финал.
DROP = CUTS[2]                       # первый наезд в экран
FILL = CUTS[6] if len(CUTS) > 9 else NB - 16   # начало быстрых склеек
CAVE = CUTS[9] if len(CUTS) > 9 else NB - 13
FINAL = CUTS[10] if len(CUTS) > 10 else NB - 9


def tb(b):
    return FIRST + b * B


def t_arr(dur):
    return np.arange(int(dur * SR)) / SR


def lp(x, f, order=2):
    return sosfilt(butter(order, min(f, SR / 2 - 100) / (SR / 2), "low", output="sos"), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f / (SR / 2), "high", output="sos"), x)


def bp(x, lo, hi):
    return sosfilt(butter(2, [lo / (SR / 2), hi / (SR / 2)], "band", output="sos"), x)


def mtof(m):
    return 440 * 2 ** ((m - 69) / 12)


def saw(f, t, ph=0.0):
    p = (f * t + ph) % 1.0
    return 2 * p - 1


def square(f, t, duty=0.5):
    return np.where((f * t) % 1.0 < duty, 1.0, -1.0)


class Bus:
    def __init__(self):
        self.x = np.zeros((N, 2))

    def add(self, sig, t, gain=1.0, pan=0.0):
        i = int(t * SR)
        if i >= N:
            return
        if sig.ndim == 1:
            l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
            sig = np.stack([sig * l * 1.414, sig * r * 1.414], 1)
        n = min(len(sig), N - i)
        if i < 0:
            sig, n, i = sig[-i:], min(len(sig) + i, N), 0
        self.x[i:i + n] += sig[:n] * gain


drums, bass, music, fx, send = Bus(), Bus(), Bus(), Bus(), Bus()

# ---------------------------------------------------------------- инструменты

def kick(big=False):
    t = t_arr(0.55 if big else 0.42)
    f = 46 + 110 * np.exp(-t / 0.035) + 60 * np.exp(-t / 0.006)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t / (0.22 if big else 0.16))
    s += 0.5 * hp(rng.standard_normal(len(t)), 3000) * np.exp(-t / 0.004)
    return np.tanh(2.2 * s) * 0.9


def clap():
    t = t_arr(0.35)
    n = bp(rng.standard_normal(len(t)), 900, 5200)
    env = np.exp(-t / 0.09)
    for d in (0.0, 0.011, 0.022):
        env += 0.8 * np.exp(-np.maximum(t - d, 0) / 0.006) * (t >= d)
    body = np.sin(2 * np.pi * 210 * t) * np.exp(-t / 0.05) * 0.4
    return np.tanh((n * env + body) * 1.4) * 0.7


def snare(g=1.0):
    t = t_arr(0.22)
    n = hp(rng.standard_normal(len(t)), 1500) * np.exp(-t / 0.06)
    tone = np.sin(2 * np.pi * (180 + 60 * np.exp(-t / 0.01)) * t) * np.exp(-t / 0.05)
    return (0.75 * n + 0.6 * tone) * 0.6 * g


def hat(open_=False):
    t = t_arr(0.25 if open_ else 0.06)
    n = hp(rng.standard_normal(len(t)), 7500, 4)
    return n * np.exp(-t / (0.09 if open_ else 0.014)) * 0.35


def bass_note(m, dur, cut=700):
    t = t_arr(dur)
    f = mtof(m)
    s = 0.6 * saw(f, t) + 0.4 * saw(f * 1.005, t, 0.3) + 0.7 * np.sin(2 * np.pi * f * t)
    env = np.minimum(1, t / 0.004) * np.exp(-t / (dur * 0.9))
    fenv = cut * (1 + 3 * np.exp(-t / 0.05))
    # фильтр с огибающей: два прохода с разной частотой и кроссфейд
    a, b = lp(s, cut * 4), lp(s, cut)
    k = (fenv - cut) / (cut * 3)
    return np.tanh(1.6 * (a * k + b * (1 - k)) * env) * 0.55


def pluck(m, dur, cut, duty=0.5):
    t = t_arr(dur + 0.05)
    f = mtof(m)
    s = 0.6 * square(f, t, duty) + 0.4 * saw(f * 2.0, t)
    env = np.minimum(1, t / 0.002) * np.exp(-t / (dur * 0.55))
    return lp(s * env, cut) * 0.22


def pad(notes, dur, cut=1400):
    t = t_arr(dur + 0.6)
    s = np.zeros((len(t), 2))
    for i, m in enumerate(notes):
        for d, pan in ((-0.09, -0.7), (0.0, 0.0), (0.09, 0.7)):
            f = mtof(m) * 2 ** (d / 12)
            v = saw(f, t, rng.random())
            s[:, 0] += v * (1 - pan) * 0.5
            s[:, 1] += v * (1 + pan) * 0.5
    env = np.minimum(1, t / 0.25) * np.where(t > dur, np.exp(-(t - dur) / 0.2), 1)
    s = np.stack([lp(s[:, 0], cut), lp(s[:, 1], cut)], 1)
    return s * env[:, None] * 0.045


def stab(notes, bright=4500):
    t = t_arr(0.5)
    s = np.zeros(len(t))
    for m in notes:
        for d in (-0.12, 0.12):
            s += saw(mtof(m) * 2 ** (d / 12), t, rng.random())
    env = np.exp(-t / 0.13) * np.minimum(1, t / 0.003)
    return np.tanh(lp(s * env, bright) * 0.5) * 0.4


def lead(m, dur):
    t = t_arr(dur + 0.03)
    f = mtof(m) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.15))
    ph = np.cumsum(f) / SR
    s = np.where(ph % 1 < 0.25, 1.0, -1.0) * 0.6 + 0.4 * (2 * (ph % 1) - 1)
    env = np.minimum(1, t / 0.005) * np.where(t > dur, np.exp(-(t - dur) / 0.03), 1) * (0.75 + 0.25 * np.exp(-t / 0.1))
    return lp(s * env, 3800) * 0.16


def impact(dur=1.8):
    t = t_arr(dur)
    f = 30 + 45 * np.exp(-t / 0.25)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.7)
    n = lp(rng.standard_normal(len(t)), 1800) * np.exp(-t / 0.18)
    return np.tanh(1.5 * (sub + 0.5 * n)) * 0.8


def riser(dur, f0=300, f1=9000):
    t = t_arr(dur)
    k = t / dur
    n = rng.standard_normal(len(t))
    # ступенчатая развёртка полосового фильтра
    outp = np.zeros(len(t))
    steps = 24
    for i in range(steps):
        a, b = i * len(t) // steps, (i + 1) * len(t) // steps
        fc = f0 * (f1 / f0) ** (i / steps)
        seg = bp(n[max(0, a - 2048):b], fc * 0.6, min(fc * 1.6, 20000))[-(b - a):]
        outp[a:b] = seg
    sweep = np.sin(2 * np.pi * np.cumsum(220 * 2 ** (3 * k)) / SR) * 0.25
    return (outp + sweep) * k ** 2 * 0.5


def zap_up(dur=0.7):           # включение CRT
    t = t_arr(dur)
    f = 60 * 2 ** (6 * (t / dur) ** 1.5)
    s = square(1, np.cumsum(f) / SR) * 0.3 + hp(rng.standard_normal(len(t)), 2000) * 0.25
    return lp(s, 6000) * np.minimum(1, t / 0.02) * np.exp(-t / dur * 0.6) * 0.6


def zap_down(dur=1.1):         # выключение CRT
    t = t_arr(dur)
    f = 1800 * 2 ** (-7 * t / dur)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.4 + square(1, np.cumsum(f * 0.5) / SR) * 0.12
    return s * np.exp(-t / (dur * 0.45)) * 0.7


def blip(m, dur=0.09):         # чиптюн-пик на быстрых склейках
    t = t_arr(dur)
    f = mtof(m) * np.where(t < dur / 2, 1, 1.5)
    return square(1, np.cumsum(f) / SR, 0.25) * np.exp(-t / dur) * 0.18


# ---------------------------------------------------------------- гармония
# i–VI–III–VII в ля миноре
CHORDS = [[57, 60, 64], [57, 60, 65], [55, 60, 64], [55, 59, 62]]
ROOTS = [33, 29, 36, 31]


def bar_of(b):
    return int(b // 4) % 4


# ---------------------------------------------------------------- аранжировка
kicks = []

# включение автомата
fx.add(zap_up(), POWER_ON, 0.9)
send.add(zap_up(), POWER_ON, 0.25)
fx.add(riser(FIRST - 0.3, 200, 6000), 0.3, 0.6)

for b in range(NB):
    t = tb(b)
    sec_full = DROP <= b < FILL or b >= FINAL
    in_fill = FILL <= b < CAVE
    in_cave = CAVE <= b < FINAL
    ch, root = CHORDS[bar_of(b)], ROOTS[bar_of(b)]

    # бочка
    if in_cave:
        if (b - CAVE) % 2 == 0:
            drums.add(kick(True), t)
            kicks.append(t)
    elif not (FILL + 4 <= b < CAVE and b % 2):
        drums.add(kick(), t, 0.6 if b < DROP else 1.0)
        kicks.append(t)

    # хэты
    if sec_full:
        for s in range(4):
            drums.add(hat(s == 2), t + s * B / 4, 0.9 if s == 2 else 0.55, 0.3 if s % 2 else -0.2)
    elif in_fill:
        drums.add(hat(), t + B / 2, 0.6, 0.2)
    elif not in_cave:
        drums.add(hat(), t + B / 2, 0.55, 0.2)
        if b >= 4:
            drums.add(hat(), t + 3 * B / 4, 0.3, -0.3)
    else:
        drums.add(hat(True), t + B, 0.35, 0.4) if (b - CAVE) % 2 == 1 else None

    # хлопок на слабые доли
    if (sec_full and b % 2 == 1) or (in_cave and (b - CAVE) % 4 == 2):
        drums.add(clap(), t, 0.9)
        send.add(clap(), t, 0.35)

    # бас восьмыми (в пещере — длинный саб)
    if in_cave:
        if (b - CAVE) % 2 == 0:
            bass.add(bass_note(root, 2 * B * 0.95, 260), t, 1.1)
    elif not (FILL + 4 <= b < CAVE):
        cut = 420 if b < DROP else 820
        for e in range(2):
            m = root + (12 if (e == 1 and sec_full and b % 2) else 0)
            bass.add(bass_note(m, B / 2 * 0.8, cut), t + e * B / 2, 0.55 if b < DROP else 0.9)

    # арпеджио 16-ми
    if not in_cave:
        notes = ch + [n + 12 for n in ch]
        cut = 1400 if b < DROP else (2600 if in_fill else 4200)
        for s in range(4):
            i = (b * 4 + s)
            m = notes[[0, 1, 2, 3, 4, 5, 4, 2][i % 8]]
            pk = pluck(m, B / 4, cut, 0.5 if s % 2 else 0.25)
            g = 0.55 if b < DROP else 0.8
            music.add(pk, t + s * B / 4, g, -0.35 if s % 2 else 0.35)
            send.add(pk, t + s * B / 4, 0.18)

    # пэд на сильную долю такта
    if b % 4 == 0 or b == 0:
        L = min(4, NB - b) * B
        p = pad(ch if not in_cave else [n - 12 for n in ch], L, 900 if (in_cave or b < DROP) else 1700)
        music.add(p, t, 1.0)
        send.add(p, t, 0.4)

# малый барабан-дробь перед дропом и на быстрых склейках
for b8 in range(4):
    drums.add(snare(0.35 + 0.15 * b8), tb(DROP - 2) + b8 * B / 2, 0.8)
for i in range((CAVE - FILL) * 2):
    tt = tb(FILL) + i * B / 2
    if i >= (CAVE - FILL):           # вторая половина — 16-е
        for s in range(2):
            drums.add(snare(0.4 + 0.6 * i / ((CAVE - FILL) * 2)), tt + s * B / 4, 0.8, 0.1)
    else:
        drums.add(snare(0.3 + 0.5 * i / ((CAVE - FILL) * 2)), tt, 0.8, -0.1)

# райзеры
fx.add(riser(2 * B), tb(DROP - 2), 0.55)
fx.add(riser((CAVE - FILL) * B, 400, 12000), tb(FILL), 0.6)
fx.add(riser(2 * B, 300, 8000), tb(FINAL - 2), 0.4)

# удары на склейки
for k, b in enumerate(CUTS[1:-1], 1):
    t = tb(b)
    ch = CHORDS[bar_of(b)]
    if b in (DROP, CAVE, FINAL):
        fx.add(impact(), t, 0.85)
        send.add(impact(), t, 0.3)
        drums.add(hat(True), t, 1.0)
        kicks.append(t)
    if FILL <= b <= CAVE:
        fx.add(blip(ch[2] + 24 + (b - FILL)), t, 0.9, 0.2)
        fx.add(blip(ch[0] + 24 + (b - FILL)), t + B / 4, 0.7, -0.2)
    s = stab([n + 12 for n in ch], 6000 if b >= DROP else 3000)
    music.add(s, t, 0.75 if b >= DROP else 0.5)
    send.add(s, t, 0.35)

# мелодия в финале
MEL = [(0, 81, .5), (.5, 79, .5), (1, 76, .5), (1.5, 79, .5), (2, 76, .5), (2.5, 74, .5),
       (3, 72, 1), (4, 74, .5), (4.5, 76, .5), (5, 74, .5), (5.5, 71, .5), (6, 74, .5),
       (6.5, 79, .5), (7, 76, 1), (8, 74, .5), (8.5, 71, .5)]
for o, m, d in MEL:
    if FINAL + o < NB:
        x = lead(m, d * B * 0.9)
        music.add(x, tb(FINAL + o), 1.0)
        send.add(x, tb(FINAL + o), 0.5)

# выключение
fx.add(zap_down(), END, 0.9)
send.add(zap_down(), END, 0.5)
fx.add(impact(2.4), END, 0.6)
send.add(stab([57, 64, 69], 2500), END, 0.6)
music.add(stab([57, 64, 69], 2500), END, 0.7)

# ---------------------------------------------------------------- микс

# сайдчейн от бочки
sc = np.ones(N)
for t in kicks:
    i = int(t * SR)
    x = np.arange(int(0.4 * SR)) / SR
    seg = 1 - 0.75 * np.exp(-x / 0.09)
    n = min(len(seg), N - i)
    sc[i:i + n] = np.minimum(sc[i:i + n], seg[:n])
bass.x *= sc[:, None]
music.x *= (0.35 + 0.65 * sc)[:, None]

# пинг-понг дилей на музыку (3/16)
d = int(3 * B / 4 * SR)
dl = np.zeros_like(music.x)
src = music.x.copy()
for k in range(1, 5):
    g = 0.32 ** k
    sh = d * k
    if sh >= N:
        break
    ch = (k % 2)
    dl[sh:, ch] += src[:-sh].sum(1) * 0.5 * g
dl = np.stack([lp(dl[:, 0], 3500), lp(dl[:, 1], 3500)], 1)

# ревер: экспоненциальный шум, стерео
ir_t = t_arr(2.2)
ir = rng.standard_normal((len(ir_t), 2)) * np.exp(-ir_t / 0.5)[:, None]
ir = np.stack([lp(ir[:, 0], 5000), lp(ir[:, 1], 5000)], 1)
ir /= np.sqrt((ir ** 2).sum(0))
rv = np.stack([fftconvolve(send.x[:, c], ir[:, c])[:N] for c in range(2)], 1)
rv = np.stack([hp(rv[:, 0], 250), hp(rv[:, 1], 250)], 1)

mix = drums.x * 1.0 + bass.x * 0.95 + music.x * 0.9 + fx.x * 0.8 + dl * 0.5 + rv * 0.55
mix = np.stack([lp(hp(mix[:, c], 28), 15500, 4) for c in range(2)], 1)

# мастер: лёгкая компрессия + софт-клип
rms = np.sqrt(np.maximum(lp(np.convolve((mix ** 2).mean(1), np.ones(480) / 480, "same"), 8), 0) + 1e-9)
mix /= np.percentile(rms, 90) / 0.25
rms = rms / np.percentile(rms, 90) * 0.25
gain = np.minimum(1.6, (0.25 / rms) ** 0.4)
mix *= gain[:, None]
mix = np.tanh(mix * DRIVE) / np.tanh(DRIVE)
mix = np.stack([lp(mix[:, c], 17000, 4) for c in range(2)], 1)
mix /= np.abs(mix).max() / 0.79                    # true peak ≈ −1 dBTP

# срез по длине ролика с коротким фейдом
n = int(TOTAL * SR)
mix = mix[:n]
f = int(0.25 * SR)
mix[-f:] *= np.linspace(1, 0, f)[:, None]
sf.write(out, mix, SR, subtype="PCM_24")
print(f"{out}: {TOTAL:.2f}s, bpm {BPM}, cuts {CUTS}")
