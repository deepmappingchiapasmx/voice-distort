"""
Motor de audio de VozLoca en un PROCESO SEPARADO.

Por qué: en Python sólo un hilo ejecuta código a la vez (GIL). Si la ventana, el dibujo de la
forma de onda y el procesamiento de la voz comparten proceso, la salida de audio se queda sin
datos ("deja de reproducir") y la ventana se traba. Aquí el audio vive en su propio proceso:
  - la ventana nunca espera al audio más de unos segundos,
  - si el motor se cuelga (driver Bluetooth, WDM-KS, desconexión), la ventana lo mata y lo
    vuelve a arrancar con un PortAudio limpio, y reabre los mismos aparatos.

Comunicación: comandos por Pipe (pedido → respuesta con id) + un arreglo compartido con el estado
(latido, nivel, posición de reproducción, salud) que la ventana lee sin bloquear.
"""
import multiprocessing as mp
import threading
import time
import numpy as np

# índices del estado compartido
HEART, LEVEL, POS, PLAYING, HEALTH, HAS_IN, HAS_OUT, LAT, REC_SEC, OUT_LAT, PAUSED, SESSION_SEC = range(12)
N_STATE = 12
KIND_CODE = {"take": 1, "guide": 2, "test": 3}
HEALTH_TEXT = {0: "off", 1: "ok", 2: "Se perdió el dispositivo de audio", 3: "La salida dejó de responder",
               4: "Reconectando…", 5: "No encuentro el dispositivo"}


# ====================================================================== proceso hijo
def worker_main(conn, state):
    import audio_io as aio
    from dsp import VoiceEngine

    ctx = dict(engine=None, voice={}, cleanup={}, profile=None, rec_on=False, rec_paused=False, rec=[], rec_n=0,
               cfg=None, last_reconnect=0.0, sr=48000)

    def proc(dry):
        if ctx["rec_on"] and not ctx["rec_paused"]:
            ctx["rec"].append(dry.copy())
            ctx["rec_n"] += len(dry)
        e = ctx["engine"]
        return e.process(dry) if e is not None else dry

    io = aio.AudioIO(proc)

    def mk_engine(sr):
        e = VoiceEngine(sr, aio.BLOCK)
        e.set_params(ctx["voice"])
        e.set_cleanup(ctx["cleanup"], ctx["profile"])
        ctx["engine"] = e
        ctx["sr"] = sr

    def handle(cmd, m):
        if cmd == "ping":
            return "pong"
        if cmd == "devices":
            ins, outs = aio.list_devices(m.get("api") or aio.API_FILTERS[0])
            try:
                import sounddevice as sd
                dflt = tuple(int(x) for x in sd.default.device)
            except Exception:
                dflt = (-1, -1)
            return ins, outs, dflt
        if cmd == "refresh":
            io.close()
            aio.refresh_portaudio()
            return True
        if cmd == "open":
            mk_engine(m["sr"])
            io.monitor = m.get("monitor", True)
            warns = io.open(m.get("din"), m["dout"], m["sr"], m["mode"])
            ctx["cfg"] = m
            return dict(warns=warns, has_in=io.has_input, has_out=io.has_output, lat=io.latency_total())
        if cmd == "close":
            ctx["cfg"] = None
            ctx["rec_on"] = False
            io.close()
            return True
        if cmd == "voice":
            ctx["voice"] = dict(m["params"])
            if ctx["engine"]:
                ctx["engine"].set_params(ctx["voice"])
            return True
        if cmd == "cleanup":
            ctx["cleanup"] = dict(m["cleanup"] or {})
            ctx["profile"] = m.get("profile")
            if ctx["engine"]:
                ctx["engine"].set_cleanup(ctx["cleanup"], ctx["profile"])
            return True
        if cmd == "monitor":
            io.monitor = bool(m["on"])
            if not io.monitor:
                io.ring.clear()
            return True
        if cmd == "play":
            io.play(m["buf"], base=m.get("base", 0), kind=m.get("kind", "take"), loop=m.get("loop", False))
            if m.get("start") and io.player:
                io.player["pos"] = int(m["start"])
            return True
        if cmd == "stop":
            io.stop()
            return True
        if cmd == "rec_start":
            ctx["rec"], ctx["rec_n"] = [], 0
            ctx["rec_paused"] = False
            ctx["rec_on"] = True
            return True
        if cmd == "rec_pause":
            ctx["rec_paused"] = bool(m["on"])
            return ctx["rec_paused"]
        if cmd == "pad":
            io.play_pad(m["buf"], m.get("gain", 1.0))
            return True
        if cmd == "pads_stop":
            io.stop_pads()
            return True
        if cmd == "pad_gain":
            io.pad_gain = float(m["gain"])
            return True
        if cmd == "session_start":
            if io.session is not None:
                io.session.close()
            io.session = aio.SessionWriter(m["folder"], ctx["sr"])
            return dict(prog=io.session.prog_path, dry=io.session.dry_path)
        if cmd == "session_stop":
            sw, io.session = io.session, None
            if sw is None:
                return None
            sw.close()
            return dict(prog=sw.prog_path, dry=sw.dry_path, seconds=sw.seconds)
        if cmd == "rec_stop":
            ctx["rec_on"] = False
            ctx["rec_paused"] = False
            buf = ctx["rec"]
            ctx["rec"], ctx["rec_n"] = [], 0
            return np.concatenate(buf).astype(np.float32) if buf else np.zeros(0, np.float32)
        raise ValueError(f"comando desconocido: {cmd}")

    def publish():
        state[HEART] = time.time()
        state[LEVEL] = io.level
        pos = io.play_position()
        state[POS] = -1 if pos is None else pos
        pl = io.player
        state[PLAYING] = KIND_CODE.get(pl.get("kind"), 1) if (pl and not pl.get("done")) else 0
        state[HAS_IN] = 1 if io.has_input else 0
        state[HAS_OUT] = 1 if io.has_output else 0
        state[LAT] = io.latency_total()
        try:
            state[OUT_LAT] = io.outs.latency if io.outs else 0.0
        except Exception:
            state[OUT_LAT] = 0.0
        state[REC_SEC] = ctx["rec_n"] / max(1, ctx["sr"])
        state[PAUSED] = 1 if ctx["rec_paused"] else 0
        state[SESSION_SEC] = io.session.seconds if io.session is not None else -1
        h = io.health()
        state[HEALTH] = {"off": 0, "ok": 1}.get(h, 3 if "respond" in h else 2)

    def maybe_reconnect():
        if ctx["cfg"] is None or state[HEALTH] < 2:
            return
        if time.time() - ctx["last_reconnect"] < 4.0:
            return
        ctx["last_reconnect"] = time.time()
        state[HEALTH] = 4
        state[HEART] = time.time()
        ok, _msgs = io.reconnect()
        state[HEALTH] = 1 if ok else 5

    while True:
        publish()
        maybe_reconnect()
        try:
            if not conn.poll(0.03):
                continue
            msg = conn.recv()
        except (EOFError, OSError, BrokenPipeError):
            break  # la ventana se cerró: terminar
        if msg.get("cmd") == "quit":
            io.close()
            break
        try:
            res = handle(msg["cmd"], msg)
            reply = dict(id=msg["id"], ok=True, res=res)
        except Exception as ex:  # noqa: BLE001
            reply = dict(id=msg["id"], ok=False, err=str(ex), hung=isinstance(ex, TimeoutError))
        try:
            conn.send(reply)
        except (OSError, BrokenPipeError):
            break
    try:
        io.close()
    except Exception:
        pass


# ====================================================================== lado de la ventana
class EngineDown(RuntimeError):
    pass


class AudioClient:
    """Lo que usa la ventana. Nunca se queda colgado: cada llamada tiene tiempo límite."""

    def __init__(self):
        self.ctx = mp.get_context("spawn")
        self.proc = None
        self.conn = None
        self.state = None
        self._id = 0
        self.lock = threading.Lock()
        self.need_restart = False
        self.started_at = 0.0
        self.restarts = 0
        self.voice = {}
        self.cleanup = ({}, None)
        self.monitor_on = True
        self.last_open = None
        self.start()

    # ------------------------------------------------------------ ciclo de vida
    def start(self):
        self.state = self.ctx.Array("d", N_STATE, lock=False)
        parent, child = self.ctx.Pipe()
        self.proc = self.ctx.Process(target=worker_main, args=(child, self.state), daemon=True,
                                     name="VozLocaAudio")
        self.proc.start()
        self.conn = parent
        self.started_at = time.time()
        self.need_restart = False

    def kill(self):
        p = self.proc
        if p is None:
            return
        try:
            self.conn.send(dict(cmd="quit", id=-1))
        except Exception:
            pass
        p.join(1.0)
        if p.is_alive():
            p.terminate()
            p.join(1.0)
        if p.is_alive():
            try:
                p.kill()
            except Exception:
                pass
        try:
            self.conn.close()
        except Exception:
            pass
        self.proc = None

    def restart(self, reopen=True):
        """Mata y vuelve a arrancar el motor (PortAudio limpio). Reabre los aparatos si estaban abiertos."""
        with self.lock:
            self.kill()
            self.restarts += 1
            self.start()
        self.call("ping", timeout=30)
        self.call("voice", params=self.voice)
        self.call("cleanup", cleanup=self.cleanup[0], profile=self.cleanup[1])
        if reopen and self.last_open:
            return self.call("open", timeout=20, **self.last_open)
        return None

    @property
    def alive(self):
        return self.proc is not None and self.proc.is_alive()

    def heartbeat_age(self):
        hb = self.state[HEART] if self.state is not None else 0
        if hb == 0:
            return time.time() - self.started_at - 30  # arrancando: margen de 30 s
        return time.time() - hb

    def stuck(self):
        """True si el motor murió o no da señales (la ventana debe reiniciarlo)."""
        return self.need_restart or not self.alive or self.heartbeat_age() > 20

    # ------------------------------------------------------------ llamadas
    def call(self, cmd, timeout=4.0, **kw):
        with self.lock:
            if not self.alive:
                self.need_restart = True
                raise EngineDown("El motor de audio no está corriendo.")
            self._id += 1
            mid = self._id
            try:
                self.conn.send(dict(cmd=cmd, id=mid, **kw))
            except (OSError, BrokenPipeError):
                self.need_restart = True
                raise EngineDown("Se perdió la comunicación con el motor de audio.") from None
            deadline = time.time() + timeout
            while True:
                left = deadline - time.time()
                if left <= 0 or not self.conn.poll(left):
                    self.need_restart = True
                    raise TimeoutError("El motor de audio no respondió a tiempo (se reiniciará).")
                try:
                    msg = self.conn.recv()
                except (EOFError, OSError):
                    self.need_restart = True
                    raise EngineDown("El motor de audio se cerró.") from None
                if msg.get("id") == mid:
                    break  # respuestas viejas (de pedidos vencidos) se descartan
        if not msg["ok"]:
            if msg.get("hung"):
                self.need_restart = True
            raise RuntimeError(msg["err"])
        return msg["res"]

    def safe(self, cmd, timeout=3.0, **kw):
        try:
            return self.call(cmd, timeout=timeout, **kw)
        except Exception:
            return None

    # ------------------------------------------------------------ API de alto nivel
    def devices(self, api):
        return self.call("devices", timeout=10, api=api)

    def refresh(self):
        return self.call("refresh", timeout=10)

    def open(self, din, dout, sr, mode, monitor=True):
        self.monitor_on = monitor
        cfg = dict(din=din, dout=dout, sr=sr, mode=mode, monitor=monitor)
        res = self.call("open", timeout=15, **cfg)
        self.last_open = cfg
        return res

    def close(self):
        self.last_open = None
        self.safe("close", timeout=5)

    def set_voice(self, params):
        self.voice = {k: v for k, v in params.items() if not str(k).startswith("_")}
        self.safe("voice", params=self.voice)

    def set_cleanup(self, cleanup, profile):
        self.cleanup = (dict(cleanup or {}), profile)
        self.safe("cleanup", cleanup=self.cleanup[0], profile=profile)

    def set_monitor(self, on):
        self.monitor_on = bool(on)
        if self.last_open:
            self.last_open["monitor"] = self.monitor_on
        self.safe("monitor", on=self.monitor_on)

    def play(self, buf, base=0, kind="take", loop=False, start=0):
        return self.call("play", timeout=6, buf=np.asarray(buf, np.float32), base=int(base), kind=kind,
                         loop=bool(loop), start=int(start))

    def stop(self):
        self.safe("stop")

    def rec_start(self):
        return self.call("rec_start")

    def rec_stop(self):
        return self.call("rec_stop", timeout=10)

    def rec_pause(self, on):
        return self.call("rec_pause", on=bool(on))

    def rec_paused(self):
        return self._s(PAUSED) > 0.5

    def pad(self, buf, gain=1.0):
        return self.call("pad", timeout=6, buf=np.asarray(buf, np.float32), gain=gain)

    def pads_stop(self):
        self.safe("pads_stop")

    def pad_gain(self, g):
        self.safe("pad_gain", gain=g)

    def session_start(self, folder):
        return self.call("session_start", timeout=8, folder=folder)

    def session_stop(self):
        return self.call("session_stop", timeout=15)

    def session_seconds(self):
        v = self._s(SESSION_SEC)
        return None if v < 0 else v

    # ------------------------------------------------------------ estado (sin bloquear)
    def _s(self, i):
        return self.state[i] if self.state is not None else 0.0

    @property
    def level(self):
        return self._s(LEVEL)

    @property
    def has_input(self):
        return self._s(HAS_IN) > 0.5 and self.alive

    @property
    def has_output(self):
        return self._s(HAS_OUT) > 0.5 and self.alive

    def latency_total(self):
        return self._s(LAT)

    def playing_kind(self):
        return int(self._s(PLAYING))

    def play_position(self):
        p = self._s(POS)
        return None if p < 0 else int(p)

    def rec_seconds(self):
        return self._s(REC_SEC)

    def health(self):
        if not self.alive:
            return "Motor de audio detenido"
        return HEALTH_TEXT.get(int(self._s(HEALTH)), "ok")
