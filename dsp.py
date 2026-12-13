"""
Motor de audio de VozLoca (v2).
Todo vectorizado con numpy para correr en tiempo real con bloques de 256 muestras.

Cadena:
  entrada -> HPF -> graves (shelf 150 Hz) -> presencia (3.5 kHz) -> aire (shelf 10 kHz)
  -> compresor
  -> [pitch shift (+vibrato) -> corrección de formantes]  mezclado con la voz original
  -> robot (ring mod) -> delay corto (comb) -> chorus -> drive
  -> MEDIO: ruido/estática + crujidos -> bitcrush -> filtro pasa-banda (radio/teléfono/megáfono)
  -> reverb -> volumen -> limitador suave
"""
import os
import json
import math
import numpy as np
from scipy.signal import lfilter, butter, sosfilt, sosfilt_zi


# ====================================================================== filtros
def biquad(kind, f0, sr, q=0.707, gain_db=0.0):
    """Coeficientes RBJ (Audio EQ Cookbook)."""
    A = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * min(f0, sr * 0.45) / sr
    c, s = math.cos(w0), math.sin(w0)
    alpha = s / (2 * q)
    if kind == "highpass":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
        a = [1 + alpha, -2 * c, 1 - alpha]
    elif kind == "peak":
        b = [1 + alpha * A, -2 * c, 1 - alpha * A]
        a = [1 + alpha / A, -2 * c, 1 - alpha / A]
    elif kind in ("lowshelf", "highshelf"):
        sq = 2 * math.sqrt(A) * alpha
        if kind == "lowshelf":
            b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
            a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
        else:
            b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
            a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
    else:
        raise ValueError(kind)
    b = np.array(b) / a[0]
    a = np.array(a) / a[0]
    return b, a


class Biquad:
    def __init__(self):
        self.ba = (np.array([1.0, 0, 0]), np.array([1.0, 0, 0]))
        self.zi = np.zeros(2)
        self.key = None

    def set(self, key, ba_fn):
        if key != self.key:
            self.key = key
            self.ba = ba_fn()

    def process(self, x):
        b, a = self.ba
        y, self.zi = lfilter(b, a, x, zi=self.zi)
        return y


class BandFilter:
    """Pasa-banda de 4º orden (Butterworth) para simular radio, teléfono, megáfono..."""

    def __init__(self, sr):
        self.sr = sr
        self.key = None
        self.sos = None
        self.zi = None

    def process(self, x, lo, hi):
        ny = self.sr / 2
        use_lo, use_hi = lo > 30, hi < min(18000, ny * 0.9)
        key = (round(lo), round(hi), use_lo, use_hi)
        if not (use_lo or use_hi):
            self.key = key
            return x
        if key != self.key:
            self.key = key
            if use_lo and use_hi:
                self.sos = butter(4, [lo / ny, hi / ny], btype="bandpass", output="sos")
            elif use_lo:
                self.sos = butter(4, lo / ny, btype="highpass", output="sos")
            else:
                self.sos = butter(4, hi / ny, btype="lowpass", output="sos")
            self.zi = sosfilt_zi(self.sos) * 0.0
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y


# ====================================================================== dinámica
class Compressor:
    """Compresor por bloque con ataque/release y rampa de ganancia (sin clicks)."""

    def __init__(self, sr, block):
        self.env = 0.0
        self.gain = 1.0
        bt = block / sr
        self.att = math.exp(-bt / 0.004)
        self.rel = math.exp(-bt / 0.120)

    def process(self, x, threshold_db, ratio, makeup_db):
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        coef = self.att if rms > self.env else self.rel
        self.env = coef * self.env + (1 - coef) * rms
        lvl_db = 20 * math.log10(self.env + 1e-9)
        over = lvl_db - threshold_db
        gr_db = over - over / max(1.0, ratio) if over > 0 else 0.0
        target = 10 ** ((makeup_db - gr_db) / 20)
        ramp = np.linspace(self.gain, target, len(x), endpoint=False)
        self.gain = target
        return x * ramp


class Expander:
    """Expander (inverso del compresor): reduce el nivel de las partes por debajo del umbral,
    útil para bajar el ruido de fondo sin cortarlo bruscamente como una puerta."""

    def __init__(self, sr, block):
        self.env = 0.0
        self.gain = 1.0
        bt = block / sr
        self.att = math.exp(-bt / 0.006)
        self.rel = math.exp(-bt / 0.150)

    def process(self, x, threshold_db, ratio, makeup_db):
        """ratio > 1: por cada dB por debajo del umbral se reduce ratio dB."""
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        coef = self.att if rms > self.env else self.rel
        self.env = coef * self.env + (1 - coef) * rms
        lvl_db = 20 * math.log10(self.env + 1e-9)
        under = threshold_db - lvl_db
        gr_db = under - under / max(1.0, ratio) if under > 0 else 0.0
        target = 10 ** ((makeup_db - gr_db) / 20)
        ramp = np.linspace(self.gain, target, len(x), endpoint=False)
        self.gain = target
        return x * ramp


class DeClipper:
    """Intenta reparar muestras saturadas (clipped, valor +-1.0) mediante interpolacion
    espectral simple. No es magia, pero recupera picos levemente recortados."""

    def __init__(self):
        self.prev = None

    def process(self, x, amount):
        if amount <= 0:
            return x
        y = x.copy()
        # detectar muestras en saturacion (cerca de +-1)
        clip_mask = np.abs(y) > 0.98
        if not clip_mask.any():
            return y
        # interpolar linealmente sobre los segmentos clipados
        idx = np.arange(len(y))
        good = ~clip_mask
        if good.sum() < 2:
            return y
        y[clip_mask] = np.interp(idx[clip_mask], idx[good], y[good])
        # mezclar segun el amount para no cambiar demasiado el sonido
        return (1.0 - amount) * x + amount * y


# ====================================================================== tono
class PitchShifter:
    """Pitch shift de baja latencia con línea de retardo de dos cabezas
    (técnica de los harmonizers/pedales). Desplaza tono Y formantes."""

    def __init__(self, sr, window_ms=40.0, size=1 << 16):
        self.buf = np.zeros(size, np.float32)
        self.mask = size - 1
        self.w = 0
        self.W = window_ms * sr / 1000.0
        self.phase = 0.0

    def process(self, x, semitones):
        n = len(x)
        ar = np.arange(n)
        self.buf[(self.w + ar) & self.mask] = x
        ratio = 2 ** (semitones / 12.0)
        step = (1.0 - ratio) / self.W
        ph = (self.phase + step * (ar + 1)) % 1.0
        self.phase = float(ph[-1])
        out = np.zeros(n, np.float64)
        base = self.w + ar
        for off in (0.0, 0.5):
            p = (ph + off) % 1.0
            pos = base - (p * self.W + 2.0)
            i0 = np.floor(pos).astype(np.int64)
            frac = pos - i0
            a = self.buf[i0 & self.mask]
            b = self.buf[(i0 + 1) & self.mask]
            out += (1.0 - np.abs(2.0 * p - 1.0)) * (a + frac * (b - a))
        self.w = (self.w + n) & self.mask
        return out


class STFT:
    """Marco STFT en tiempo real (ventana 1024, salto 256, sqrt-Hann) con FIFO:
    acepta bloques de cualquier tamaño. Latencia = N muestras (~21 ms a 48 kHz)."""

    def __init__(self, N=1024, H=256):
        self.N, self.H = N, H
        self.win = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N))
        self.frame = np.zeros(N)
        self.acc = np.zeros(N)
        self.fin = np.zeros(0)
        self.fout = np.zeros(H)

    def process(self, x, fn):
        self.fin = np.concatenate([self.fin, x])
        outs = []
        H, N = self.H, self.N
        while len(self.fin) >= H:
            hop, self.fin = self.fin[:H], self.fin[H:]
            self.frame[:-H] = self.frame[H:]
            self.frame[-H:] = hop
            Y = fn(np.fft.rfft(self.frame * self.win))
            self.acc += np.fft.irfft(Y, N) * self.win * 0.5
            outs.append(self.acc[:H].copy())
            self.acc[:-H] = self.acc[H:]
            self.acc[-H:] = 0.0
        if outs:
            self.fout = np.concatenate([self.fout] + outs)
        y, self.fout = self.fout[:len(x)], self.fout[len(x):]
        return y


class FormantShifter:
    """Mueve la envolvente espectral (formantes = 'tamaño de la garganta')
    sin cambiar el tono. Envolvente cepstral sobre STFT. Latencia ≈ 21 ms."""

    def __init__(self, sr, N=1024, H=256):
        self.stft = STFT(N, H)
        self.N = N
        self.lifter = max(20, int(sr / 600))  # ~1.7 ms: suaviza armónicos, conserva formantes
        self.bins = np.arange(N // 2 + 1, dtype=np.float64)
        self.k = 1.0

    def _fn(self, X):
        logmag = np.log(np.abs(X) + 1e-9)
        c = np.fft.irfft(logmag, self.N)
        L = self.lifter
        c[L:self.N - L + 1] = 0.0
        env = np.fft.rfft(c).real
        env_w = np.interp(self.bins / self.k, self.bins, env, right=env[-1] - 6.0)
        return X * np.exp(np.clip(env_w - env, -9.0, 2.5))

    def process(self, x, semitones):
        self.k = 2 ** (semitones / 12.0)
        return self.stft.process(x, self._fn)


class PVShifter:
    """Cambio de tono + formantes de ALTA CALIDAD (vocoder de fase con bloqueo de fase por picos,
    Laroche-Dolson). Desplaza cada armónico como bloque (conserva su forma), y la envolvente
    (formantes) se maneja aparte: así una voz masculina subida suena a mujer y no a 'ardilla'.
    Ventana 2048 / salto 512 → latencia ≈ 43 ms."""

    def __init__(self, sr, N=2048, H=512):
        self.stft = STFT(N, H)
        self.N, self.H, self.K = N, H, N // 2 + 1
        self.bins = np.arange(self.K, dtype=np.float64)
        self.ibins = np.arange(self.K)
        self.prev_ph = np.zeros(self.K)
        self.syn_ph = np.zeros(self.K)
        self.lifter = max(20, int(sr / 600))
        self.ratio = 1.0
        self.fk = 1.0
        self.adv_bin = 2 * np.pi * self.bins * H / N

    def _env(self, logm):
        c = np.fft.irfft(logm, self.N)
        L = self.lifter
        c[L:self.N - L + 1] = 0.0
        return np.fft.rfft(c).real

    def _fn(self, X):
        N, H, K = self.N, self.H, self.K
        mag = np.abs(X) + 1e-12
        ph = np.angle(X)
        dphi = ph - self.prev_ph - self.adv_bin
        self.prev_ph = ph
        dphi = (dphi + np.pi) % (2 * np.pi) - np.pi
        wtrue = self.bins + dphi * N / (2 * np.pi * H)          # frecuencia real (en bins)
        logm = np.log(mag)
        env = self._env(logm)
        m = mag
        thr = m.max() * 1e-5
        pk = np.where((m[1:-1] > m[:-2]) & (m[1:-1] >= m[2:]) & (m[1:-1] > thr))[0] + 1
        if len(pk) == 0:
            self.syn_ph = self.syn_ph + self.adv_bin
            return np.zeros(K, complex)
        reg = np.searchsorted((pk[:-1] + pk[1:]) / 2.0, self.bins)  # región de cada bin → su pico
        Tp = np.rint(wtrue[pk] * self.ratio).astype(np.int64)
        t = self.ibins + (Tp - pk)[reg]
        valid = (t >= 1) & (t < K)
        Tc = np.clip(Tp, 0, K - 1)
        peak_ph = self.syn_ph[Tc] + 2 * np.pi * wtrue[pk] * self.ratio * H / N
        rot = (peak_ph - ph[pk])[reg]
        env_w = np.interp(t / self.fk, self.bins, env, right=env[-1] - 6.0)
        newlog = logm - env + env_w
        Y = np.zeros(K, complex)
        tv = t[valid]
        np.add.at(Y, tv, np.exp(newlog[valid] + 1j * (ph[valid] + rot[valid])))
        nz = np.abs(Y) > 0
        self.syn_ph = np.where(nz, np.angle(Y), self.syn_ph + self.adv_bin)
        return Y

    def process(self, x, semitones, formant_semitones):
        self.ratio = 2 ** (semitones / 12.0)
        self.fk = 2 ** (formant_semitones / 12.0)
        return self.stft.process(x, self._fn)


# ====================================================================== efectos
class CombDelay:
    """Delay corto con feedback (6-35 ms): timbre metálico/'granular'/bocina."""

    def __init__(self, sr, block, size=1 << 15):
        self.sr = sr
        self.min_d = block + 1  # para poder vectorizar el feedback
        self.buf = np.zeros(size, np.float64)
        self.mask = size - 1
        self.w = 0

    def process(self, x, ms, feedback):
        n = len(x)
        D = max(self.min_d, int(ms * self.sr / 1000.0))
        ar = np.arange(n)
        y = x + feedback * self.buf[(self.w + ar - D) & self.mask]
        self.buf[(self.w + ar) & self.mask] = y
        self.w = (self.w + n) & self.mask
        return y


class Chorus:
    def __init__(self, sr, size=1 << 14):
        self.sr = sr
        self.buf = np.zeros(size, np.float64)
        self.mask = size - 1
        self.w = 0
        self.lfo = 0.0

    def process(self, x, rate_hz=0.8, base_ms=14.0, depth_ms=4.0):
        n = len(x)
        ar = np.arange(n)
        self.buf[(self.w + ar) & self.mask] = x
        lfo = self.lfo + 2 * math.pi * rate_hz * ar / self.sr
        self.lfo = float((lfo[-1] + 2 * math.pi * rate_hz / self.sr) % (2 * math.pi))
        pos = self.w + ar - (base_ms + depth_ms * np.sin(lfo)) * self.sr / 1000.0
        i0 = np.floor(pos).astype(np.int64)
        frac = pos - i0
        a = self.buf[i0 & self.mask]
        b = self.buf[(i0 + 1) & self.mask]
        self.w = (self.w + n) & self.mask
        return a + frac * (b - a)


_IR_CACHE = {}


def make_ir(sr, size):
    """Respuesta al impulso sintética de un cuarto: reflexiones tempranas + cola difusa
    que se apaga más rápido en agudos (como un lugar real). size 0 = cabina, 1 = catedral."""
    key = (sr, round(size, 2))
    if key in _IR_CACHE:
        return _IR_CACHE[key]
    rng = np.random.default_rng(7)
    rt = 0.25 + 3.6 * size ** 1.6                       # RT60 en segundos
    L = int(sr * min(rt * 1.05 + 0.05, 4.2))
    t = np.arange(L) / sr
    nz = rng.standard_normal(L)
    lo = sosfilt(butter(2, 400 / (sr / 2), output="sos"), nz)
    hi = sosfilt(butter(2, 3500 / (sr / 2), btype="highpass", output="sos"), nz)
    mid = nz - lo - hi
    dec = lambda r: np.exp(-6.91 * t / max(0.05, r))  # noqa: E731
    tail = lo * dec(rt * 1.15) + mid * dec(rt) + hi * dec(rt * 0.45)
    tail *= np.minimum(1.0, t / (0.01 + 0.04 * size))  # la cola crece suave
    er = np.zeros(L)
    for k in range(10):                                  # reflexiones tempranas
        d = int(sr * (0.004 + (0.006 + 0.03 * size) * (k + rng.random()) / 3))
        if d < L:
            er[d] += (0.75 ** k) * (1 if rng.random() > 0.5 else -1)
    ir = 0.6 * er + tail
    pre = np.zeros(int(sr * (0.003 + 0.025 * size)))
    ir = np.concatenate([pre, ir])
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-12
    _IR_CACHE[key] = ir
    return ir


class Reverb:
    """Reverb por CONVOLUCIÓN particionada (suena a cuarto real, sin el timbre metálico
    de las reverbs de combs). Particiones de 256 muestras, FFT de 512."""

    def __init__(self, sr, block):
        self.sr = sr
        self.B = 256
        self.size = None
        self.H = None
        self.fdl = None
        self.prev = np.zeros(self.B)
        self.fin = np.zeros(0)
        self.fout = np.zeros(self.B)

    def _setup(self, size):
        ir = make_ir(self.sr, size)
        B = self.B
        P = int(np.ceil(len(ir) / B))
        ir = np.concatenate([ir, np.zeros(P * B - len(ir))]).reshape(P, B)
        self.H = np.fft.rfft(np.concatenate([ir, np.zeros((P, B))], axis=1), axis=1)
        self.fdl = np.zeros_like(self.H)
        self.size = size

    def process(self, x, size):
        size = round(float(size), 2)
        if size != self.size:
            self._setup(size)
        B = self.B
        self.fin = np.concatenate([self.fin, x])
        outs = []
        while len(self.fin) >= B:
            blk, self.fin = self.fin[:B], self.fin[B:]
            X = np.fft.rfft(np.concatenate([self.prev, blk]))
            self.prev = blk
            self.fdl = np.roll(self.fdl, 1, axis=0)
            self.fdl[0] = X
            y = np.fft.irfft(np.einsum("pk,pk->k", self.fdl, self.H), 2 * B)[B:]
            outs.append(y)
        if outs:
            self.fout = np.concatenate([self.fout] + outs)
        y, self.fout = self.fout[:len(x)], self.fout[len(x):]
        return y


# ====================================================================== limpieza y mejora
class NoiseReducer:
    """Supresión de ruido de nivel estudio: filtro de Wiener con estimación 'decision-directed'
    (Ephraim-Malah), que casi no deja ruido 'musical' (burbujas). Detección de voz por cuadro: en
    las pausas baja aún más el ruido. Ruido estimado solo (en vivo) o con un perfil (aprendido o
    automático por toma, mucho más preciso)."""

    def __init__(self, sr):
        self.stft = STFT()
        hop_s = 256 / sr
        self.rise = 10 ** (2.5 / 10 * hop_s)   # el piso de ruido puede subir 2.5 dB/s
        self.noise = None
        self.Pn = None
        self.bias = 4.5
        self.prevA2 = None
        self.g = None
        self.pres = 1.0
        self.v_lo, self.v_hi, self.v_min = 1.1, 1.8, 0.55
        self.profile = None
        self.amount = 0.5

    def _fn(self, X):
        P = X.real ** 2 + X.imag ** 2
        if self.profile is not None and len(self.profile) == len(P):
            noise = self.profile
        else:
            self.Pn = P if self.Pn is None else 0.92 * self.Pn + 0.08 * P
            if self.noise is None:
                self.noise = self.Pn.copy()
            self.noise = np.minimum(self.noise * self.rise, self.Pn)
            noise = self.noise * self.bias
        a = self.amount
        Ne = noise * (1.0 + 2.0 * a) + 1e-12
        gamma = P / Ne
        if self.prevA2 is None:
            self.prevA2 = P.copy()
        xi = 0.98 * self.prevA2 / Ne + 0.02 * np.maximum(gamma - 1.0, 0.0)
        g = xi / (1.0 + xi)
        floor = 10 ** (-(8 + 30 * a) / 20)
        # presencia de voz en el cuadro (banda 150-5000 Hz): en pausas, todo al piso
        snr = float(np.sum(P[3:110]) / np.sum(Ne[3:110]))
        voice = 1.0 if snr > self.v_hi else (0.0 if snr < self.v_lo else (snr - self.v_lo) / (self.v_hi - self.v_lo))
        self.pres = voice if voice > self.pres else 0.94 * self.pres + 0.06 * voice
        g = np.maximum(g * (self.v_min + (1 - self.v_min) * self.pres) if a > 0.3 else g, floor)
        g = np.minimum(g, 1.0)
        if self.g is not None:
            g = np.where(g > self.g, 0.7 * g + 0.3 * self.g, 0.6 * self.g + 0.4 * g)
        self.g = g
        self.prevA2 = (g ** 2) * P
        g = np.convolve(g, (0.25, 0.5, 0.25), "same")
        return X * g

    def process(self, x, amount, profile=None):
        self.amount = amount
        self.profile = profile
        return self.stft.process(x, self._fn)


def _frames_power(audio):
    st = STFT()
    frames = []
    st.process(np.asarray(audio, np.float64), lambda X: (frames.append(X.real ** 2 + X.imag ** 2), X)[1])
    return np.array(frames[4:]) if len(frames) > 8 else np.array(frames)


def learn_noise_profile(audio, sr):
    """Perfil de ruido (potencia media por bin) a partir de un trozo con sólo ruido."""
    F = _frames_power(audio)
    return F.mean(axis=0) if len(F) else None


def auto_noise_profile(audio, sr):
    """Perfil automático: promedia los cuadros más silenciosos de la propia toma (pausas)."""
    F = _frames_power(audio)
    if len(F) < 20:
        return None
    e = F[:, 3:110].sum(axis=1)
    quiet = F[e <= np.percentile(e, 10)]
    return quiet.mean(axis=0) * 1.15 if len(quiet) else None


class Gate:
    """Puerta adaptativa: aprende tu piso de ruido y silencia las pausas (sin cortar la voz,
    aunque grabes bajito). Abre a piso+9 dB, cierra a piso+5 dB, con retención de 150 ms."""

    def __init__(self, sr, block):
        self.g = 1.0
        bt = block / sr
        self.rel = math.exp(-bt / 0.12)
        self.floor = -60.0
        self.rise = 3.0 * bt
        self.open = False
        self.hold = 0
        self.hold_blocks = int(0.2 / bt)
        self.on_db, self.off_db = 7.0, 4.0

    def process(self, x, amount):
        if amount <= 0:
            return x
        rms_db = 20 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-9)
        self.floor = min(self.floor + self.rise, rms_db)
        if rms_db > self.floor + self.on_db:
            self.open, self.hold = True, self.hold_blocks
        elif rms_db < self.floor + self.off_db:
            if self.hold > 0:
                self.hold -= 1
            else:
                self.open = False
        tgt = 1.0 if self.open else 10 ** (-(amount * 36) / 20)
        new = tgt if tgt > self.g else self.rel * self.g + (1 - self.rel) * tgt
        ramp = np.linspace(self.g, new, len(x), endpoint=False)
        self.g = new
        return x * ramp


class HumRemover:
    """Quita zumbido eléctrico (50 o 60 Hz y armónicos)."""

    def __init__(self, sr):
        self.sr = sr
        self.f = None
        self.sos = None
        self.zi = None

    def process(self, x, f):
        if f not in (50, 60):
            return x
        if f != self.f:
            from scipy.signal import iirnotch, tf2sos
            self.f = f
            secs = [tf2sos(*iirnotch(f * k, 35.0, self.sr)) for k in range(1, 5) if f * k < self.sr / 2]
            self.sos = np.vstack(secs)
            self.zi = np.zeros((len(self.sos), 2))
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y


class DeEsser:
    """Suaviza las 'S' y 'CH' muy filosas (banda 5-9.5 kHz dinámica)."""

    def __init__(self, sr, block):
        hi = min(9500, sr * 0.45)
        self.sos = butter(2, [5000 / (sr / 2), hi / (sr / 2)], btype="bandpass", output="sos")
        self.zi = np.zeros((len(self.sos), 2))
        self.g = 1.0

    def process(self, x, amount):
        band, self.zi = sosfilt(self.sos, x, zi=self.zi)
        if amount <= 0:
            return x
        rb = float(np.sqrt(np.mean(band * band))) + 1e-9
        rf = float(np.sqrt(np.mean(x * x))) + 1e-9
        ratio_db = 20 * math.log10(rb / rf)
        thr = -4 - 10 * amount
        red = min(14 * amount, max(0.0, (ratio_db - thr) * 1.5))
        new = 10 ** (-red / 20)
        ramp = np.linspace(self.g, new, len(x), endpoint=False)
        self.g = new
        return x + (ramp - 1.0) * band


class Enhancer:
    """'Mejorar voz': quita barro (300 Hz), suma presencia y aire, y un excitador suave."""

    def __init__(self, sr):
        self.sr = sr
        self.hp, self.mud, self.pres, self.air = Biquad(), Biquad(), Biquad(), Biquad()
        self.exc_sos = butter(2, 3500 / (sr / 2), btype="highpass", output="sos")
        self.exc_zi = np.zeros((len(self.exc_sos), 2))

    def process(self, x, e):
        if e <= 0:
            return x
        sr = self.sr
        q = round(e, 2)
        self.hp.set(("hp",), lambda: biquad("highpass", 70, sr))
        self.mud.set(("m", q), lambda: biquad("peak", 300, sr, q=1.0, gain_db=-4 * q))
        self.pres.set(("p", q), lambda: biquad("peak", 4500, sr, q=0.8, gain_db=4 * q))
        self.air.set(("a", q), lambda: biquad("highshelf", 11000, sr, q=0.7, gain_db=3 * q))
        y = self.air.process(self.pres.process(self.mud.process(self.hp.process(x))))
        hi, self.exc_zi = sosfilt(self.exc_sos, y, zi=self.exc_zi)
        return y + 0.12 * e * np.tanh(4 * hi)


class Leveler:
    """Nivelador automático lento: iguala partes bajas y altas hacia -20 dBFS."""

    def __init__(self, sr, block):
        self.k = 1 - math.exp(-(block / sr) / 0.8)
        self.g_db = 0.0
        self.g = 1.0
        self.floor_db = -60.0
        self.rise = 9.0 * block / sr  # el piso de ruido sube máx. 9 dB/s

    def process(self, x, amount):
        if amount <= 0:
            return x
        rms_db = 20 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-9)
        self.floor_db = min(self.floor_db + self.rise, rms_db)
        if rms_db > max(-45.0, self.floor_db + 12):  # sólo se ajusta cuando hay voz
            want = float(np.clip(-20 - rms_db, -10, 12))
            self.g_db += (want - self.g_db) * self.k
        new = 10 ** (amount * self.g_db / 20)
        ramp = np.linspace(self.g, new, len(x), endpoint=False)
        self.g = new
        return x * ramp


CLEAN_PARAMS = {
    "denoise": ("Reducción de ruido (aire acondicionado, ventilador, calle)", 0, 1, 0.5),
    "gate":    ("Silenciar pausas (puerta adaptativa)", 0, 1, 0.0),
    "expand":  ("Expander: baja el ruido suave sin cortarlo", 0, 1, 0.0),
    "declips": ("Reparar picos recortados (de-clipper)", 0, 1, 0.0),
    "deess":   ("De-esser: suaviza las 'S' filosas", 0, 1, 0.3),
    "enhance": ("Mejorar voz: claridad, presencia y brillo", 0, 1, 0.4),
    "level":   ("Nivelar volumen automáticamente", 0, 1, 0.0),
}
CLEAN_DEFAULTS = {k: v[3] for k, v in CLEAN_PARAMS.items()}
CLEAN_DEFAULTS.update(enabled=False, hum=0, use_profile=False, auto_profile=True,
                      expand_thresh=-45, expand_ratio=2, expand_makeup=0,
                      declips_thresh=0.98)
CLEAN_PRESETS = {
    "Estudio — máxima limpieza": dict(enabled=True, denoise=0.9, gate=0.7, deess=0.45, enhance=0.55, level=0.7),
    "Estándar (recomendado)": dict(enabled=True, denoise=0.6, gate=0.4, deess=0.35, enhance=0.45, level=0.5),
    "Suave (cuarto silencioso)": dict(enabled=True, denoise=0.3, gate=0.0, deess=0.2, enhance=0.3, level=0.3),
    "Cuarto ruidoso / ventilador / A.C.": dict(enabled=True, denoise=0.95, gate=0.8, deess=0.35, enhance=0.55, level=0.6),
    "Celular / grabación lejana": dict(enabled=True, denoise=0.8, gate=0.6, deess=0.25, enhance=0.85, level=0.8),
    "Podcast / locución": dict(enabled=True, denoise=0.6, gate=0.5, deess=0.45, enhance=0.5, level=0.6),
    "Sólo nivelar y pulir (sin quitar ruido)": dict(enabled=True, denoise=0.0, gate=0.0, deess=0.3, enhance=0.4, level=0.7),
}


def upgrade_cleanup(c):
    """Convierte ajustes de versiones anteriores (gate_db) al formato actual."""
    c = dict(c or {})
    if "gate_db" in c:
        g = c.pop("gate_db")
        c.setdefault("gate", 0.0 if g <= -79 else 0.6)
    out = dict(CLEAN_DEFAULTS)
    out.update(c)
    # asegurar que las claves nuevas existan
    for k in ("expand", "declips", "expand_thresh", "expand_ratio", "expand_makeup", "declips_thresh"):
        out.setdefault(k, CLEAN_DEFAULTS.get(k, 0))
    return out


class CleanupChain:
    def __init__(self, sr, block):
        self.rumble = Biquad()
        self.rumble.set("r", lambda: biquad("highpass", 70, sr, q=0.6))
        self.hum = HumRemover(sr)
        self.nr = NoiseReducer(sr)
        self.gate = Gate(sr, block)
        self.exp = Expander(sr, block)
        self.declip = DeClipper()
        self.enh = Enhancer(sr)
        self.dee = DeEsser(sr, block)
        self.lev = Leveler(sr, block)

    def process(self, x, c, profile=None):
        x = self.rumble.process(x)
        x = self.hum.process(x, int(c.get("hum", 0)))
        if c.get("denoise", 0) > 0:
            x = self.nr.process(x, c["denoise"], profile if c.get("use_profile") else None)
        x = self.gate.process(x, c.get("gate", 0.0))
        if c.get("expand", 0) > 0:
            x = self.exp.process(x, c.get("expand_thresh", -45), c.get("expand_ratio", 2), c.get("expand_makeup", 0))
        if c.get("declips", 0) > 0:
            x = self.declip.process(x, c["declips"])
        x = self.enh.process(x, c.get("enhance", 0))
        x = self.dee.process(x, c.get("deess", 0))
        x = self.lev.process(x, c.get("level", 0))
        return x


# ====================================================================== parámetros
# clave: (etiqueta, min, max, por_defecto, pestaña)
PARAMS = {
    "in_gain_db":     ("Ganancia entrada (dB)", -12, 24, 0.0, "EQ y dinámica"),
    "hpf_hz":         ("Filtro pasa-altos (Hz)", 20, 400, 90.0, "EQ y dinámica"),
    "bass_db":        ("Graves / pecho 150 Hz (dB)", -12, 12, 0.0, "EQ y dinámica"),
    "presence_db":    ("Presencia 3.5 kHz (dB)", -9, 9, 2.0, "EQ y dinámica"),
    "air_db":         ("Aire 10 kHz (dB)", -12, 9, 0.0, "EQ y dinámica"),
    "comp_thresh_db": ("Compresor umbral (dB)", -50, 0, -24.0, "EQ y dinámica"),
    "comp_ratio":     ("Compresor ratio", 1, 20, 4.0, "EQ y dinámica"),
    "comp_makeup_db": ("Compresor makeup (dB)", 0, 18, 6.0, "EQ y dinámica"),
    "pitch":          ("Tono (semitonos)", -12, 12, 0.0, "Tono y formantes"),
    "formant":        ("Formantes / tamaño de garganta (semitonos)", -8, 8, 0.0, "Tono y formantes"),
    "pitch_mix":      ("Mezcla (0 voz original → 1 transformada)", 0, 1, 0.0, "Tono y formantes"),
    "pitch_hq":       ("Calidad: 1 = alta (natural)  ·  0 = clásica RC-505", 0, 1, 1.0, "Tono y formantes"),
    "breath":         ("Aire / respiración (voz femenina suave)", 0, 1, 0.0, "Tono y formantes"),
    "vibrato":        ("Vibrato / temblor (semitonos)", 0, 2, 0.0, "Tono y formantes"),
    "vibrato_hz":     ("Vibrato velocidad (Hz)", 1, 10, 5.5, "Tono y formantes"),
    "robot":          ("Robot (ring mod)", 0, 1, 0.0, "Efectos"),
    "robot_hz":       ("Robot frecuencia (Hz)", 20, 600, 60.0, "Efectos"),
    "comb_mix":       ("Delay corto: cantidad", 0, 1, 0.0, "Efectos"),
    "comb_ms":        ("Delay corto: tiempo (ms)", 6, 35, 12.0, "Efectos"),
    "comb_fb":        ("Delay corto: feedback", 0, 0.9, 0.5, "Efectos"),
    "chorus":         ("Chorus", 0, 1, 0.0, "Efectos"),
    "drive":          ("Drive / saturación", 1, 6, 1.0, "Efectos"),
    "band_lo":        ("Medio: corte graves (Hz)", 20, 1000, 20.0, "Radio / medio"),
    "band_hi":        ("Medio: corte agudos (Hz)", 1000, 20000, 20000.0, "Radio / medio"),
    "noise":          ("Estática / ruido de fondo", 0, 1, 0.0, "Radio / medio"),
    "crackle":        ("Crujidos (vinilo / interferencia)", 0, 1, 0.0, "Radio / medio"),
    "crush":          ("Digital / bitcrush (celular, compu)", 0, 1, 0.0, "Radio / medio"),
    "reverb":         ("Reverb: cantidad", 0, 1, 0.0, "Espacio"),
    "reverb_size":    ("Reverb: tamaño del lugar", 0, 1, 0.4, "Espacio"),
    "out_gain_db":    ("Volumen salida (dB)", -24, 12, 0.0, "Espacio"),
}
DEFAULTS = {k: v[3] for k, v in PARAMS.items()}
TABS = ["EQ y dinámica", "Tono y formantes", "Efectos", "Radio / medio", "Espacio"]


# ====================================================================== presets
# Valores de partida basados en guías de cambio de voz y de procesamiento broadcast:
#  - Hombre→Mujer: tono +4..+6 st y formantes +15..20 % (≈ +2.5..+3 st), menos pecho.
#  - Mujer→Hombre: formantes -15 % (≈ -2.8 st), tono -4 st, +3..5 dB en 100-180 Hz.
#  - Radio antigua/teléfono: pasa-banda 300-3400 Hz; megáfono 500-4000 Hz con mucha saturación.
#  - Locutor: HPF 80 Hz, cuerpo en 150 Hz, presencia 3-5 kHz, compresión 4:1 (FM: 10:1).
_T = dict(pitch_mix=1.0, pitch_hq=1.0)       # voz transformada, motor de alta calidad (natural)
_C = dict(pitch_mix=1.0, pitch_hq=0.0)       # voz transformada, motor clásico (sonido RC-505)
_FM = dict(hpf_hz=80, bass_db=4, presence_db=3, air_db=3, comp_thresh_db=-32, comp_ratio=10, comp_makeup_db=13)
_FEM = dict(hpf_hz=140, bass_db=-3, presence_db=1.5, air_db=2.5)   # quita pecho, suma brillo


def _p(*parts, **kw):
    d = {}
    for x in parts:
        d.update(x)
    d.update(kw)
    return d


PRESET_GROUPS = {
    "Locución profesional": {
        "Natural (EQ + compresor)": dict(),
        "Locutor de estudio (cálido)": dict(hpf_hz=80, bass_db=2.5, presence_db=2, air_db=2, comp_thresh_db=-26, comp_makeup_db=8, reverb=0.04, reverb_size=0.08),
        "Locutor radio FM": _p(_FM, drive=1.2),
        "Locutora radio FM (voz femenina)": _p(_FM, hpf_hz=120, bass_db=1, air_db=3.5),
        "Voz comercial / spot publicitario": dict(hpf_hz=90, bass_db=3, presence_db=4, air_db=3, comp_thresh_db=-34, comp_ratio=12, comp_makeup_db=15, drive=1.15),
        "Narrador de documental": dict(hpf_hz=70, bass_db=3, presence_db=1.5, air_db=1.5, comp_thresh_db=-24, comp_ratio=3, reverb=0.05, reverb_size=0.15),
        "Narrador de tráiler (épico)": _p(_T, pitch=-2, formant=-2.5, hpf_hz=60, bass_db=5, presence_db=3, comp_thresh_db=-30, comp_ratio=8, comp_makeup_db=11, drive=1.3, reverb=0.18, reverb_size=0.55),
        "Locutor deportivo (estadio)": dict(hpf_hz=100, presence_db=4, air_db=2, comp_thresh_db=-30, comp_ratio=6, comp_makeup_db=11, reverb=0.12, reverb_size=0.75),
        "Presentador de noticias TV": dict(hpf_hz=110, bass_db=-1, presence_db=3, air_db=1, band_hi=12000, comp_ratio=4),
        "Podcast íntimo": dict(hpf_hz=80, bass_db=2, presence_db=1, air_db=1, comp_thresh_db=-20, comp_ratio=3),
        "Audiolibro / narrador neutro": dict(hpf_hz=80, bass_db=1, presence_db=1.5, air_db=1, comp_thresh_db=-22, comp_ratio=3, reverb=0.03, reverb_size=0.1),
        "ASMR / susurro cercano": dict(hpf_hz=60, bass_db=4, presence_db=-1, air_db=4, comp_thresh_db=-30, comp_ratio=3, comp_makeup_db=10),
    },
    "Voces femeninas": {
        "Hombre → Mujer": _p(_T, _FEM, pitch=7, formant=3.2, breath=0.12),
        "Hombre → Mujer joven": _p(_T, _FEM, pitch=8, formant=3.8, hpf_hz=160, bass_db=-4, air_db=3, breath=0.15),
        "Hombre → Mujer adulta (grave)": _p(_T, _FEM, pitch=4.5, formant=2.3, hpf_hz=120, bass_db=-2, air_db=1.5, breath=0.08),
        "Hombre → Mujer suave (susurrada)": _p(_T, _FEM, pitch=6, formant=3.0, breath=0.35, bass_db=-4, presence_db=-1, air_db=3, comp_thresh_db=-28),
        "Hombre → Locutora de radio": _p(_T, _FM, pitch=5.5, formant=2.8, hpf_hz=130, bass_db=0, air_db=3.5, breath=0.08),
        "Hombre → Chica adolescente": _p(_T, _FEM, pitch=9, formant=4.3, bass_db=-5, air_db=2.5, breath=0.12),
        "Hombre → Abuela": _p(_T, _FEM, pitch=4.5, formant=2.5, vibrato=0.35, vibrato_hz=5.8, band_hi=9000, breath=0.15),
        "Mujer → más dulce": _p(_T, pitch=2, formant=1.5, breath=0.2, air_db=2, bass_db=-1),
        "Mujer → más aguda": _p(_T, pitch=3, formant=1.5, air_db=1.5),
        "Mujer → más grave (contralto)": _p(_T, pitch=-2, formant=-1, bass_db=2),
    },
    "Voces masculinas": {
        "Hombre → más grave (barítono)": _p(_T, pitch=-3, formant=-2, bass_db=3),
        "Hombre muy profundo (bajo)": _p(_T, pitch=-5, formant=-3.5, bass_db=4, presence_db=1),
        "Locutor grave de radio": _p(_T, _FM, pitch=-2, formant=-1.5),
        "Hombre joven": _p(_T, pitch=2, formant=1, bass_db=-1, air_db=1),
        "Chico adolescente": _p(_T, pitch=4, formant=2, bass_db=-2, air_db=1),
        "Mujer → Hombre": _p(_T, pitch=-4, formant=-2.8, hpf_hz=70, bass_db=4, presence_db=1),
        "Mujer → Hombre grave": _p(_T, pitch=-6, formant=-3.5, hpf_hz=60, bass_db=5, presence_db=1),
        "Voz rasposa / ronca": _p(_T, pitch=-1, formant=-1, drive=1.7, bass_db=2, band_hi=9000),
        "Anciano": _p(_T, pitch=1, formant=0.8, vibrato=0.35, vibrato_hz=5.5, hpf_hz=150, bass_db=-2, band_hi=9000),
        "Gigante": _p(_T, pitch=-7, formant=-5, bass_db=4, reverb=0.25, reverb_size=0.7),
    },
    "Niños": {
        "Niño (desde voz de hombre)": _p(_T, pitch=9, formant=5, hpf_hz=180, bass_db=-5, air_db=1),
        "Niña (desde voz de hombre)": _p(_T, pitch=11, formant=5.5, hpf_hz=200, bass_db=-6, air_db=2, breath=0.1),
        "Niño / niña (desde voz de mujer)": _p(_T, pitch=4, formant=3, hpf_hz=180, bass_db=-3, air_db=1),
        "Bebé de caricatura": _p(_T, pitch=12, formant=6, vibrato=0.25, vibrato_hz=6, bass_db=-6),
    },
    "Doblaje y caricaturas": {
        "Héroe épico": _p(_T, pitch=-1, formant=-1, bass_db=3, presence_db=3, comp_ratio=6, comp_makeup_db=9, reverb=0.12, reverb_size=0.4),
        "Villano elegante": _p(_T, pitch=-4, formant=-3, bass_db=4, presence_db=2, reverb=0.1, reverb_size=0.3),
        "Narrador de cuentos": dict(hpf_hz=80, bass_db=2, presence_db=1, air_db=1.5, reverb=0.08, reverb_size=0.2),
        "Pato / caricatura nasal": _p(_C, pitch=5, formant=6, presence_db=6, band_lo=400, band_hi=6000),
        "Ogro": _p(_T, pitch=-8, formant=-6, drive=2, bass_db=5),
        "Bruja": _p(_T, pitch=4, formant=2, drive=1.4, vibrato=0.4, vibrato_hz=6, presence_db=4),
        "Hada": _p(_T, pitch=9, formant=6, chorus=0.4, reverb=0.3, reverb_size=0.5, breath=0.2),
        "Duende / gnomo": _p(_T, pitch=4, formant=7, air_db=2),
        "Zombi": _p(_T, pitch=-3, formant=-2, drive=2, vibrato=0.6, vibrato_hz=3, band_hi=6000, crush=0.15),
        "Demonio": dict(pitch=-10, formant=-6, pitch_mix=0.8, pitch_hq=1.0, drive=2.5, bass_db=4, reverb=0.3, reverb_size=0.7),
        "Fantasma": dict(pitch=3, pitch_mix=0.5, pitch_hq=1.0, vibrato=0.3, vibrato_hz=3, hpf_hz=200, bass_db=-4, chorus=0.5, reverb=0.6, reverb_size=0.9),
        "Voz de Dios (catedral)": dict(pitch=-2, formant=-2, pitch_mix=0.5, pitch_hq=1.0, bass_db=3, chorus=0.3, reverb=0.5, reverb_size=1.0),
    },
    "Radio, teléfono y medios": {
        "Radio antigua AM (años 40)": dict(band_lo=300, band_hi=3400, drive=1.8, noise=0.25, crackle=0.35, comp_thresh_db=-30, comp_ratio=8, comp_makeup_db=12),
        "Radio mal sintonizada": dict(band_lo=400, band_hi=2800, drive=2.2, noise=0.7, crackle=0.6, vibrato=0.15, vibrato_hz=0.7, comp_ratio=8, comp_thresh_db=-30, comp_makeup_db=12),
        "Radio FM en el auto": dict(band_lo=80, band_hi=12000, bass_db=3, comp_thresh_db=-34, comp_ratio=12, comp_makeup_db=14, drive=1.2, reverb=0.05, reverb_size=0.05),
        "Teléfono fijo": dict(band_lo=300, band_hi=3400, comp_thresh_db=-28, comp_ratio=6, comp_makeup_db=10),
        "Celular / videollamada": dict(band_lo=250, band_hi=4000, crush=0.35, comp_ratio=5, comp_thresh_db=-28, comp_makeup_db=9),
        "Walkie-talkie / radio policía": dict(band_lo=500, band_hi=2600, drive=3, noise=0.35, crush=0.2, comp_thresh_db=-34, comp_ratio=12, comp_makeup_db=14),
        "Piloto de avión / intercomunicador": dict(band_lo=400, band_hi=3000, drive=2.5, noise=0.4, comp_thresh_db=-32, comp_ratio=10, comp_makeup_db=12),
        "Transmisión desde el espacio": dict(band_lo=300, band_hi=3000, noise=0.3, crush=0.2, drive=1.5, comb_mix=0.2, comb_ms=7, comb_fb=0.3, comp_ratio=8, comp_thresh_db=-30, comp_makeup_db=11),
        "Megáfono": dict(band_lo=500, band_hi=4000, drive=3.5, comb_mix=0.3, comb_ms=6, comb_fb=0.3, reverb=0.12, reverb_size=0.5, comp_ratio=8, comp_thresh_db=-30, comp_makeup_db=10),
        "Altavoz de aeropuerto / estación": dict(band_lo=250, band_hi=6000, presence_db=3, drive=1.3, reverb=0.3, reverb_size=0.85),
        "Tocadiscos / gramófono": dict(band_lo=250, band_hi=3000, drive=1.4, crackle=0.8, noise=0.15),
        "Bocina pequeña / laptop": dict(band_lo=450, band_hi=7000, drive=1.5, presence_db=3),
        "Juguete parlante": dict(band_lo=600, band_hi=3500, crush=0.5, drive=1.6),
        "Noticiero de guerra (1940)": dict(band_lo=350, band_hi=3000, drive=2.0, noise=0.4, crackle=0.5, reverb=0.1, reverb_size=0.4, comp_ratio=8, comp_thresh_db=-30, comp_makeup_db=12),
    },
    "Espacios y ambientes": {
        "Cabina de locución (seca)": dict(reverb=0.03, reverb_size=0.05),
        "Cuarto pequeño": dict(reverb=0.15, reverb_size=0.15),
        "Sala / living": dict(reverb=0.2, reverb_size=0.35),
        "Baño": dict(reverb=0.35, reverb_size=0.22, presence_db=2),
        "Dentro de un auto": dict(reverb=0.1, reverb_size=0.05, bass_db=3, band_hi=9000),
        "Auditorio / teatro": dict(reverb=0.3, reverb_size=0.6),
        "Iglesia / catedral": dict(reverb=0.45, reverb_size=0.95),
        "Estadio": dict(reverb=0.35, reverb_size=0.85, band_lo=200, band_hi=7000),
        "Cueva": dict(comb_mix=0.3, comb_ms=30, comb_fb=0.4, reverb=0.45, reverb_size=0.8),
        "Bajo el agua": dict(band_lo=80, band_hi=700, chorus=0.6, vibrato=0.5, vibrato_hz=2, comp_makeup_db=10),
    },
    "Ciencia ficción y robots": {
        "Robot": dict(robot=1.0, robot_hz=55, comb_mix=0.7, comb_ms=9, comb_fb=0.6, drive=1.6),
        "Robot clásico años 50": dict(robot=0.8, robot_hz=30, comb_mix=0.5, comb_ms=9, comb_fb=0.5, band_lo=200, band_hi=6000),
        "Asistente virtual / IA femenina": _p(_T, _FEM, pitch=6, formant=3, robot=0.12, robot_hz=220, chorus=0.2, reverb=0.05, reverb_size=0.1),
        "Cyborg": _p(_T, pitch=-2, formant=-2, robot=0.4, robot_hz=90, comb_mix=0.3, comb_ms=6, comb_fb=0.5, drive=1.3),
        "Invasor alien (ring mod)": dict(robot=1.0, robot_hz=30, drive=2.5, band_lo=300, band_hi=4000),
        "Alien": _p(_T, pitch=2, formant=4, robot=0.6, robot_hz=420, chorus=0.5, vibrato=0.5, vibrato_hz=7),
        "Holograma": dict(chorus=0.7, vibrato=0.2, vibrato_hz=7, crush=0.2, reverb=0.2, reverb_size=0.3, robot=0.1, robot_hz=150),
        "Computadora retro": dict(robot=0.5, robot_hz=120, crush=0.7, band_lo=300, band_hi=5000),
    },
    "Personajes (estilo RC-505)": {
        "Voz aguda (\"woman voice\" RC-505)": _p(_C, pitch=6, chorus=0.15),
        "Voz grave (villano)": _p(_C, pitch=-6, chorus=0.1, presence_db=1),
        "Ardilla (+12)": _p(_C, pitch=12),
        "Monstruo (-12)": _p(_C, pitch=-12, drive=2.5, comb_mix=0.3, comb_ms=20, comb_fb=0.4),
        "Doble octava abajo": dict(pitch=-12, pitch_mix=0.5, pitch_hq=0.0, chorus=0.3),
        "Textura granular": dict(comb_mix=0.8, comb_ms=28, comb_fb=0.7, chorus=0.4, pitch=3, pitch_mix=0.4, pitch_hq=0.0),
    },
}

USER_GROUP = "Mis presets"
from paths import USER_PRESETS as USER_FILE
PRESETS = {}          # nombre -> dict de cambios
PRESET_CATEGORY = {}  # nombre -> categoría
# 1-9 en el teclado
FAVORITES = ["Natural (EQ + compresor)", "Locutor radio FM", "Hombre → Mujer", "Mujer → Hombre",
             "Radio antigua AM (años 40)", "Teléfono fijo", "Robot", "Voz aguda (\"woman voice\" RC-505)",
             "Voz grave (villano)"]


def _rebuild():
    PRESETS.clear()
    PRESET_CATEGORY.clear()
    for cat, items in PRESET_GROUPS.items():
        for name, p in items.items():
            PRESETS[name] = {k: v for k, v in p.items() if k in DEFAULTS}
            PRESET_CATEGORY[name] = cat


def load_user_presets():
    try:
        with open(USER_FILE, encoding="utf-8") as f:
            PRESET_GROUPS[USER_GROUP] = json.load(f)
    except (OSError, ValueError):
        PRESET_GROUPS.setdefault(USER_GROUP, {})
    _rebuild()


def save_user_preset(name, params):
    PRESET_GROUPS.setdefault(USER_GROUP, {})[name] = {k: params[k] for k in DEFAULTS if k in params}
    os.makedirs(os.path.dirname(USER_FILE), exist_ok=True)
    with open(USER_FILE, "w", encoding="utf-8") as f:
        json.dump(PRESET_GROUPS[USER_GROUP], f, ensure_ascii=False, indent=1)
    _rebuild()


def delete_user_preset(name):
    if name in PRESET_GROUPS.get(USER_GROUP, {}):
        del PRESET_GROUPS[USER_GROUP][name]
        with open(USER_FILE, "w", encoding="utf-8") as f:
            json.dump(PRESET_GROUPS[USER_GROUP], f, ensure_ascii=False, indent=1)
        _rebuild()


def preset_params(name):
    p = dict(DEFAULTS)
    p.update(PRESETS.get(name, {}))
    return p


def engine_latency(p, cleanup=None, voice=True):
    """Retardo (muestras) que introduce la cadena, para alinear tomas renderizadas."""
    lat = 0
    c = cleanup or {}
    if c.get("enabled") and c.get("denoise", 0) > 0:
        lat += 1024
    if voice and p.get("pitch_mix", 0) >= 0.99 and p.get("pitch_hq", 1.0) >= 0.5:
        if abs(p.get("pitch", 0)) > 1e-3 or p.get("vibrato", 0) > 0 or abs(p.get("formant", 0)) > 0.05:
            lat += 2048  # ventana del vocoder de alta calidad
    elif voice and p.get("pitch_mix", 0) >= 0.99:  # con mezcla, la voz original ya va a tiempo
        if abs(p.get("pitch", 0)) > 1e-3 or p.get("vibrato", 0) > 0:
            lat += 300   # el ataque llega por la cabeza más corta del pitch shifter
        if abs(p.get("formant", 0) - p.get("pitch", 0)) > 0.05:
            lat += 1024
    return lat


def tail_seconds(p):
    return 0.4 + ((0.3 + 3.8 * p.get("reverb_size", 0) ** 1.6) if p.get("reverb", 0) > 0 else 0.0)


_rebuild()


# ====================================================================== motor
class VoiceEngine:
    def __init__(self, sr=48000, block=256):
        self.sr = sr
        self.block = block
        self.params = dict(DEFAULTS)
        self.hpf, self.low, self.pres, self.air = Biquad(), Biquad(), Biquad(), Biquad()
        self.comp = Compressor(sr, block)
        self.ps = PitchShifter(sr)
        self.fs = FormantShifter(sr)
        self.pv = PVShifter(sr)
        self.breath_hp = BandFilter(sr)
        self.breath_env = 0.0
        self.comb = CombDelay(sr, block)
        self.chorus = Chorus(sr)
        self.band = BandFilter(sr)
        self.rev = Reverb(sr, block)
        self.rm_phase = 0.0
        self.vib_phase = 0.0
        self.rng = np.random.default_rng(1234)
        self.noise_lp = Biquad()
        self.noise_lp.set("n", lambda: (np.array([0.3, 0, 0]), np.array([1.0, -0.7, 0])))
        self.clean = CleanupChain(sr, block)
        self.cleanup = dict(CLEAN_DEFAULTS)
        self.profile = None
        self.voice_on = True

    def set_cleanup(self, c, profile=None):
        self.cleanup = upgrade_cleanup(c)
        self.profile = profile

    def set_params(self, p):
        q = dict(DEFAULTS)
        q.update({k: v for k, v in p.items() if k in DEFAULTS})
        self.params = q

    def process(self, x):
        p = self.params
        sr = self.sr
        x = np.asarray(x, np.float64)
        if self.cleanup.get("enabled"):
            x = self.clean.process(x, self.cleanup, self.profile)
        if not self.voice_on:
            return np.clip(x, -1, 1).astype(np.float32)
        x = x * 10 ** (p["in_gain_db"] / 20)
        n = len(x)
        ar = np.arange(n)

        # --- EQ de entrada
        self.hpf.set(("h", p["hpf_hz"]), lambda: biquad("highpass", p["hpf_hz"], sr))
        self.low.set(("l", p["bass_db"]), lambda: biquad("lowshelf", 150, sr, q=0.7, gain_db=p["bass_db"]))
        self.pres.set(("p", p["presence_db"]), lambda: biquad("peak", 3500, sr, q=0.9, gain_db=p["presence_db"]))
        self.air.set(("a", p["air_db"]), lambda: biquad("highshelf", 10000, sr, q=0.7, gain_db=p["air_db"]))
        x = self.air.process(self.pres.process(self.low.process(self.hpf.process(x))))
        x = self.comp.process(x, p["comp_thresh_db"], p["comp_ratio"], p["comp_makeup_db"])

        # --- tono + formantes (las cabezas se procesan siempre para que el cambio de preset sea limpio)
        semis = p["pitch"]
        if p["vibrato"] > 0:
            semis += p["vibrato"] * math.sin(self.vib_phase)
            self.vib_phase = (self.vib_phase + 2 * math.pi * p["vibrato_hz"] * n / sr) % (2 * math.pi)
        m = p["pitch_mix"]
        moving = abs(p["pitch"]) > 1e-3 or p["vibrato"] > 0
        if m > 0 and p["pitch_hq"] >= 0.5:
            # alta calidad: tono y formantes en un solo paso (vocoder con bloqueo de fase)
            t = self.pv.process(x, semis, p["formant"]) if (moving or abs(p["formant"]) > 0.05) else x
            y = (1 - m) * x + m * t
        elif m > 0:
            shifted = self.ps.process(x, semis)
            t = shifted if moving else x
            fk = p["formant"] - p["pitch"]  # el pitch shifter ya movió los formantes 'pitch' semitonos
            if abs(fk) > 0.05:
                t = self.fs.process(t, fk)
            y = (1 - m) * x + m * t
        else:
            y = x

        # --- aire / respiración: soplo agudo que sigue a la voz (rasgo de voz femenina suave)
        if p["breath"] > 0:
            lvl = float(np.sqrt(np.mean(y * y)))
            self.breath_env = 0.8 * self.breath_env + 0.2 * lvl
            nz = self.breath_hp.process(self.rng.standard_normal(n), 2500, 11000)
            y = y + nz * self.breath_env * 1.4 * p["breath"]

        # --- robot (ring modulation)
        if p["robot"] > 0:
            ph = self.rm_phase + 2 * math.pi * p["robot_hz"] * ar / sr
            self.rm_phase = float((ph[-1] + 2 * math.pi * p["robot_hz"] / sr) % (2 * math.pi))
            y = (1 - p["robot"]) * y + p["robot"] * y * np.sin(ph) * 1.6

        # --- delay corto metálico
        c = self.comb.process(y, p["comb_ms"], p["comb_fb"])
        y = (1 - p["comb_mix"]) * y + p["comb_mix"] * c * (1 - p["comb_fb"] * 0.5)

        # --- chorus
        y = y + p["chorus"] * self.chorus.process(y)

        # --- drive
        d = p["drive"]
        if d > 1.0:
            y = np.tanh(y * d) / math.tanh(d) * 0.8

        # --- medio de transmisión: ruido, crujidos, digital, pasa-banda
        if p["noise"] > 0:
            hiss = self.noise_lp.process(self.rng.standard_normal(n)) * 0.03 * p["noise"]
            y = y + hiss
        if p["crackle"] > 0:
            pops = self.rng.random(n) < (p["crackle"] * 25.0 / sr)
            if pops.any():
                y = y + pops * self.rng.uniform(-0.25, 0.25, n) * p["crackle"]
        if p["crush"] > 0:
            f = 2 ** int(round(p["crush"] * 4))
            if f > 1:
                y = y[(ar // f) * f]
            q = 2 ** (15 - 11 * p["crush"])
            y = np.round(y * q) / q
        y = self.band.process(y, p["band_lo"], p["band_hi"])

        # --- espacio
        if p["reverb"] > 0:
            y = y + p["reverb"] * self.rev.process(y, p["reverb_size"])

        y = y * 10 ** (p["out_gain_db"] / 20)
        y = np.tanh(y * 1.2) / math.tanh(1.2)
        return y.astype(np.float32)

    def process_file(self, data):
        """Procesa un array mono completo bloque por bloque (para archivos)."""
        out = np.zeros(len(data), np.float32)
        for i in range(0, len(data), self.block):
            out[i:i + self.block] = self.process(data[i:i + self.block])
        return out


# ====================================================================== loudness (EBU R128 / ITU BS.1770)
LOUDNESS_TARGETS = {
    "Pico -1 dBFS (sin LUFS)": None,
    "Podcast / Spotify / YouTube  (-16 LUFS)": -16.0,
    "Streaming fuerte (-14 LUFS)": -14.0,
    "Podcast mono (-19 LUFS)": -19.0,
    "Broadcast TV/radio EBU R128 (-23 LUFS)": -23.0,
    "Doblaje cine/streaming (-27 LUFS)": -27.0,
}


def integrated_lufs(x, sr):
    """Sonoridad integrada (LUFS) según ITU-R BS.1770-4 (mono)."""
    x = np.asarray(x, np.float64)
    if len(x) < int(0.4 * sr):
        return -70.0
    b1, a1 = biquad("highshelf", 1681.97, sr, q=0.7072, gain_db=4.0)
    b2, a2 = biquad("highpass", 38.135, sr, q=0.5003)
    y = lfilter(b2, a2, lfilter(b1, a1, x))
    w, hop = int(0.4 * sr), int(0.1 * sr)
    n = 1 + (len(y) - w) // hop
    idx = np.arange(w)[None, :] + hop * np.arange(n)[:, None]
    ms = np.mean(y[idx] ** 2, axis=1)
    lk = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[lk > -70]
    if len(g) == 0:
        return -70.0
    rel = -0.691 + 10 * np.log10(np.mean(g)) - 10
    g2 = ms[(lk > -70) & (lk > rel)]
    return float(-0.691 + 10 * np.log10(np.mean(g2))) if len(g2) else -70.0


def peak_limit(x, sr, ceiling_db=-1.0, lookahead_ms=5.0, release_ms=80.0):
    """Limitador con anticipación (sin distorsión audible): nada supera el techo."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    x = np.asarray(x, np.float64)
    ceil = 10 ** (ceiling_db / 20)
    req = np.minimum(1.0, ceil / (np.abs(x) + 1e-12))
    if req.min() >= 1.0:
        return x
    W = max(3, int(sr * lookahead_ms / 1000))
    g = minimum_filter1d(req, 2 * W + 1)
    r = math.exp(-1.0 / (sr * release_ms / 1000))
    g = -lfilter([1 - r], [1, -r], -g, zi=[-g[0] * r])[0]   # suelta lento
    g = np.minimum(g, minimum_filter1d(req, 2 * W + 1))
    g = uniform_filter1d(g, W)
    g = np.minimum(g, minimum_filter1d(req, W | 1))
    return np.clip(x * g, -ceil, ceil)


def master(x, sr, target_lufs=None, ceiling_db=-1.0):
    """Master final: lleva a la sonoridad objetivo (si hay) y limita picos al techo."""
    x = np.asarray(x, np.float64)
    if len(x) == 0:
        return x.astype(np.float32)
    if target_lufs is None:
        pk = np.abs(x).max()
        if pk > 1e-6:
            x = x * (10 ** (ceiling_db / 20) / pk)
        return peak_limit(x, sr, ceiling_db).astype(np.float32)
    y = x
    for _ in range(4):  # el limitador baja un poco la sonoridad: se corrige y se repite
        cur = integrated_lufs(y, sr)
        if cur <= -69 or abs(cur - target_lufs) < 0.3:
            break
        x = x * 10 ** ((target_lufs - cur) / 20)
        y = peak_limit(x, sr, ceiling_db)
    return np.asarray(y, np.float32)
