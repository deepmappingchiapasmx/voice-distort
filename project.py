"""Proyecto de VozLoca: guion, personajes (voces), tomas y exportación.

Estructura en disco:
  MiProyecto/
    proyecto.vozloca      (JSON)
    tomas/L001_T01.wav    (voz LIMPIA, float 32-bit; el efecto se aplica al exportar)
    exportados/
"""
import os
import json
import shutil
import datetime
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from math import gcd

import subprocess
import tempfile
from dsp import (VoiceEngine, DEFAULTS, CLEAN_DEFAULTS, preset_params, tail_seconds, engine_latency,
                 auto_noise_profile, upgrade_cleanup, master)

PROJECT_FILE = "proyecto.vozloca"
VERSION = 1


AUDIO_TYPES = ("*.wav *.flac *.ogg *.mp3 *.aiff *.aif *.m4a *.aac *.wma *.opus *.mp4 *.mov *.mkv *.avi *.webm")


def ffmpeg_path():
    p = shutil.which("ffmpeg")
    if p:
        return p
    here = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.join(here, "ffmpeg.exe")
    return cand if os.path.exists(cand) else None


def read_mono(path, target_sr=None):
    """Lee WAV/FLAC/OGG/MP3 directamente; M4A/AAC/video y otros con ffmpeg si está instalado."""
    try:
        data, sr = sf.read(path, dtype="float32", always_2d=True)
    except Exception:
        ff = ffmpeg_path()
        if not ff:
            raise RuntimeError("Este formato necesita ffmpeg. Instálalo con:  winget install ffmpeg   "
                               "(o copia ffmpeg.exe junto a vozloca.py) y vuelve a intentar.")
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            flags = 0x08000000 if os.name == "nt" else 0  # sin ventana de consola
            try:
                subprocess.run([ff, "-y", "-v", "error", "-i", path, "-vn", "-ac", "1", "-c:a", "pcm_f32le", tmp],
                               check=True, capture_output=True, creationflags=flags, timeout=600)
            except subprocess.CalledProcessError:
                raise RuntimeError("no se pudo leer: el archivo está dañado o no tiene audio.") from None
            data, sr = sf.read(tmp, dtype="float32", always_2d=True)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    data = data.mean(axis=1).astype(np.float32)
    if target_sr and sr != target_sr:
        g = gcd(sr, target_sr)
        data = resample_poly(data, target_sr // g, sr // g).astype(np.float32)
        sr = target_sr
    return data, sr


def render(dry, sr, params, tail_s=None, cleanup=None, profile=None, voice=True):
    """Aplica limpieza (opcional) + voz del personaje a una toma limpia (incluye cola de efectos)."""
    eng = VoiceEngine(sr, 256)
    eng.set_params(params)
    cleanup = upgrade_cleanup(cleanup) if cleanup else None
    if cleanup and cleanup.get("enabled") and cleanup.get("denoise", 0) > 0:
        if cleanup.get("use_profile") and profile is not None:
            pass
        elif cleanup.get("auto_profile", True):
            profile = auto_noise_profile(dry, sr)   # huella de ruido sacada de las pausas de la toma
            cleanup["use_profile"] = profile is not None
    eng.set_cleanup(cleanup, profile)
    eng.voice_on = voice
    if not voice:
        tail_s = 0.0 if tail_s is None else tail_s
    tail_s = tail_seconds(params) if tail_s is None else tail_s
    lat = engine_latency(params, cleanup, voice)  # se compensa para que la toma quede alineada
    x = np.concatenate([dry.astype(np.float32), np.zeros(int(sr * tail_s) + lat, np.float32)])
    return eng.process_file(x)[lat:]


def peak_normalize(y, db=-1.0):
    pk = float(np.abs(y).max()) if len(y) else 0.0
    return y * ((10 ** (db / 20)) / pk) if pk > 1e-6 else y


def safe_name(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)[:40] or "linea"


def _abs(folder, rel):
    """Rutas guardadas con / o \\ funcionan en cualquier sistema."""
    return os.path.join(folder, *[p for p in rel.replace("\\", "/").split("/") if p])


EXPORT_FORMATS = {
    "WAV 24-bit (estudio)": ("WAV", "PCM_24", ".wav"),
    "WAV 16-bit (CD / compatible)": ("WAV", "PCM_16", ".wav"),
    "FLAC 24-bit (sin pérdida, ligero)": ("FLAC", "PCM_24", ".flac"),
    "MP3 alta calidad (podcast / redes)": ("MP3", "MPEG_LAYER_III", ".mp3"),
}


def write_audio_file(path, y, sr, fmt_name="WAV 24-bit (estudio)", loud=None, meta=None):
    """Escribe con master (LUFS/pico), en el formato elegido y con etiquetas (título, personaje...)."""
    fmt, sub, ext = EXPORT_FORMATS.get(fmt_name, EXPORT_FORMATS["WAV 24-bit (estudio)"])
    if not path.lower().endswith(ext):
        path = os.path.splitext(path)[0] + ext
    y = master(y, sr, loud)
    kw = {"compression_level": 0.0} if fmt in ("MP3", "FLAC") else {}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with sf.SoundFile(path, "w", sr, 1, format=fmt, subtype=sub, **kw) as f:
        for k, v in (meta or {}).items():
            try:
                setattr(f, k, str(v)[:200])
            except Exception:
                pass
        f.write(np.clip(y, -1, 1))
    return path


def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


class Project:
    def __init__(self, folder, sr=48000):
        self.folder = folder
        self.sr = sr
        self.name = os.path.basename(folder.rstrip("/\\"))
        self.characters = {"NARRADOR": preset_params("Natural (EQ + compresor)")}
        self.lines = []          # dicts: id, character, text, tc, takes[], sel, next_take
        self.next_id = 1
        self.guide = None        # ruta a la pista guía (audio de referencia)
        self.guide_gain_db = -6.0
        self.gap_ms = 400
        self.cleanup = dict(CLEAN_DEFAULTS)
        self.trash = []          # tomas borradas (se pueden restaurar)
        self.export = dict(fmt="WAV 24-bit (estudio)", loud="Podcast / Spotify / YouTube  (-16 LUFS)")
        self._profile = None
        self.dirty = False
        self.recovered = []      # avisos de recuperación al abrir
        self._cache = {}         # archivo -> np.array (tomas limpias)
        # la carpeta se crea sólo al grabar o guardar (no más carpetas vacías)

    # ------------------------------------------------------------ rutas
    def ensure_folder(self):
        os.makedirs(self.takes_dir, exist_ok=True)

    @property
    def exists_on_disk(self):
        return os.path.exists(os.path.join(self.folder, PROJECT_FILE))

    @property
    def takes_dir(self):
        return os.path.join(self.folder, "tomas")

    @property
    def trash_dir(self):
        return os.path.join(self.folder, "papelera")

    @property
    def export_dir(self):
        d = os.path.join(self.folder, "exportados")
        os.makedirs(d, exist_ok=True)
        return d

    @staticmethod
    def default_folder(name=None):
        from paths import PROJECTS_DIR as base
        name = safe_name(name) if name else f"Proyecto_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
        folder, i = os.path.join(base, name), 2
        while os.path.exists(folder):
            folder, i = os.path.join(base, f"{name}_{i}"), i + 1
        return folder

    def rename(self, new_name):
        """Cambia el nombre del proyecto (y de su carpeta, si está en Proyectos)."""
        new_name = new_name.strip()
        if not new_name:
            return False
        parent = os.path.dirname(self.folder.rstrip("/\\"))
        target = os.path.join(parent, safe_name(new_name))
        if os.path.abspath(target) != os.path.abspath(self.folder):
            if os.path.exists(target):
                raise FileExistsError(f"Ya existe una carpeta llamada '{os.path.basename(target)}'.")
            if os.path.exists(self.folder):
                os.rename(self.folder, target)
            self.folder = target
        self.name = new_name
        self.dirty = True
        return True

    # ------------------------------------------------------------ guion
    def add_line(self, character, text, tc=None, index=None):
        if character not in self.characters:
            self.characters[character] = preset_params("Natural (EQ + compresor)")
        line = dict(id=self.next_id, character=character, text=text, tc=tc, takes=[], sel=-1, next_take=1)
        self.next_id += 1
        if index is None:
            self.lines.append(line)
        else:
            self.lines.insert(index, line)
        self.dirty = True
        return line

    def import_script(self, path):
        """Formato: una línea por parlamento.  PERSONAJE: texto   (opcional [00:01:23.5] al inicio)."""
        n = 0
        with open(path, encoding="utf-8-sig") as f:
            for raw in f:
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                tc = None
                if s.startswith("[") and "]" in s:
                    tc = parse_tc(s[1:s.index("]")])
                    s = s[s.index("]") + 1:].strip()
                if ":" in s and len(s.split(":", 1)[0]) <= 30:
                    who, text = s.split(":", 1)
                    who = who.strip().upper()
                else:
                    who, text = "NARRADOR", s
                self.add_line(who, text.strip(), tc)
                n += 1
        return n

    def move_line(self, idx, delta):
        j = idx + delta
        if 0 <= j < len(self.lines):
            self.lines[idx], self.lines[j] = self.lines[j], self.lines[idx]
            self.dirty = True
            return j
        return idx

    def remove_line(self, idx):
        line = self.lines[idx]
        while line["takes"]:
            self.remove_take(line, 0)
        self.lines.pop(idx)
        self.dirty = True

    # ------------------------------------------------------------ tomas
    def _next_take_number(self, line):
        k = max(line.get("next_take", 1), 1 + max([t["n"] for t in line["takes"]], default=0))
        while os.path.exists(_abs(self.folder, f"tomas/L{line['id']:03d}_T{k:02d}.wav")):
            k += 1  # nunca se reutiliza un nombre (aunque la toma vieja se haya borrado)
        line["next_take"] = k + 1
        return k

    def add_take(self, line, audio, start=None, label=None, src=None):
        self.ensure_folder()
        k = self._next_take_number(line)
        rel = f"tomas/L{line['id']:03d}_T{k:02d}.wav"
        take = dict(n=k, file=rel, start=None if start is None else float(start),
                    date=datetime.datetime.now().isoformat(timespec="seconds"),
                    label=label or f"Toma {k}", rating=0, note="")
        if src:
            take["src"] = src
        self.write_take(take, audio)
        line["takes"].append(take)
        line["sel"] = len(line["takes"]) - 1
        self.dirty = True
        return take

    def take_audio(self, take):
        if take["file"] not in self._cache:
            p = _abs(self.folder, take["file"])
            self._cache[take["file"]] = read_mono(p, self.sr)[0] if os.path.exists(p) else np.zeros(0, np.float32)
        return self._cache[take["file"]]

    def write_take(self, take, audio):
        self.ensure_folder()
        audio = np.asarray(audio, np.float32)
        p = _abs(self.folder, take["file"])
        tmp = p + ".tmp.wav"
        sf.write(tmp, audio, self.sr, subtype="FLOAT")   # escritura segura: nunca deja un archivo a medias
        os.replace(tmp, p)
        self._cache[take["file"]] = audio
        take["dur"] = round(len(audio) / self.sr, 2)
        take["v"] = take.get("v", 0) + 1
        take.pop("missing", None)
        self.dirty = True

    def append_to_take(self, take, audio, xfade_ms=8):
        """'Seguir grabando': pega lo nuevo al final de la toma."""
        x = self.take_audio(take)
        self.write_take(take, _join(x, np.asarray(audio, np.float32), self.sr, xfade_ms))

    def replace_region(self, take, a, b, audio, xfade_ms=10):
        """Punch-in: reemplaza la zona [a, b) de la toma por la grabación nueva."""
        x = self.take_audio(take)
        a, b = max(0, int(a)), min(len(x), int(b))
        y = _join(_join(x[:a], np.asarray(audio, np.float32), self.sr, xfade_ms), x[b:], self.sr, xfade_ms)
        self.write_take(take, y)

    def remove_take(self, line, ti):
        take = line["takes"].pop(ti)
        p = _abs(self.folder, take["file"])
        dest = None
        if os.path.exists(p):
            os.makedirs(self.trash_dir, exist_ok=True)
            base = os.path.splitext(os.path.basename(p))[0]
            dest = os.path.join(self.trash_dir, f"{base}__{_stamp()}.wav")
            shutil.move(p, dest)
        self.trash.append(dict(take=take, line_id=line["id"], character=line["character"],
                               text=line["text"][:60], file=os.path.basename(dest) if dest else None,
                               deleted=datetime.datetime.now().isoformat(timespec="seconds")))
        self._cache.pop(take["file"], None)
        if ti < line["sel"]:
            line["sel"] -= 1
        line["sel"] = min(line["sel"], len(line["takes"]) - 1)
        if line["sel"] < 0 and line["takes"]:
            line["sel"] = 0
        self.dirty = True

    def restore_take(self, ti):
        """Devuelve una toma de la papelera a su línea (o a una nueva si la línea ya no existe)."""
        item = self.trash.pop(ti)
        line = next((ln for ln in self.lines if ln["id"] == item["line_id"]), None)
        if line is None:
            line = self.add_line(item.get("character", "NARRADOR"), item.get("text", "(restaurada)"))
        src = os.path.join(self.trash_dir, item["file"]) if item.get("file") else None
        if not src or not os.path.exists(src):
            raise FileNotFoundError("El archivo de esa toma ya no está en la papelera.")
        audio, _ = read_mono(src, self.sr)
        take = item["take"]
        new = self.add_take(line, audio, start=take.get("start"), label=take.get("label", "") + " (restaurada)")
        for k in ("rating", "note", "fx", "src"):
            if k in take:
                new[k] = take[k]
        os.remove(src)
        return line, new

    def empty_trash(self):
        n = 0
        for item in self.trash:
            f = item.get("file")
            if f and os.path.exists(os.path.join(self.trash_dir, f)):
                os.remove(os.path.join(self.trash_dir, f))
                n += 1
        self.trash = []
        self.dirty = True
        return n

    def selected_take(self, line):
        if line["takes"] and 0 <= line["sel"] < len(line["takes"]):
            return line["takes"][line["sel"]]
        return None

    def recover(self):
        """Al abrir: rescata tomas que existen en disco pero no en el proyecto (p.ej. si la app se cerró
        sin guardar) y marca las que faltan."""
        notes = []
        referenced = set()
        for ln in self.lines:
            ln.setdefault("next_take", 1 + max([t["n"] for t in ln["takes"]], default=0))
            for t in ln["takes"]:
                t.setdefault("label", f"Toma {t['n']}")
                t.setdefault("rating", 0)
                t.setdefault("note", "")
                key = os.path.normcase(os.path.basename(t["file"].replace("\\", "/")))
                referenced.add(key)
                p = _abs(self.folder, t["file"])
                if not os.path.exists(p):
                    t["missing"] = True
                    notes.append(f"Falta el archivo de {ln['character']} · {t['label']}")
                else:
                    try:
                        info = sf.info(p)
                        real = round(info.frames / info.samplerate, 2)
                        if abs(real - t.get("dur", real)) > 0.05:  # el archivo cambió sin guardarse
                            t["dur"] = real
                            notes.append(f"Actualizada {ln['character']} · {t['label']} ({real:.1f}s)")
                            self.dirty = True
                    except Exception:
                        pass
        if os.path.isdir(self.takes_dir):
            for fn in sorted(os.listdir(self.takes_dir)):
                if not fn.lower().endswith(".wav") or ".tmp" in fn:
                    continue
                if os.path.normcase(fn) in referenced:
                    continue
                line = None
                if fn.startswith("L") and "_T" in fn:
                    try:
                        lid = int(fn[1:4])
                        line = next((ln for ln in self.lines if ln["id"] == lid), None)
                    except ValueError:
                        pass
                if line is None:
                    line = next((ln for ln in self.lines if ln["text"] == "Tomas recuperadas"), None) or \
                        self.add_line("NARRADOR", "Tomas recuperadas")
                try:
                    n = int(fn.split("_T")[1][:2])
                except (IndexError, ValueError):
                    n = line.get("next_take", 1)
                info = sf.info(os.path.join(self.takes_dir, fn))
                take = dict(n=n, file=f"tomas/{fn}", start=None, rating=0, note="",
                            date=datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(self.takes_dir, fn)))
                            .isoformat(timespec="seconds"),
                            label=f"Toma {n} (recuperada)", dur=round(info.frames / info.samplerate, 2), v=1)
                line["takes"].append(take)
                line["sel"] = len(line["takes"]) - 1
                line["next_take"] = max(line.get("next_take", 1), n + 1)
                notes.append(f"Recuperada {fn} ({take['dur']:.1f}s)")
                self.dirty = True
        # archivos en la papelera que el proyecto no conoce (versiones anteriores): se registran para poder restaurarlos
        if os.path.isdir(self.trash_dir):
            known = {it.get("file") for it in self.trash}
            for fn in sorted(os.listdir(self.trash_dir)):
                if not fn.lower().endswith(".wav") or fn in known:
                    continue
                try:
                    info = sf.info(os.path.join(self.trash_dir, fn))
                    lid = int(fn[1:4]) if fn.startswith("L") else -1
                except Exception:
                    continue
                ln = next((x for x in self.lines if x["id"] == lid), None)
                mt = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(self.trash_dir, fn)))
                try:
                    tn = int(fn.split("_T")[1][:2])
                except (IndexError, ValueError):
                    tn = 0
                self.trash.append(dict(take=dict(n=tn, label=f"Toma {tn}" if tn else "Toma borrada",
                                                 dur=round(info.frames / info.samplerate, 2), date=mt.isoformat(timespec="seconds")),
                                       line_id=lid, character=ln["character"] if ln else "NARRADOR",
                                       text=ln["text"][:60] if ln else "(recuperada)", file=fn,
                                       deleted=mt.isoformat(timespec="seconds")))
                notes.append(f"En la papelera hay una toma de {info.frames / info.samplerate:.1f}s que puedes restaurar "
                             "(Archivo → Papelera)")
                self.dirty = True
        self.recovered = notes
        return notes

    # ------------------------------------------------------------ limpieza
    @property
    def profile_path(self):
        return os.path.join(self.folder, "perfil_ruido.npy")

    def noise_profile(self):
        if self._profile is None and os.path.exists(self.profile_path):
            try:
                self._profile = np.load(self.profile_path)
            except Exception:
                self._profile = None
        return self._profile

    def set_noise_profile(self, prof):
        self.ensure_folder()
        self._profile = prof
        np.save(self.profile_path, prof)
        self.cleanup["use_profile"] = True
        self.dirty = True

    def render_take(self, line, take, normalize=False):
        if not take.get("fx", True):  # toma 'fijada': ya tiene el efecto aplicado
            y = self.take_audio(take).copy()
        else:
            y = render(self.take_audio(take), self.sr, self.characters[line["character"]],
                       cleanup=self.cleanup, profile=self.noise_profile())
        return peak_normalize(y) if normalize else y

    # ------------------------------------------------------------ exportar
    def _meta(self, line=None, take=None):
        m = dict(album=self.name, software="VozLoca Studio")
        if line:
            m.update(title=line["text"][:120], artist=line["character"])
        if take:
            m["comment"] = take.get("label", "") + (" — " + take["note"] if take.get("note") else "")
        return m

    def line_filename(self, line, ext=".wav"):
        i = self.lines.index(line) + 1
        take = self.selected_take(line)
        lab = "_" + safe_name(take.get("label", "")) if take and take.get("label") and \
            not take["label"].startswith("Toma ") else ""
        return f"{safe_name(self.name)}_{i:03d}_{safe_name(line['character'])}{lab}_{safe_name(line['text'][:24])}{ext}"

    def _fmt(self, fmt=None, loud=None):
        from dsp import LOUDNESS_TARGETS
        fmt = fmt or self.export.get("fmt")
        loud_key = loud if loud is not None else self.export.get("loud")
        return fmt, LOUDNESS_TARGETS.get(loud_key) if isinstance(loud_key, str) else loud_key

    def export_line(self, line, path=None, fmt=None, loud=None):
        take = self.selected_take(line)
        if take is None:
            return None
        fmt, target = self._fmt(fmt, loud)
        ext = EXPORT_FORMATS.get(fmt, ("", "", ".wav"))[2]
        path = path or os.path.join(self.export_dir, self.line_filename(line, ext))
        return write_audio_file(path, self.render_take(line, take), self.sr, fmt, target, self._meta(line, take))

    def export_stems(self, fmt=None, loud=None):
        out = []
        for line in self.lines:
            p = self.export_line(line, fmt=fmt, loud=loud)
            if p:
                out.append(p)
        return out

    def export_dialogue(self, path=None, fmt=None, loud=None):
        """Todas las tomas elegidas, una tras otra, con pausa gap_ms."""
        gap = np.zeros(int(self.sr * self.gap_ms / 1000), np.float32)
        parts = []
        for line in self.lines:
            take = self.selected_take(line)
            if take is not None:
                parts += [self.render_take(line, take), gap]
        if not parts:
            return None
        fmt, target = self._fmt(fmt, loud)
        ext = EXPORT_FORMATS.get(fmt, ("", "", ".wav"))[2]
        path = path or os.path.join(self.export_dir, f"{safe_name(self.name)}_dialogo_completo{ext}")
        return write_audio_file(path, np.concatenate(parts), self.sr, fmt, target, self._meta())

    def export_aligned(self, path=None, fmt=None, loud=None):
        """Doblaje: coloca cada toma en su timecode (posición en la pista guía).
        Devuelve (ruta, lineas_sin_tc)."""
        items, missing = [], 0
        for line in self.lines:
            take = self.selected_take(line)
            if take is None:
                continue
            start = take.get("start")
            if start is None:
                start = line.get("tc")
            if start is None:
                missing += 1
                continue
            items.append((max(0.0, start), self.render_take(line, take)))
        if not items:
            return None, missing
        total = max(int(s * self.sr) + len(y) for s, y in items)
        if self.guide and os.path.exists(self.guide):
            total = max(total, len(read_mono(self.guide, self.sr)[0]))
        mix = np.zeros(total, np.float32)
        for s, y in items:
            a = int(s * self.sr)
            mix[a:a + len(y)] += y
        fmt, target = self._fmt(fmt, loud)
        ext = EXPORT_FORMATS.get(fmt, ("", "", ".wav"))[2]
        path = path or os.path.join(self.export_dir, f"{safe_name(self.name)}_doblaje_alineado{ext}")
        return write_audio_file(path, mix, self.sr, fmt, target, self._meta()), missing

    # ------------------------------------------------------------ guardar / abrir
    def to_dict(self):
        return dict(version=VERSION, name=self.name, sr=self.sr, characters=self.characters,
                    lines=self.lines, next_id=self.next_id, guide=self.guide,
                    guide_gain_db=self.guide_gain_db, gap_ms=self.gap_ms, cleanup=self.cleanup,
                    trash=self.trash, export=self.export,
                    saved=datetime.datetime.now().isoformat(timespec="seconds"))

    def save(self):
        self.ensure_folder()
        p = os.path.join(self.folder, PROJECT_FILE)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)  # guardado atómico
        try:
            shutil.copy2(p, p + ".bak")  # respaldo del último guardado bueno
        except OSError:
            pass
        # auto-backup con marca de tiempo (mantenemos los últimos 5)
        self._rotate_backups()
        self.dirty = False
        remember_project(self.folder)
        return p

    def _rotate_backups(self):
        """Mantiene hasta 5 copias de seguridad con fecha."""
        try:
            import glob as _glob
            base = os.path.join(self.folder, "proyecto.vozloca.bak.*")
            existing = sorted(_glob.glob(base), reverse=True)
            # eliminar los que sobren
            for old in existing[5:]:
                try:
                    os.remove(old)
                except OSError:
                    pass
            # crear nueva copia con timestamp
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = os.path.join(self.folder, f"proyecto.vozloca.bak.{ts}")
            shutil.copy2(os.path.join(self.folder, PROJECT_FILE), backup)
        except OSError:
            pass

    def save_as(self, new_folder):
        if os.path.abspath(new_folder) != os.path.abspath(self.folder):
            if os.path.exists(self.folder):
                shutil.copytree(self.folder, new_folder, dirs_exist_ok=True)
            self.folder = new_folder
            self.name = os.path.basename(new_folder.rstrip("/\\"))
        return self.save()

    @classmethod
    def load(cls, path):
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        pf = os.path.join(folder, PROJECT_FILE)
        try:
            with open(pf, encoding="utf-8") as f:
                d = json.load(f)
        except (ValueError, OSError):
            with open(pf + ".bak", encoding="utf-8") as f:  # archivo dañado: usar el respaldo
                d = json.load(f)
        p = cls(folder, d.get("sr", 48000))
        p.name = d.get("name", p.name)
        p.characters = {k: {**DEFAULTS, **v} for k, v in d.get("characters", {}).items()} or p.characters
        p.lines = d.get("lines", [])
        p.next_id = max(d.get("next_id", 1), 1 + max([ln["id"] for ln in p.lines], default=0))
        p.guide = d.get("guide")
        p.guide_gain_db = d.get("guide_gain_db", -6.0)
        p.gap_ms = d.get("gap_ms", 400)
        p.cleanup = upgrade_cleanup(d.get("cleanup", {}))
        p.trash = d.get("trash", [])
        p.export.update(d.get("export", {}))
        p.dirty = False
        p.recover()
        remember_project(folder)
        return p


def _join(a, b, sr, xfade_ms):
    """Une dos audios con un micro-crossfade (sin clics)."""
    a = np.asarray(a, np.float32)
    b = np.asarray(b, np.float32)
    n = min(int(sr * xfade_ms / 1000), len(a), len(b))
    if n < 2:
        return np.concatenate([a, b])
    w = np.linspace(0, 1, n, dtype=np.float32)
    mid = a[-n:] * (1 - w) + b[:n] * w
    return np.concatenate([a[:-n], mid, b[n:]])


# ------------------------------------------------------------ ajustes / recientes
def _settings_path():
    from paths import APP_DIR
    return os.path.join(APP_DIR, "ajustes.json")


def load_settings():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(d):
    try:
        with open(_settings_path(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def remember_project(folder):
    st = load_settings()
    rec = [r for r in st.get("recent", []) if os.path.normcase(r) != os.path.normcase(folder)]
    st["recent"] = ([folder] + rec)[:12]
    st["last"] = folder
    save_settings(st)


def recent_projects():
    return [r for r in load_settings().get("recent", []) if os.path.exists(os.path.join(r, PROJECT_FILE))]


def parse_tc(s):
    """'83.5', '1:23.5' o '00:01:23.5' -> segundos."""
    s = (s or "").strip()
    if not s:
        return None
    parts = s.replace(",", ".").split(":")
    try:
        v = 0.0
        for part in parts:
            v = v * 60 + float(part)
        return v
    except ValueError:
        return None


def fmt_tc(v):
    if v is None:
        return ""
    m, s = divmod(max(0.0, v), 60)
    h, m = divmod(int(m), 60)
    return f"{h:02d}:{m:02d}:{s:05.2f}"


def batch_process(files, params, cleanup, out_dir, fmt="WAV 24-bit (estudio)", loud=None, suffix="", voice=True,
                  profile=None, progress=None):
    """Aplica limpieza y/o voz a muchos archivos. Devuelve (ok, errores)."""
    os.makedirs(out_dir, exist_ok=True)
    ok, errors = [], []
    ext = EXPORT_FORMATS.get(fmt, ("", "", ".wav"))[2]
    for i, f in enumerate(files):
        if progress:
            progress(i, len(files), os.path.basename(f))
        try:
            data, sr = read_mono(f)
            y = render(data, sr, params, cleanup=cleanup, profile=profile, voice=voice)
            dst = os.path.join(out_dir, os.path.splitext(os.path.basename(f))[0] + suffix + ext)
            ok.append(write_audio_file(dst, y, sr, fmt, loud, dict(title=os.path.basename(f), software="VozLoca Studio")))
        except Exception as ex:  # noqa: BLE001
            errors.append(f"{os.path.basename(f)}: {ex}")
    if progress:
        progress(len(files), len(files), "")
    return ok, errors


def write_audio(path, y, sr, subtype="PCM_24", normalize=True):
    y = np.asarray(y, np.float32)
    if normalize:
        y = peak_normalize(y)
    sf.write(path, np.clip(y, -1, 1), sr, subtype=subtype)
    return path
