"""
Entrada/salida de audio robusta para VozLoca.

- Micrófono y salida van en streams SEPARADOS (no dúplex): así funcionan juntos aunque sean
  aparatos distintos (mic USB + bocina Bluetooth, etc.). El monitor pasa por un buffer circular.
- Abrir/cerrar se hace en un hilo con tiempo límite: si un dispositivo se cuelga
  (pasa con Bluetooth o drivers WDM-KS) la ventana NO se congela.
- 'Refrescar' reinicia PortAudio para ver aparatos conectados después de abrir el programa.
- Vigilancia: si la salida deja de pedir audio (bocina desconectada), se reporta y se reconecta
  buscando el aparato por NOMBRE (los números cambian al reconectar).
"""
import threading
import time
import numpy as np
import sounddevice as sd

BLOCK = 256
LATENCY_MODES = {"Baja (audífonos con cable)": "low", "Media": 0.08, "Alta (Bluetooth)": 0.25}
IN_BLOCKS = {"Baja (audífonos con cable)": 256, "Media": 512, "Alta (Bluetooth)": 1024}
API_FILTERS = ["Windows WASAPI (recomendado)", "MME (compatible)", "Windows DirectSound", "Todas"]
_BT_WORDS = ("bluetooth", "hands-free", "handsfree", "manos libres", "headset", "airpods", "buds",
             "a2dp", "jbl", "bose", "soundcore", "beats", "wh-1000", "wf-1000", "flip", "charge", "xboom")


def is_bluetooth(name):
    n = name.lower()
    return any(w in n for w in _BT_WORDS)


def is_handsfree(name):
    n = name.lower()
    return any(w in n for w in ("hands-free", "handsfree", "manos libres", "headset", "auriculares con micr"))


def run_with_timeout(fn, timeout=4.0):
    res = {}

    def target():
        try:
            res["v"] = fn()
        except Exception as ex:  # noqa: BLE001
            res["e"] = ex
    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        raise TimeoutError("El dispositivo de audio no respondió (¿se desconectó o está en uso por otra app?).")
    if "e" in res:
        raise res["e"]
    return res.get("v")


def refresh_portaudio():
    """Vuelve a escanear los dispositivos (necesario tras conectar Bluetooth/USB)."""
    def _do():
        sd._terminate()
        sd._initialize()
    run_with_timeout(_do, 6.0)


def list_devices(api_filter=API_FILTERS[0]):
    """Devuelve (entradas, salidas): listas de dict(index, label, name, api, sr)."""
    apis = sd.query_hostapis()
    devs = sd.query_devices()
    want = None if api_filter == "Todas" else api_filter.split(" (")[0]
    have_want = want and any(a["name"] == want for a in apis)
    ins, outs = [], []
    for i, d in enumerate(devs):
        api = apis[d["hostapi"]]["name"]
        if "WDM-KS" in api and api_filter != "Todas":
            continue  # WDM-KS es la causa más común de cuelgues
        if have_want and api != want:
            continue
        item = dict(index=i, name=d["name"], api=api, sr=int(d["default_samplerate"]),
                    label=f"{d['name']}  [{api.replace('Windows ', '')}]" + ("  ᛒ" if is_bluetooth(d["name"]) else ""))
        if d["max_input_channels"] > 0:
            ins.append(item)
        if d["max_output_channels"] > 0:
            outs.append(item)
    return ins, outs


def find_device(name, api, kind):
    """Busca un dispositivo por nombre+API (tras reconexión los índices cambian)."""
    apis = sd.query_hostapis()
    for i, d in enumerate(sd.query_devices()):
        ch = d["max_input_channels"] if kind == "in" else d["max_output_channels"]
        if ch > 0 and d["name"] == name and apis[d["hostapi"]]["name"] == api:
            return i
    return None


class Ring:
    """Buffer circular thread-safe para pasar el monitor del hilo de entrada al de salida."""

    def __init__(self, cap):
        self.buf = np.zeros(cap, np.float32)
        self.cap = cap
        self.r = self.n = 0
        self.lock = threading.Lock()

    def write(self, x):
        with self.lock:
            k = len(x)
            if k >= self.cap:
                x, k = x[-self.cap + 1:], self.cap - 1
            over = max(0, self.n + k - self.cap)
            if over:
                self.r = (self.r + over) % self.cap
                self.n -= over
            w = (self.r + self.n) % self.cap
            idx = (w + np.arange(k)) % self.cap
            self.buf[idx] = x
            self.n += k

    def read(self, k, max_backlog):
        with self.lock:
            if self.n > max_backlog:  # no dejar que el monitor se atrase
                drop = self.n - max_backlog
                self.r = (self.r + drop) % self.cap
                self.n -= drop
            m = min(k, self.n)
            out = np.zeros(k, np.float32)
            if m:
                out[:m] = self.buf[(self.r + np.arange(m)) % self.cap]
                self.r = (self.r + m) % self.cap
                self.n -= m
            return out

    def clear(self):
        with self.lock:
            self.r = self.n = 0


class SessionWriter:
    """Graba una sesión larga (podcast en vivo) DIRECTO A DISCO, sin llenar la memoria:
    'programa' (voz con efecto + pads) y 'voz limpia' (micrófono sin procesar)."""

    def __init__(self, folder, sr):
        import os
        import queue
        import soundfile as sf
        os.makedirs(folder, exist_ok=True)
        self.prog_path = os.path.join(folder, "programa.wav")
        self.dry_path = os.path.join(folder, "voz_limpia.wav")
        self.fp = sf.SoundFile(self.prog_path, "w", sr, 1, subtype="PCM_24")
        self.fd = sf.SoundFile(self.dry_path, "w", sr, 1, subtype="PCM_24")
        self.q = queue.Queue()
        self.frames = 0
        self.sr = sr
        self.alive = True
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()

    def push(self, prog, dry):
        self.frames += len(prog)
        self.q.put((np.clip(prog, -1, 1).astype(np.float32), np.clip(dry, -1, 1).astype(np.float32)))

    def _run(self):
        while True:
            item = self.q.get()
            if item is None:
                break
            self.fp.write(item[0])
            self.fd.write(item[1])

    def close(self):
        if not self.alive:
            return
        self.alive = False
        self.q.put(None)
        self.th.join(10)
        self.fp.close()
        self.fd.close()

    @property
    def seconds(self):
        return self.frames / self.sr


class AudioIO:
    def __init__(self, process_input):
        """process_input(dry_block) -> wet_block. Corre en el hilo de audio de entrada."""
        self.process_input = process_input
        self.ins = self.outs = None
        self.sr = 48000
        self.monitor = True
        self.player = None           # dict(buf, pos, done)
        self.ring = Ring(48000 * 2)
        self.level = 0.0
        self.last_out = 0.0
        self.lost = False
        self.out_info = self.in_info = None
        self.mode = list(LATENCY_MODES)[0]
        self.out_channels = 2
        self.pads = []               # sonidos disparados (podcast): [buf, pos, gain]
        self.pad_gain = 0.8
        self.session = None          # SessionWriter mientras se graba en vivo
        self.pad_lock = threading.Lock()

    # ------------------------------------------------------------ estado
    @property
    def has_output(self):
        return self.outs is not None

    @property
    def has_input(self):
        return self.ins is not None

    def latency_total(self):
        lat = 0.0
        try:
            if self.ins:
                lat += self.ins.latency
            if self.outs:
                lat += self.outs.latency
        except Exception:
            pass
        return lat

    def health(self):
        """'ok', 'off' o un texto de problema."""
        if not self.outs and not self.ins:
            return "off"
        if self.lost:
            return "Se perdió el dispositivo de audio"
        if self.outs and self.last_out and time.monotonic() - self.last_out > 1.5:
            return "La salida dejó de responder"
        return "ok"

    # ------------------------------------------------------------ abrir / cerrar
    def _extra(self, api):
        if "WASAPI" in api:
            try:
                return sd.WasapiSettings(auto_convert=True)  # deja que Windows convierta 44.1/48 kHz
            except Exception:
                return None
        return None

    def open(self, in_info, out_info, sr, mode):
        """Abre la salida primero (para que reproducir funcione aunque el mic falle).
        Devuelve lista de avisos (texto)."""
        self.close()
        self.sr, self.mode = sr, mode
        self.lost = False
        self.ring = Ring(sr * 2)
        lat = LATENCY_MODES.get(mode, "low")
        warnings = []
        if out_info:
            dev = sd.query_devices(out_info["index"])
            self.out_channels = max(1, min(2, dev["max_output_channels"]))

            def mk_out():
                s = sd.OutputStream(device=out_info["index"], samplerate=sr, channels=self.out_channels,
                                    dtype="float32", blocksize=0, latency=lat, callback=self._out_cb,
                                    finished_callback=self._finished, extra_settings=self._extra(out_info["api"]))
                s.start()
                return s
            self.outs = run_with_timeout(mk_out)
            self.out_info = out_info
            self.last_out = time.monotonic()
        if in_info:
            if is_handsfree(in_info["name"]):
                warnings.append("Estás usando el micrófono de un audífono Bluetooth: Windows lo pasa a 'modo llamada' "
                                "(calidad telefónica) y puede silenciar la bocina. Usa el mic de la laptop o uno USB.")

            def mk_in():
                s = sd.InputStream(device=in_info["index"], samplerate=sr, channels=1, dtype="float32",
                                   blocksize=IN_BLOCKS.get(mode, BLOCK), latency=lat, callback=self._in_cb,
                                   finished_callback=self._finished, extra_settings=self._extra(in_info["api"]))
                s.start()
                return s
            try:
                self.ins = run_with_timeout(mk_in)
                self.in_info = in_info
            except Exception as ex:
                warnings.append(f"No pude abrir el micrófono ({ex}). La reproducción sí funciona.")
                self.ins = None
        if out_info and is_bluetooth(out_info["name"]) and self.monitor and self.ins:
            warnings.append("Salida Bluetooth: el monitor en vivo tendrá ~150-300 ms de retraso (es normal en Bluetooth). "
                            "Para hablar escuchándote usa audífonos con cable; la bocina BT va perfecta para reproducir.")
        return warnings

    def close(self):
        if self.session is not None:
            try:
                self.session.close()
            except Exception:
                pass
            self.session = None
        streams = [s for s in (self.ins, self.outs) if s is not None]
        self.ins = self.outs = None
        self.player = None

        def _close():
            for s in streams:
                try:
                    s.abort()
                except Exception:
                    pass
                try:
                    s.close()
                except Exception:
                    pass
        if streams:
            try:
                run_with_timeout(_close, 3.0)
            except TimeoutError:
                pass  # se abandona el stream colgado; la app sigue respondiendo

    def reconnect(self):
        """Intenta reabrir los mismos aparatos por nombre. Devuelve (ok, avisos)."""
        oi, ii = self.out_info, self.in_info
        self.close()
        try:
            refresh_portaudio()
        except Exception:
            pass
        new_o = new_i = None
        if oi:
            idx = find_device(oi["name"], oi["api"], "out")
            new_o = dict(oi, index=idx) if idx is not None else None
        if ii:
            idx = find_device(ii["name"], ii["api"], "in")
            new_i = dict(ii, index=idx) if idx is not None else None
        if oi and new_o is None:
            return False, [f"No encuentro '{oi['name']}'. ¿Está encendida y conectada?"]
        try:
            return True, self.open(new_i, new_o, self.sr, self.mode)
        except Exception as ex:
            return False, [str(ex)]

    # ------------------------------------------------------------ callbacks (hilos de audio)
    def _finished(self):
        self.lost = True

    def _pads_chunk(self, n):
        mix = np.zeros(n, np.float32)
        if not self.pads:
            return mix
        with self.pad_lock:
            keep = []
            for p in self.pads:
                buf, pos, g = p
                c = buf[pos:pos + n]
                mix[:len(c)] += c * g
                p[1] = pos + n
                if p[1] < len(buf):
                    keep.append(p)
            self.pads = keep
        return mix * self.pad_gain

    def play_pad(self, buf, gain=1.0):
        with self.pad_lock:
            self.pads.append([np.asarray(buf, np.float32), 0, float(gain)])

    def stop_pads(self):
        with self.pad_lock:
            self.pads = []

    def _in_cb(self, indata, frames, t, status):
        dry = indata[:, 0].copy()
        out = np.empty(frames, np.float32)
        for i in range(0, frames, BLOCK):  # el motor necesita bloques <= 256
            out[i:i + BLOCK] = self.process_input(dry[i:i + BLOCK])
        self.level = max(self.level * 0.85, float(np.abs(out).max()) if frames else 0.0)
        pads = self._pads_chunk(frames) if self.pads else None
        if self.session is not None:
            self.session.push(out + pads if pads is not None else out, dry)
        if self.outs is not None and (self.monitor or pads is not None):
            mon = out if self.monitor else np.zeros(frames, np.float32)
            self.ring.write(mon + pads if pads is not None else mon)

    def _out_cb(self, outdata, frames, t, status):
        self.last_out = time.monotonic()
        if self.ins is not None:
            out = self.ring.read(frames, max_backlog=frames + 4 * BLOCK)
        else:
            out = self._pads_chunk(frames) if self.pads else np.zeros(frames, np.float32)
        pl = self.player
        if pl is not None and not pl.get("done"):
            chunk = pl["buf"][pl["pos"]:pl["pos"] + frames]
            out[:len(chunk)] += chunk
            pl["pos"] += frames
            if pl["pos"] >= len(pl["buf"]):
                if pl.get("loop"):
                    pl["pos"] = 0
                else:
                    pl["done"] = True
        if self.ins is None:
            self.level = max(self.level * 0.85, float(np.abs(out).max()) if frames else 0.0)
        np.clip(out, -1, 1, out=out)
        outdata[:] = out[:, None]

    # ------------------------------------------------------------ reproducción
    def play(self, buf, base=0, kind="take", loop=False):
        self.player = dict(buf=np.asarray(buf, np.float32), pos=0, base=base, kind=kind, loop=loop)

    def stop(self):
        self.player = None

    def play_position(self):
        """Muestra que se está oyendo ahora (compensa la latencia de salida)."""
        pl = self.player
        if not pl:
            return None
        lat = int((self.outs.latency if self.outs else 0) * self.sr)
        pos = max(0, pl["pos"] - lat)
        if pl.get("loop") and len(pl["buf"]):
            pos %= len(pl["buf"])
        return pl["base"] + pos
