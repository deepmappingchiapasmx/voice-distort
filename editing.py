"""Operaciones de edición sobre audio mono float32.
Cada función devuelve (audio_nuevo, muestras_quitadas_al_inicio) para que el
proyecto pueda mantener la sincronía con la pista guía (timecode)."""
import numpy as np


def _sel(x, a, b):
    a, b = sorted((int(a), int(b)))
    return max(0, a), min(len(x), b)


def trim_to(x, a, b):
    a, b = _sel(x, a, b)
    return x[a:b].copy(), a


def delete(x, a, b):
    a, b = _sel(x, a, b)
    return np.concatenate([x[:a], x[b:]]).astype(np.float32), (b - a if a == 0 else 0)


def silence(x, a, b):
    a, b = _sel(x, a, b)
    y = x.copy()
    y[a:b] = 0
    return y, 0


def gain(x, a, b, db):
    a, b = _sel(x, a, b)
    y = x.copy()
    y[a:b] *= 10 ** (db / 20)
    return y, 0


def normalize(x, a=0, b=None, peak_db=-1.0):
    b = len(x) if b is None else b
    a, b = _sel(x, a, b)
    y = x.copy()
    pk = float(np.abs(y[a:b]).max()) if b > a else 0.0
    if pk > 1e-6:
        y[a:b] *= (10 ** (peak_db / 20)) / pk
    return y, 0


def fade_in(x, a, b):
    a, b = _sel(x, a, b)
    y = x.copy()
    n = b - a
    if n > 1:
        y[a:b] *= np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    return y, 0


def fade_out(x, a, b):
    a, b = _sel(x, a, b)
    y = x.copy()
    n = b - a
    if n > 1:
        y[a:b] *= np.cos(np.linspace(0, np.pi / 2, n)) ** 2
    return y, 0


def auto_trim(x, sr, thresh_db=-45.0, pad_ms=120):
    """Quita silencio al inicio y al final (deja un pequeño margen)."""
    if len(x) == 0:
        return x, 0
    win = max(1, int(sr * 0.01))
    n = len(x) // win
    if n == 0:
        return x, 0
    rms = np.sqrt(np.mean(x[: n * win].reshape(n, win) ** 2, axis=1))
    loud = np.where(rms > 10 ** (thresh_db / 20))[0]
    if len(loud) == 0:
        return x, 0
    pad = int(sr * pad_ms / 1000)
    a = max(0, loud[0] * win - pad)
    b = min(len(x), (loud[-1] + 1) * win + pad)
    y = x[a:b].copy()
    fl = min(len(y) // 2, int(sr * 0.005))  # micro-fades anti-click
    if fl > 1:
        y[:fl] *= np.linspace(0, 1, fl)
        y[-fl:] *= np.linspace(1, 0, fl)
    return y, a


def peak_db(x):
    pk = float(np.abs(x).max()) if len(x) else 0.0
    return 20 * np.log10(pk) if pk > 1e-9 else -120.0


def insert(x, pos, clip):
    pos = int(np.clip(pos, 0, len(x)))
    return np.concatenate([x[:pos], np.asarray(clip, np.float32), x[pos:]]).astype(np.float32), 0


def reverse(x, a, b):
    a, b = _sel(x, a, b)
    y = x.copy()
    y[a:b] = y[a:b][::-1]
    return y, 0


def remove_dc(x, a=0, b=None):
    y = x - np.float32(np.mean(x)) if len(x) else x.copy()
    return y.astype(np.float32), 0
