#!/usr/bin/env python3
"""Драм-н-бейс саундтрек под тизер (170 BPM), синтез кодом без сэмплов.

  python3 music_dnb.py teaser.json out/teaser-dnb.wav

Тайминги — из JSON ролика (FIRST/OFF/TAIL как в t3d.js); длины клипов кратны
доле 60/bpm, так что каждая склейка попадает в бит.
Нужны: numpy, scipy, soundfile.
"""
import json, sys
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
import soundfile as sf

SR = 48000
rng = np.random.default_rng(11)

cfg = json.load(open(sys.argv[1]))
out = sys.argv[2]
BPM = cfg.get("bpm", 170)
B = 60 / BPM
S16 = B / 4
POWER_ON, FIRST, OFF, TAIL = 1.4, 2.1, 0.9, 1.6
cut_s = np.cumsum([0] + [c["dur"] for c in cfg["clips"]])
CUTS = [int(round(c / B)) for c in cut_s]
NB = CUTS[-1]
END = FIRST + cut_s[-1]
TOTAL = END + OFF + TAIL
N = int((TOTAL + 0.5) * SR)

DROP = CUTS[2]      # первый наезд в экран
FILL = CUTS[6]      # быстрые склейки
CAVE = CUTS[9]      # пещера
FINAL = CUTS[10]    # финальная часть


def tb(b):
    return FIRST + b * B


def T(d):
    return np.arange(int(d * SR)) / SR


def _f(kind, f, order=2):
    if isinstance(f, (list, tuple)):
        wn = [min(x, SR / 2 - 200) / (SR / 2) for x in f]
    else:
        wn = min(f, SR / 2 - 200) / (SR / 2)
    return butter(order, wn, kind, output="sos")


def lp(x, f, o=2):
    return sosfilt(_f("low", f, o), x, axis=0)


def hp(x, f, o=2):
    return sosfilt(_f("high", f, o), x, axis=0)


def bp(x, lo, hi, o=2):
    return sosfilt(_f("band", [lo, hi], o), x, axis=0)


def mtof(m):
    return 440 * 2 ** ((m - 69) / 12)


def saw(ph):
    return 2 * (ph % 1.0) - 1


def osc_ph(f, n):
    f = np.broadcast_to(f, (n,)) if np.ndim(f) == 0 else f
    return np.cumsum(f) / SR + rng.random()


def sweep_lp(x, f0, f1, steps=32):
    """Фильтр с плавной развёрткой частоты (кусками)."""
    y = np.zeros_like(x)
    n = len(x)
    for i in range(steps):
        a, b = i * n // steps, (i + 1) * n // steps
        fc = f0 * (f1 / f0) ** ((i + 0.5) / steps)
        y[a:b] = lp(x[max(0, a - 4096):b], fc)[-(b - a):]
    return y


class Bus:
    def __init__(self):
        self.x = np.zeros((N, 2))

    def add(self, sig, t, g=1.0, pan=0.0):
        i = int(round(t * SR))
        if sig.ndim == 1:
            a = (pan + 1) * np.pi / 4
            sig = np.stack([sig * np.cos(a), sig * np.sin(a)], 1) * 1.414
        if i < 0:
            sig, i = sig[-i:], 0
        n = min(len(sig), N - i)
        if n > 0:
            self.x[i:i + n] += sig[:n] * g


drums, bass, music, fx, send = Bus(), Bus(), Bus(), Bus(), Bus()
kicks = []

# ------------------------------------------------------------------ барабаны

def kick(big=False):
    t = T(0.5 if big else 0.32)
    f = 48 + 150 * np.exp(-t / 0.025) + 300 * np.exp(-t / 0.003)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.25 if big else 0.11))
    s += 0.6 * hp(rng.standard_normal(len(t)), 2500) * np.exp(-t / 0.003)
    return np.tanh(2.5 * s) * 0.95


def snare(v=1.0, long=False):
    t = T(0.35 if long else 0.22)
    n = bp(rng.standard_normal(len(t)), 1200, 9000) * np.exp(-t / (0.11 if long else 0.07))
    tone = np.sin(2 * np.pi * np.cumsum(185 + 90 * np.exp(-t / 0.008)) / SR) * np.exp(-t / 0.045)
    crack = hp(rng.standard_normal(len(t)), 4000) * np.exp(-t / 0.006)
    return np.tanh((0.8 * n + 0.9 * tone + 0.6 * crack) * 1.8) * 0.75 * v


def hat(v=1.0, open_=False):
    t = T(0.22 if open_ else 0.05)
    n = hp(rng.standard_normal(len(t)), 8000, 4)
    return n * np.exp(-t / (0.07 if open_ else 0.012)) * 0.2 * v


def ride():
    t = T(0.45)
    s = sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (3510, 4730, 5880, 7330)) / 4
    s = hp(s + 0.6 * rng.standard_normal(len(t)), 6000) * np.exp(-t / 0.18)
    return s * 0.06


def tick():
    t = T(0.04)
    return np.sin(2 * np.pi * 2600 * t) * np.exp(-t / 0.006) * 0.25


# ------------------------------------------------------------------ синты

def reese(m, dur, cut=650, lfo=0.5, drive=2.2):
    t = T(dur + 0.02)
    n = len(t)
    f = mtof(m)
    s = saw(osc_ph(f * 1.006, n)) + saw(osc_ph(f * 0.994, n)) + 0.6 * saw(osc_ph(f * 2.003, n))
    wob = cut * (1 + 0.7 * np.sin(2 * np.pi * lfo * t / (B * 4) - np.pi / 2))
    # 3 фиксированных фильтра + кроссфейд по LFO ≈ движущийся фильтр
    lo, mid, hi = lp(s, cut * 0.4, 4), lp(s, cut, 4), lp(s, cut * 1.8, 4)
    k = np.clip((wob - cut * 0.3) / (cut * 1.4), 0, 1)
    y = np.where(k < 0.5, lo * (1 - 2 * k) + mid * 2 * k, mid * (2 - 2 * k) + hi * (2 * k - 1))
    env = np.minimum(1, t / 0.006) * np.clip((dur + 0.02 - t) / 0.02, 0, 1)
    y = np.tanh(drive * y * env) * 0.42
    sub = np.sin(2 * np.pi * osc_ph(f, n)) * env * 0.4
    return hp(y, 90), sub


def pad(notes, dur, cut=1100, g=0.05):
    t = T(dur + 0.5)
    n = len(t)
    L = np.zeros(n); R = np.zeros(n)
    for m in notes:
        for d, p in ((-0.11, -0.8), (0.0, 0.0), (0.11, 0.8)):
            v = saw(osc_ph(mtof(m) * 2 ** (d / 12), n))
            L += v * (1 - p); R += v * (1 + p)
    env = np.minimum(1, t / 0.35) * np.where(t > dur, np.exp(-(t - dur) / 0.2), 1)
    return np.stack([lp(L, cut), lp(R, cut)], 1) * (env * g)[:, None]


def pluck(m, dur, cut):
    t = T(dur + 0.04)
    n = len(t)
    s = 0.55 * saw(osc_ph(mtof(m), n)) + 0.45 * np.sign(np.sin(2 * np.pi * osc_ph(mtof(m) * 1.003, n)))
    env = np.minimum(1, t / 0.002) * np.exp(-t / (dur * 0.5))
    return lp(s * env, cut) * 0.2


def stab(notes, bright=5000, d=0.45):
    t = T(d)
    n = len(t)
    s = sum(saw(osc_ph(mtof(m) * 2 ** (x / 12), n)) for m in notes for x in (-0.13, 0.13))
    env = np.exp(-t / 0.11) * np.minimum(1, t / 0.003)
    return np.tanh(lp(s * env, bright) * 0.6) * 0.38


def lead(m, dur, glide_from=None):
    t = T(dur + 0.04)
    n = len(t)
    f = np.full(n, mtof(m))
    if glide_from:
        f = mtof(m) + (mtof(glide_from) - mtof(m)) * np.exp(-t / 0.03)
    f = f * (1 + 0.006 * np.sin(2 * np.pi * 6 * t) * np.clip(t / 0.2 - 0.5, 0, 1))
    ph = osc_ph(f, n)
    s = 0.5 * saw(ph) + 0.5 * saw(ph * 1.004 + 0.3)
    env = np.minimum(1, t / 0.006) * np.where(t > dur, np.exp(-(t - dur) / 0.03), 1)
    return np.tanh(lp(s * env, 4200) * 1.4) * 0.17


def impact(dur=1.8, g=1.0):
    t = T(dur)
    sub = np.sin(2 * np.pi * np.cumsum(28 + 55 * np.exp(-t / 0.22)) / SR) * np.exp(-t / 0.65)
    n = lp(rng.standard_normal(len(t)), 2200) * np.exp(-t / 0.16)
    return np.tanh(1.6 * (sub + 0.5 * n)) * 0.8 * g


def riser(dur, f0=250, f1=11000, g=0.5):
    t = T(dur)
    k = t / dur
    nz = sweep_lp(hp(rng.standard_normal(len(t)), 150), f0, f1, 40)
    tone = np.sin(2 * np.pi * np.cumsum(110 * 2 ** (4 * k ** 1.3)) / SR) * 0.25
    return (nz * 0.8 + tone) * k ** 2.2 * g


def downlifter(dur=1.2):
    t = T(dur)
    nz = sweep_lp(rng.standard_normal(len(t)), 9000, 200, 30)
    return nz * np.exp(-t / (dur * 0.4)) * 0.35


def zap_up(dur=0.7):
    t = T(dur)
    f = 60 * 2 ** (6 * (t / dur) ** 1.5)
    s = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.3 + hp(rng.standard_normal(len(t)), 2000) * 0.25
    return lp(s, 6000) * np.minimum(1, t / 0.02) * np.exp(-t / dur * 0.6) * 0.55


def zap_down(dur=1.1):
    t = T(dur)
    f = 1800 * 2 ** (-7 * t / dur)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.4 + np.sign(np.sin(np.pi * np.cumsum(f) / SR)) * 0.1
    return s * np.exp(-t / (dur * 0.45)) * 0.7


def blip(m, dur=0.08):
    t = T(dur)
    f = mtof(m) * np.where(t < dur / 2, 1, 2)
    return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.exp(-t / dur) * 0.14


# ------------------------------------------------------------------ гармония
# Am | F | Dm | E  (гармонический минор — E мажор держит напряжение)
CH = [[57, 60, 64], [57, 60, 65], [57, 62, 65], [56, 59, 64]]
RT = [33, 29, 38, 28]


def bar(b):
    return int(b // 4) % 4


# ------------------------------------------------------------------ аранжировка
fx.add(zap_up(), POWER_ON, 0.9)
send.add(zap_up(), POWER_ON, 0.25)
fx.add(riser(FIRST - 0.2, 150, 5000, 0.45), 0.2)

KICK = {0: 1.0, 10: 0.9}
SNR = {4: 1.0, 12: 1.0}
GHOST = {7: 0.22, 9: 0.15, 14: 0.25}
HATV = [1, .35, .7, .35]


def full_bar_drums(b0, last_fill=False):
    for s in range(16):
        t = tb(b0) + s * S16
        if s in KICK:
            drums.add(kick(), t, KICK[s]); kicks.append(t)
        if s in SNR:
            drums.add(snare(), t, 1.0); send.add(snare(), t, 0.3)
        if s in GHOST and not (last_fill and s >= 12):
            drums.add(snare(GHOST[s]), t, 1.0, 0.15)
        drums.add(hat(HATV[s % 4]), t, 0.9, 0.25 if s % 2 else -0.15)
        if s % 4 == 2:
            drums.add(ride(), t, 1.0, -0.3)
        if last_fill and s >= 13:
            drums.add(snare(0.5 + 0.15 * (s - 13)), t, 1.0, (s - 14) * 0.3)


def bass_bar(b0, oct_=0, cut=650, g=1.0):
    r = RT[bar(b0)] + oct_
    # длинная нота на сильную, короткий ответ октавой выше на шаг 10
    hi_, sub = reese(r, 10 * S16 * 0.97, cut)
    bass.add(hi_, tb(b0), g); bass.add(sub, tb(b0), g)
    hi_, sub = reese(r + 12, 6 * S16 * 0.9, cut * 1.3)
    bass.add(hi_, tb(b0) + 10 * S16, g * 0.8); bass.add(sub * 0.5, tb(b0) + 10 * S16, g)


for b0 in range(0, NB, 4):
    ch = CH[bar(b0)]
    sec_drop = DROP <= b0 < FILL or b0 >= FINAL
    in_cave = CAVE <= b0 < FINAL

    # пэд (всегда, в пещере — ниже и темнее)
    p = pad([n - 12 for n in ch] if in_cave else ch, 4 * B, 700 if in_cave or b0 < DROP else 1500,
            0.06 if in_cave else 0.045)
    music.add(p, tb(b0)); send.add(p, tb(b0), 0.5)

    if b0 < DROP:
        # интро: тикающие хэты, бочка на сильную, бас под фильтром
        for s in range(16):
            t = tb(b0) + s * S16
            drums.add(hat(HATV[s % 4] * (0.6 + 0.4 * b0 / DROP)), t, 0.7, 0.2)
            if s % 4 == 3:
                drums.add(tick(), t, 0.8, -0.4)
        drums.add(kick(), tb(b0), 0.75); kicks.append(tb(b0))
        if b0 >= 4:
            drums.add(kick(), tb(b0) + 10 * S16, 0.6); kicks.append(tb(b0) + 10 * S16)
        hi_, sub = reese(RT[bar(b0)], 4 * B * 0.98, 280 + 60 * b0 / 4, 0.5, 1.6)
        bass.add(hi_, tb(b0), 0.8); bass.add(sub, tb(b0), 0.8)
        # тревожный пульс восьмыми на квинте
        for e in range(8):
            music.add(pluck(76 if e % 2 else 64, B / 2 * 0.5, 1800 + 300 * b0 / 4), tb(b0) + e * B / 2,
                      0.35 + 0.1 * b0 / 4, 0.4 if e % 2 else -0.4)
    elif sec_drop:
        last = (b0 + 4) % 16 == 0 or b0 + 4 == FILL
        full_bar_drums(b0, last_fill=last)
        bass_bar(b0)
        notes = ch + [n + 12 for n in ch]
        for e in range(8):     # арпеджио 8-ми, в духе 80-х
            m = notes[[0, 2, 4, 2, 5, 3, 1, 4][e]]
            x = pluck(m, B / 2 * 0.8, 3600)
            music.add(x, tb(b0) + e * B / 2, 0.75, -0.35 if e % 2 else 0.35); send.add(x, tb(b0) + e * B / 2, 0.15)
    elif in_cave:
        # полутемп: бочка на 1, снейр на 3, тяжёлый низ
        for k in range(4):
            t = tb(b0 + k)
            drums.add(hat(0.7), t + B / 2, 0.8, 0.3)
            if k == 0:
                drums.add(kick(True), t, 1.0); kicks.append(t)
            if k == 2:
                drums.add(snare(1.0, True), t, 1.0); send.add(snare(1.0, True), t, 0.6)
            if k == 3:
                drums.add(kick(), t + B / 2, 0.8); kicks.append(t + B / 2)
        hi_, sub = reese(RT[bar(b0)], 4 * B * 0.98, 380, 1.0, 3.0)
        bass.add(hi_, tb(b0), 1.0); bass.add(sub, tb(b0), 1.1)

# быстрые склейки: брейк-статтер + нарастающая дробь, перед пещерой — пауза
for i in range((CAVE - FILL) * 4):
    t = tb(FILL) + i * S16
    k = i / ((CAVE - FILL) * 4)
    if t >= tb(CAVE) - B / 2:
        break
    step = i % 16
    if i < (CAVE - FILL) * 2:            # первая половина — ломаный бит
        if step in (0, 6, 10):
            drums.add(kick(), t, 0.9); kicks.append(t)
        if step in (4, 12):
            drums.add(snare(), t)
        drums.add(hat(HATV[i % 4]), t, 0.8, 0.2)
    else:                                 # вторая — дробь 16-ми
        drums.add(snare(0.35 + 0.6 * k), t, 1.0, (i % 2 - 0.5) * 0.4)
        if i % 4 == 0:
            drums.add(kick(), t, 0.8); kicks.append(t)
# бас в быстрых склейках: одна длинная нота с поднимающимся фильтром
hi_, sub = reese(RT[bar(FILL)], (CAVE - FILL) * B - B / 2, 500, 2.0, 2.6)
hi_ = sweep_lp(hi_, 400, 5000, 24)
bass.add(hi_, tb(FILL), 0.9); bass.add(sub, tb(FILL), 0.8)

# райзеры
fx.add(riser(4 * B, 300, 9000, 0.5), tb(DROP - 4))
fx.add(riser((CAVE - FILL) * B - B / 2, 400, 13000, 0.55), tb(FILL))
fx.add(riser(2 * B, 300, 8000, 0.35), tb(FINAL - 2))
# снейр-ролл перед дропом
for i in range(8):
    drums.add(snare(0.3 + 0.08 * i), tb(DROP - 2) + i * S16, 1.0, (i % 2 - 0.5) * 0.3)

# удары на каждую склейку
for b in CUTS[1:-1]:
    t = tb(b)
    ch = CH[bar(b)]
    big = b in (DROP, CAVE, FINAL)
    if big:
        fx.add(impact(2.0 if b == CAVE else 1.6), t, 1.0 if b == CAVE else 0.8)
        send.add(impact(), t, 0.3)
        drums.add(hat(1.0, True), t, 1.2)
        fx.add(downlifter(), t, 0.7)
    if FILL <= b <= CAVE:
        fx.add(blip(ch[2] + 24 + (b - FILL)), t, 1.0, 0.25)
        fx.add(blip(ch[0] + 24 + (b - FILL)), t + S16, 0.8, -0.25)
    s = stab([n + 12 for n in ch], 6500 if b >= DROP else 3200)
    music.add(s, t, 0.8 if b >= DROP else 0.55); send.add(s, t, 0.4)

# мелодия финала (80s-лид), над F/Dm/E
MEL = [(0, 81, 1.0, None), (1, 79, .5, None), (1.5, 77, .5, None), (2, 76, 1.5, None), (3.5, 74, .5, None),
       (4, 77, 1.0, 76), (5, 76, .5, None), (5.5, 74, .5, None), (6, 76, 2.0, 74)]
for o, m, d, g in MEL:
    if FINAL + o < NB:
        x = lead(m, d * B * 0.92, g)
        music.add(x, tb(FINAL + o), 1.0, 0.05); send.add(x, tb(FINAL + o), 0.5)

# выключение автомата
fx.add(zap_down(), END, 0.9); send.add(zap_down(), END, 0.5)
fx.add(impact(2.4), END, 0.6)
s = stab([45, 52, 57, 64], 2500, 0.8)
music.add(s, END, 0.7); send.add(s, END, 0.8)

# ------------------------------------------------------------------ микс
sc = np.ones(N)
seg = 1 - 0.7 * np.exp(-np.arange(int(0.25 * SR)) / SR / 0.06)
for t in kicks:
    i = int(t * SR)
    n = min(len(seg), N - i)
    if n > 0:
        sc[i:i + n] = np.minimum(sc[i:i + n], seg[:n])
bass.x *= (0.25 + 0.75 * sc)[:, None]
music.x *= (0.45 + 0.55 * sc)[:, None]

# пинг-понг дилей (3/8) на музыку
d = int(3 * B / 2 * SR)
dl = np.zeros_like(music.x)
mono = music.x.sum(1) * 0.5
for k in range(1, 4):
    if d * k < N:
        dl[d * k:, k % 2] += mono[:-d * k] * 0.3 ** k
dl = lp(hp(dl, 300), 4000)

ir_t = T(1.8)
ir = rng.standard_normal((len(ir_t), 2)) * np.exp(-ir_t / 0.42)[:, None]
ir = lp(ir, 6000)
ir /= np.sqrt((ir ** 2).sum(0))
rv = np.stack([fftconvolve(send.x[:, c], ir[:, c])[:N] for c in range(2)], 1)
rv = hp(rv, 300)

mix = drums.x * 1.0 + bass.x * 0.9 + music.x * 1.25 + fx.x * 0.8 + dl * 0.45 + rv * 0.5
mix = lp(hp(mix, 28), 15500, 4)

# мастер: медленная компрессия + софт-клип
env = np.sqrt(np.maximum(lp((mix ** 2).mean(1), 6), 0) + 1e-9)
ref = np.percentile(env, 90)
mix *= np.minimum(1.6, (ref / env) ** 0.4)[:, None] / ref * 0.25
mix = np.tanh(mix * 1.5) / np.tanh(1.5)
mix = lp(mix, 17000, 4)
mix /= np.abs(mix).max() / 0.8

n = int(TOTAL * SR)
mix = mix[:n]
f = int(0.25 * SR)
mix[-f:] *= np.linspace(1, 0, f)[:, None]
mix[:int(0.01 * SR)] *= np.linspace(0, 1, int(0.01 * SR))[:, None]
sf.write(out, mix, SR, subtype="PCM_24")
print(f"{out}: {TOTAL:.2f}s, {BPM} bpm, cuts {CUTS}")
