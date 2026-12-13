"""
VozLoca Studio — estudio de locución, doblaje, podcast y postproducción
con voces transformadas (estilo Marc Rebillet: RC-505 + Zoom V6, pero en digital).

GRABAR
  R            grabar nueva toma / parar
  P            pausa / continuar la grabación
  Esc          detener (grabación o reproducción)
  A            seguir grabando al final de la toma actual
  Shift+R      regrabar: reemplaza la toma actual (Ctrl+Z la recupera)
  J            punch-in: regraba sólo la zona seleccionada (con pre-roll)
  Q            grabación rápida: línea nueva + grabar

REPRODUCIR Y EDITAR
  Espacio      reproducir / parar (selección, o desde el cursor)
  Inicio       ir al principio          L   bucle on/off
  Ctrl+X/C/V   cortar / copiar / pegar  Supr   borrar selección
  Ctrl+A       seleccionar todo         Ctrl+Z / Ctrl+Y   deshacer / rehacer
  Rueda        zoom                     Shift+Rueda       desplazar

VOCES Y PROYECTO
  1-9          voces favoritas: 1 Natural · 2 Locutor FM · 3 Hombre→Mujer · 4 Mujer→Hombre
               5 Radio AM · 6 Teléfono · 7 Robot · 8 Voz aguda RC-505 · 9 Villano
  Ctrl+S guardar · Ctrl+O abrir · Ctrl+N nuevo · Ctrl+I importar audio
  (el proyecto se guarda solo después de cada grabación, borrado o edición)

PODCAST EN VIVO (Grabar → Modo podcast)
  F1-F8 pads de sonido · M marcador · 1-9 voces
"""
import os
import json
import time
import threading
import numpy as np
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import multiprocessing as mp
import editing as ed
import audio_io as aio
from audio_worker import AudioClient
from paths import ERROR_LOG, PROCESSED_DIR, APP_DIR
from dsp import (PRESETS, PRESET_GROUPS, PRESET_CATEGORY, FAVORITES, DEFAULTS, PARAMS, TABS,
                 USER_GROUP, CLEAN_PARAMS, CLEAN_DEFAULTS, CLEAN_PRESETS, preset_params, load_user_presets,
                 save_user_preset, delete_user_preset, learn_noise_profile, LOUDNESS_TARGETS,
                 integrated_lufs)
from project import (Project, read_mono, render, parse_tc, fmt_tc, PROJECT_FILE, AUDIO_TYPES,
                     batch_process, EXPORT_FORMATS, write_audio_file, load_settings, save_settings,
                     recent_projects, safe_name)

APP = "VozLoca Studio"
NATURAL = "Natural (EQ + compresor)"
AUTOSAVE_S = 30

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PALETA DE DISEÑO — VozLoca Studio (tema oscuro profesional)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COLOR_BG      = "#121418"   # fondo principal (casi negro azulado)
COLOR_PANEL   = "#1b1e26"   # paneles secundarios
COLOR_SURFACE = "#222630"   # superficies elevadas (tarjetas, botones secundarios)
COLOR_INPUT   = "#2a2e3a"   # campos de entrada / combos
COLOR_BORDER  = "#3a4050"   # bordes sutiles
COLOR_TEXT    = "#e8ecf2"   # texto primario
COLOR_TEXT_DIM= "#9aa3b2"   # texto secundario / atenuado
COLOR_ACCENT  = "#4fc3f7"   # acento principal (cian claro)
COLOR_ACCENT_DARK = "#29a3d8"
COLOR_SUCCESS = "#69db7c"   # verde (audio OK, grabado)
COLOR_WARNING = "#ffd166"   # ámbar (pausa)
COLOR_ERROR   = "#ff6b6b"   # rojo (error, grabación activa)
COLOR_PLAY    = "#4fc3f7"   # reproducción
COLOR_RECORD  = "#ff4d4d"   # grabación
COLOR_PAUSE   = "#ffb300"   # pausa
COLOR_LOOP    = "#9d4edd"   # bucle (morado)
COLOR_METER_LOW  = "#3c3"
COLOR_METER_MID  = "#fc3"
COLOR_METER_HIGH = "#f33"

FONTO_UI      = ("Segoe UI", 10)
FONTO_UI_BOLD = ("Segoe UI", 10, "bold")
FONTO_TITLE   = ("Segoe UI", 12, "bold")
FONTO_MONO    = ("Consolas", 11)
FONTO_BIG     = ("Segoe UI", 11, "bold")
FONTO_TIME    = ("Consolas", 22, "bold")

# Estilos ttk personalizados
def _setup_ttk_styles():
    st = ttk.Style()
    try:
        st.theme_use("vista")
    except tk.TclError:
        pass
    # Frame
    st.configure("TFrame", background=COLOR_BG)
    st.configure("Panel.TFrame", background=COLOR_PANEL)
    st.configure("Surface.TFrame", background=COLOR_SURFACE, borderwidth=1, relief="solid")
    st.configure("Card.TFrame", background=COLOR_SURFACE, borderwidth=1, relief="solid")
    # Label
    st.configure("TLabel", background=COLOR_BG, foreground=COLOR_TEXT, font=FONTO_UI)
    st.configure("Panel.TLabel", background=COLOR_PANEL, foreground=COLOR_TEXT, font=FONTO_UI)
    st.configure("Surface.TLabel", background=COLOR_SURFACE, foreground=COLOR_TEXT, font=FONTO_UI)
    st.configure("Muted.TLabel", background=COLOR_BG, foreground=COLOR_TEXT_DIM, font=FONTO_UI)
    st.configure("Title.TLabel", background=COLOR_BG, foreground=COLOR_TEXT, font=FONTO_TITLE)
    st.configure("Small.Muted.TLabel", background=COLOR_BG, foreground=COLOR_TEXT_DIM, font=("Segoe UI", 9))
    # Labelframe
    st.configure("TLabelframe", background=COLOR_PANEL, foreground=COLOR_TEXT_DIM, borderwidth=1, relief="solid")
    st.configure("TLabelframe.Label", background=COLOR_PANEL, foreground=COLOR_ACCENT, font=FONTO_UI_BOLD)
    # Combobox / Spinbox / Entry
    st.configure("TCombobox", fieldbackground=COLOR_INPUT, background=COLOR_INPUT, foreground=COLOR_TEXT,
                 bordercolor=COLOR_BORDER, arrowcolor=COLOR_ACCENT, font=FONTO_UI)
    st.configure("TSpinbox", fieldbackground=COLOR_INPUT, background=COLOR_INPUT, foreground=COLOR_TEXT,
                 bordercolor=COLOR_BORDER, arrowcolor=COLOR_ACCENT, font=FONTO_UI)
    st.configure("TEntry", fieldbackground=COLOR_INPUT, background=COLOR_INPUT, foreground=COLOR_TEXT,
                 bordercolor=COLOR_BORDER, insertcolor=COLOR_ACCENT, font=FONTO_UI)
    # Checkbutton / Radiobutton
    st.configure("TCheckbutton", background=COLOR_PANEL, foreground=COLOR_TEXT, font=FONTO_UI)
    st.configure("TRadiobutton", background=COLOR_PANEL, foreground=COLOR_TEXT, font=FONTO_UI)
    # Notebook
    st.configure("TNotebook", background=COLOR_BG, borderwidth=0)
    st.configure("TNotebook.Tab", background=COLOR_SURFACE, foreground=COLOR_TEXT_DIM,
                 font=FONTO_UI, padding=[12, 6], borderwidth=0)
    st.map("TNotebook.Tab", background=[("selected", COLOR_SURFACE), ("active", COLOR_BORDER)],
           foreground=[("selected", COLOR_ACCENT), ("active", COLOR_TEXT)])
    # Button
    st.configure("TButton", background=COLOR_SURFACE, foreground=COLOR_TEXT, font=FONTO_UI,
                 bordercolor=COLOR_BORDER, focuscolor=COLOR_BORDER)
    st.map("TButton", background=[("active", COLOR_BORDER), ("pressed", COLOR_ACCENT_DARK)],
           foreground=[("active", COLOR_TEXT), ("pressed", COLOR_TEXT)])



def fmt_s(sec):
    m, s = divmod(max(0.0, sec), 60)
    return f"{int(m)}:{s:05.2f}"


def ask_number(parent, title, label, value, lo, hi, inc=1.0):
    """Pequeño diálogo numérico. Devuelve float o None."""
    top = tk.Toplevel(parent)
    top.title(title)
    top.transient(parent)
    ttk.Label(top, text=label).pack(padx=12, pady=(10, 4))
    v = tk.DoubleVar(value=value)
    sp = ttk.Spinbox(top, from_=lo, to=hi, increment=inc, textvariable=v, width=10)
    sp.pack(padx=12)
    res = {}

    def ok():
        try:
            res["v"] = float(v.get())
        except (tk.TclError, ValueError):
            pass
        top.destroy()
    ttk.Button(top, text="Aceptar", command=ok).pack(pady=8)
    top.bind("<Return>", lambda e: ok())
    top.bind("<Escape>", lambda e: top.destroy())
    sp.focus_set()
    top.grab_set()
    top.wait_window()
    return res.get("v")


# ====================================================================== diálogos
class LineDialog(tk.Toplevel):
    def __init__(self, master, characters, character="", text="", tc=None, title="Línea"):
        super().__init__(master)
        self.title(title)
        self.result = None
        self.transient(master)
        ttk.Label(self, text="Personaje:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.ch = ttk.Combobox(self, values=sorted(characters), width=30)
        self.ch.set(character)
        self.ch.grid(row=0, column=1, sticky="we", padx=6)
        ttk.Label(self, text="Texto:").grid(row=1, column=0, sticky="nw", padx=6)
        self.tx = tk.Text(self, width=60, height=5, wrap="word")
        self.tx.insert("1.0", text)
        self.tx.grid(row=1, column=1, padx=6, pady=4)
        ttk.Label(self, text="Timecode en guía\n(opcional, ej 01:23.5):").grid(row=2, column=0, sticky="w", padx=6)
        self.tc = ttk.Entry(self, width=16)
        self.tc.insert(0, fmt_tc(tc))
        self.tc.grid(row=2, column=1, sticky="w", padx=6)
        b = ttk.Frame(self)
        b.grid(row=3, column=0, columnspan=2, pady=6)
        ttk.Button(b, text="Aceptar", command=self._ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancelar", command=self.destroy).pack(side="left", padx=4)
        self.bind("<Escape>", lambda e: self.destroy())
        self.ch.focus_set()
        self.grab_set()
        self.wait_window()

    def _ok(self):
        ch = self.ch.get().strip().upper() or "NARRADOR"
        self.result = (ch, self.tx.get("1.0", "end").strip(), parse_tc(self.tc.get()))
        self.destroy()


class VoiceEditor(tk.Toplevel):
    """Editor de la voz de un personaje: navegador de presets + cadena completa en pestañas."""

    def __init__(self, app, character):
        super().__init__(app.root)
        self.app = app
        self.character = character
        self.title(f"Voz de {character}")
        self.geometry("980x640")
        self.params = app.project.characters[character]

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=6)
        left = ttk.Frame(pw)
        pw.add(left, weight=1)
        ttk.Label(left, text="Presets (clic para probar en vivo)", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._pick)
        self._fill_tree()

        right = ttk.Frame(pw)
        pw.add(right, weight=2)
        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True)
        frames = {}
        for t in TABS:
            f = ttk.Frame(nb, padding=6)
            f.columnconfigure(1, weight=1)
            nb.add(f, text=t)
            frames[t] = f
        self.vars = {}
        rows = {t: 0 for t in TABS}
        for k, (label, lo, hi, _d, tab) in PARAMS.items():
            f = frames[tab]
            r = rows[tab]
            rows[tab] += 1
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
            v = tk.DoubleVar(value=self.params.get(k, DEFAULTS[k]))
            ttk.Scale(f, from_=lo, to=hi, variable=v,
                      command=lambda _v, k=k: self._changed(k)).grid(row=r, column=1, sticky="we", padx=6)
            lab = ttk.Label(f, width=7)
            lab.grid(row=r, column=2)
            self.vars[k] = (v, lab)
        hints = {
            "Tono y formantes": "Tono = qué tan aguda o grave suena la nota.  Formantes = tamaño de la garganta (lo que hace "
                                "que suene a hombre, mujer, niño o gigante).  Para cambiar de género mueve ambos: "
                                "Hombre→Mujer ≈ tono +4…+6 y formantes +2.5…+3.  Mujer→Hombre ≈ tono −4 y formantes −2.8.",
            "Radio / medio": "Simula por dónde 'viaja' la voz.  Radio antigua y teléfono: 300–3400 Hz.  Megáfono: 500–4000 Hz "
                             "con drive alto.  Walkie-talkie: 500–2600 Hz + estática.",
            "EQ y dinámica": "Locutor: pasa-altos 80 Hz, graves +2…+4, presencia +2…+3, compresión 4:1 (radio FM hasta 10:1). "
                             "La limpieza de ruido está en el botón 🧹 de la ventana principal.",
        }
        for t, h in hints.items():
            ttk.Label(frames[t], text=h, foreground="#666", wraplength=560, justify="left").grid(
                row=rows[t], column=0, columnspan=3, sticky="w", pady=(10, 0))

        b = ttk.Frame(self)
        b.pack(fill="x", padx=8, pady=6)
        ttk.Button(b, text="▶ Escuchar toma con esta voz", command=self._audition).pack(side="left")
        ttk.Button(b, text="💾 Guardar como mi preset…", command=self._save_preset).pack(side="left", padx=6)
        ttk.Button(b, text="Borrar mi preset", command=self._del_preset).pack(side="left")
        ttk.Button(b, text="Copiar voz a otro personaje…", command=self._copy_to).pack(side="left", padx=6)
        ttk.Button(b, text="Restablecer", command=lambda: self.load_preset(NATURAL)).pack(side="left")
        ttk.Button(b, text="Cerrar", command=self.destroy).pack(side="right")
        ttk.Label(self, text="Los cambios se oyen en vivo en el monitor y se aplican a todas las tomas de este personaje.",
                  foreground="#666").pack(pady=(0, 6))
        self._labels()

    def _fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        for cat, items in PRESET_GROUPS.items():
            if not items:
                continue
            node = self.tree.insert("", "end", text=cat, open=True)
            for name in items:
                self.tree.insert(node, "end", iid="p::" + name, text=("★ " if name in FAVORITES else "") + name)

    def _pick(self, e):
        s = self.tree.selection()
        if s and s[0].startswith("p::"):
            self.load_preset(s[0][3:])

    def load_preset(self, name):
        self.params.clear()
        self.params.update(preset_params(name))
        for k, (v, _) in self.vars.items():
            v.set(self.params[k])
        self._labels()
        self.app.voice_changed(preset=name)

    def _changed(self, k):
        self.params[k] = float(self.vars[k][0].get())
        self._labels()
        self.app.voice_changed()

    def _labels(self):
        for k, (v, lab) in self.vars.items():
            x = v.get()
            lab.config(text=f"{x:.2f}" if abs(x) < 10 else f"{x:.0f}")

    def _audition(self):
        self.app.wet_var.set(True)
        self.app.refresh_wave()
        self.app.play()

    def _save_preset(self):
        top = tk.Toplevel(self)
        top.title("Guardar preset")
        ttk.Label(top, text="Nombre del preset:").pack(padx=10, pady=(10, 2))
        e = ttk.Entry(top, width=36)
        e.insert(0, f"Voz de {self.character}")
        e.pack(padx=10)

        def ok():
            name = e.get().strip()
            if not name:
                return
            if name in PRESETS and PRESET_CATEGORY.get(name) != USER_GROUP:
                messagebox.showinfo(APP, "Ese nombre ya lo usa un preset de fábrica; elige otro.", parent=top)
                return
            save_user_preset(name, self.params)
            self._fill_tree()
            self.app.refresh_preset_combo()
            top.destroy()
        ttk.Button(top, text="Guardar", command=ok).pack(pady=8)
        e.focus_set()

    def _del_preset(self):
        s = self.tree.selection()
        name = s[0][3:] if s and s[0].startswith("p::") else None
        if not name or PRESET_CATEGORY.get(name) != USER_GROUP:
            messagebox.showinfo(APP, "Selecciona uno de 'Mis presets' para borrarlo.", parent=self)
            return
        if messagebox.askyesno(APP, f"¿Borrar el preset '{name}'?", parent=self):
            delete_user_preset(name)
            self._fill_tree()
            self.app.refresh_preset_combo()

    def _copy_to(self):
        others = [c for c in self.app.project.characters if c != self.character]
        if not others:
            messagebox.showinfo(APP, "No hay otros personajes.", parent=self)
            return
        dlg = tk.Toplevel(self)
        dlg.title("Copiar voz a…")
        cb = ttk.Combobox(dlg, values=others, state="readonly")
        cb.current(0)
        cb.pack(padx=10, pady=10)

        def ok():
            self.app.project.characters[cb.get()] = dict(self.params)
            self.app.project.dirty = True
            dlg.destroy()
        ttk.Button(dlg, text="Copiar", command=ok).pack(pady=6)


class CleanupWindow(tk.Toplevel):
    """Limpieza de ruido y mejora de voz (se aplica a todo el proyecto: en vivo, al escuchar y al exportar)."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("🧹 Limpieza de ruido y mejora de voz")
        self.geometry("620x560")
        c = app.project.cleanup
        self.en = tk.BooleanVar(value=c.get("enabled", False))
        ttk.Checkbutton(self, text="Activar limpieza y mejora (en vivo, al escuchar y al exportar)",
                        variable=self.en, command=self._changed).pack(anchor="w", padx=10, pady=(10, 4))
        pf = ttk.Frame(self)
        pf.pack(fill="x", padx=10)
        ttk.Label(pf, text="Punto de partida:").pack(side="left")
        self.pre = ttk.Combobox(pf, values=list(CLEAN_PRESETS), state="readonly", width=32)
        self.pre.pack(side="left", padx=6)
        self.pre.bind("<<ComboboxSelected>>", lambda e: self._load(self.pre.get()))

        f = ttk.LabelFrame(self, text="Controles", padding=8)
        f.pack(fill="x", padx=10, pady=6)
        f.columnconfigure(1, weight=1)
        self.vars = {}
        for r, (k, (label, lo, hi, _d)) in enumerate(CLEAN_PARAMS.items()):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
            v = tk.DoubleVar(value=c.get(k, _d))
            ttk.Scale(f, from_=lo, to=hi, variable=v, command=lambda _v: self._changed()).grid(row=r, column=1, sticky="we", padx=6)
            lab = ttk.Label(f, width=6)
            lab.grid(row=r, column=2)
            self.vars[k] = (v, lab)
        r = len(CLEAN_PARAMS)
        ttk.Label(f, text="Expander (umbral dB):").grid(row=r, column=0, sticky="w", pady=4)
        self.exp_thr = tk.DoubleVar(value=c.get("expand_thresh", -45))
        ttk.Scale(f, from_=-60, to=-20, variable=self.exp_thr,
                  command=lambda _v: self._changed()).grid(row=r, column=1, sticky="we", padx=6)
        self.exp_thr_lbl = ttk.Label(f, width=6)
        self.exp_thr_lbl.grid(row=r, column=2)
        ttk.Label(f, text="ratio:").grid(row=r+1, column=0, sticky="w", pady=2)
        self.exp_rat = tk.DoubleVar(value=c.get("expand_ratio", 2))
        ttk.Scale(f, from_=1, to=8, variable=self.exp_rat,
                  command=lambda _v: self._changed()).grid(row=r+1, column=1, sticky="we", padx=6)
        self.exp_rat_lbl = ttk.Label(f, width=6)
        self.exp_rat_lbl.grid(row=r+1, column=2)
        r2 = r + 2
        ttk.Label(f, text="De-clipper (reparar picos recortados):").grid(row=r2, column=0, sticky="w", pady=4)
        self.declip = tk.DoubleVar(value=c.get("declips", 0))
        ttk.Scale(f, from_=0, to=1, variable=self.declip,
                  command=lambda _v: self._changed()).grid(row=r2, column=1, sticky="we", padx=6)
        self.declip_lbl = ttk.Label(f, width=6)
        self.declip_lbl.grid(row=r2, column=2)
        r3 = r2 + 1
        ttk.Label(f, text="Quitar zumbido eléctrico:").grid(row=r3, column=0, sticky="w", pady=4)
        hf = ttk.Frame(f)
        hf.grid(row=r3, column=1, sticky="w")
        self.hum = tk.IntVar(value=int(c.get("hum", 0)))
        for txt, val in (("Apagado", 0), ("60 Hz (México, EUA)", 60), ("50 Hz (Europa, Sudamérica)", 50)):
            ttk.Radiobutton(hf, text=txt, value=val, variable=self.hum, command=self._changed).pack(side="left", padx=4)

        p = ttk.LabelFrame(self, text="Perfil de ruido (opcional, limpia mucho más)", padding=8)
        p.pack(fill="x", padx=10, pady=6)
        ttk.Label(p, text="1) Graba 2-3 segundos de silencio (sólo el ruido del cuarto) o selecciónalos en una toma.\n"
                          "2) Pulsa 'Aprender ruido'. La reducción usará esa 'huella' en vez de adivinar.",
                  foreground="#555", justify="left").pack(anchor="w")
        pb = ttk.Frame(p)
        pb.pack(fill="x", pady=4)
        ttk.Button(pb, text="Aprender ruido de la selección", command=self._learn).pack(side="left")
        self.auto_prof = tk.BooleanVar(value=c.get("auto_profile", True))
        ttk.Checkbutton(p, text="Perfil automático por toma (recomendado: aprende el ruido de las pausas de cada grabación)",
                        variable=self.auto_prof, command=self._changed).pack(anchor="w")
        self.use_prof = tk.BooleanVar(value=c.get("use_profile", False))
        ttk.Checkbutton(pb, text="Usar perfil", variable=self.use_prof, command=self._changed).pack(side="left", padx=8)
        ttk.Button(pb, text="Borrar perfil", command=self._clear_profile).pack(side="left")
        self.prof_lbl = ttk.Label(p, text="")
        self.prof_lbl.pack(anchor="w")

        b = ttk.Frame(self)
        b.pack(fill="x", padx=10, pady=8)
        ttk.Button(b, text="▶ Escuchar toma", command=self._listen).pack(side="left")
        self.ab = tk.Button(b, text="Mantén para oír SIN limpieza", relief="raised")
        self.ab.pack(side="left", padx=6)
        self.ab.bind("<ButtonPress-1>", lambda e: self._ab(False))
        self.ab.bind("<ButtonRelease-1>", lambda e: self._ab(True))
        ttk.Button(b, text="Aplicar a la toma (permanente)", command=app.bake_cleanup).pack(side="left", padx=6)
        ttk.Button(b, text="Cerrar", command=self.destroy).pack(side="right")
        ttk.Label(self, text="Consejo: empieza con 'Estándar'. Si la voz suena 'metálica' o 'bajo el agua', baja la "
                             "reducción de ruido. La puerta sirve para silenciar por completo las pausas.",
                  foreground="#666", wraplength=580, justify="left").pack(padx=10, anchor="w")
        self._labels()
        self._prof_status()

    def _labels(self):
        for k, (v, lab) in self.vars.items():
            x = v.get()
            lab.config(text=f"{x:.2f}" if abs(x) < 10 else f"{x:.0f}")
        self.exp_thr_lbl.config(text=f"{self.exp_thr.get():.0f} dB")
        self.exp_rat_lbl.config(text=f"{self.exp_rat.get():.1f}:1")
        self.declip_lbl.config(text=f"{self.declip.get():.2f}")

    def _prof_status(self):
        prof = self.app.project.noise_profile()
        self.prof_lbl.config(text="Perfil de ruido: " + ("guardado en el proyecto ✔" if prof is not None else "ninguno"))

    def _collect(self):
        c = self.app.project.cleanup
        c["enabled"] = bool(self.en.get())
        for k, (v, _) in self.vars.items():
            c[k] = round(float(v.get()), 3)
        c["expand_thresh"] = round(float(self.exp_thr.get()), 1)
        c["expand_ratio"] = round(float(self.exp_rat.get()), 1)
        c["declips"] = round(float(self.declip.get()), 3)
        c["hum"] = int(self.hum.get())
        c["use_profile"] = bool(self.use_prof.get())
        c["auto_profile"] = bool(self.auto_prof.get())

    def _changed(self):
        self._labels()
        self._collect()
        self.app.cleanup_changed()

    def _load(self, name):
        c = dict(CLEAN_DEFAULTS)
        c.update(CLEAN_PRESETS[name])
        c["hum"] = int(self.hum.get())
        self.en.set(True)
        for k, (v, _) in self.vars.items():
            v.set(c[k])
        self.exp_thr.set(c.get("expand_thresh", -45))
        self.exp_rat.set(c.get("expand_ratio", 2))
        self.declip.set(c.get("declips", 0))
        self._changed()

    def _learn(self):
        take = self.app.take()
        if take is None or not self.app.sel:
            messagebox.showinfo(APP, "Selecciona en la forma de onda un trozo donde NO hables (sólo ruido de fondo), "
                                     "de al menos medio segundo.", parent=self)
            return
        a, b = self.app.sel
        dry = self.app.project.take_audio(take)
        seg = dry[a:min(b, len(dry))]
        if len(seg) < self.app.project.sr * 0.4:
            messagebox.showinfo(APP, "La selección es muy corta: usa al menos medio segundo de ruido.", parent=self)
            return
        prof = learn_noise_profile(seg, self.app.project.sr)
        if prof is None:
            return
        self.app.project.set_noise_profile(prof)
        self.use_prof.set(True)
        self.en.set(True)
        self._changed()
        self._prof_status()

    def _clear_profile(self):
        p = self.app.project.profile_path
        if os.path.exists(p):
            os.remove(p)
        self.app.project._profile = None
        self.use_prof.set(False)
        self._changed()
        self._prof_status()

    def _listen(self):
        self.app.wet_var.set(True)
        self.app.refresh_wave()
        self.app.play()

    def _ab(self, on):
        self.app.ab_bypass = not on
        self.app.refresh_wave()
        if self.app.io.player:
            self.app.play(keep_pos=True)


class BatchWindow(tk.Toplevel):
    """Aplica una voz y/o la limpieza a muchos archivos de golpe."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Procesar archivos por lotes")
        self.geometry("720x520")
        self.files = []
        top = ttk.Frame(self)
        top.pack(fill="both", expand=True, padx=10, pady=8)
        ttk.Label(top, text="Archivos (audio o video si tienes ffmpeg):").pack(anchor="w")
        self.lb = tk.Listbox(top, height=10, selectmode="extended")
        self.lb.pack(fill="both", expand=True)
        fb = ttk.Frame(top)
        fb.pack(fill="x", pady=4)
        ttk.Button(fb, text="+ Agregar archivos…", command=self._add).pack(side="left")
        ttk.Button(fb, text="Quitar seleccionados", command=self._remove).pack(side="left", padx=6)

        opt = ttk.LabelFrame(self, text="Qué aplicar", padding=8)
        opt.pack(fill="x", padx=10)
        ttk.Label(opt, text="Voz:").grid(row=0, column=0, sticky="w")
        self.names = ["(ninguna — sólo limpieza)"] + [n for items in PRESET_GROUPS.values() for n in items]
        self.voice = ttk.Combobox(opt, values=self.names, state="readonly", width=50, height=30)
        self.voice.current(0)
        self.voice.grid(row=0, column=1, sticky="w", padx=6)
        self.cur_voice = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="Usar la voz del personaje actual", variable=self.cur_voice).grid(row=1, column=1, sticky="w", padx=6)
        self.clean = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Aplicar la limpieza de ruido y mejora (ajustes de 🧹)", variable=self.clean).grid(row=2, column=1, sticky="w", padx=6)
        ttk.Label(opt, text="Volumen final:").grid(row=3, column=0, sticky="w")
        self.loud = ttk.Combobox(opt, values=list(LOUDNESS_TARGETS), state="readonly", width=40)
        self.loud.set(app.project.export.get("loud"))
        self.loud.grid(row=3, column=1, sticky="w", padx=6)
        ttk.Label(opt, text="Formato:").grid(row=4, column=0, sticky="w")
        self.fmt = ttk.Combobox(opt, values=list(EXPORT_FORMATS), state="readonly", width=40)
        self.fmt.set(app.project.export.get("fmt"))
        self.fmt.grid(row=4, column=1, sticky="w", padx=6)
        ttk.Label(opt, text="Carpeta destino:").grid(row=5, column=0, sticky="w")
        self.out = tk.StringVar(value=PROCESSED_DIR)
        of = ttk.Frame(opt)
        of.grid(row=5, column=1, sticky="we", padx=6)
        ttk.Entry(of, textvariable=self.out, width=52).pack(side="left")
        ttk.Button(of, text="…", width=3, command=self._pick_out).pack(side="left", padx=2)

        bb = ttk.Frame(self)
        bb.pack(fill="x", padx=10, pady=8)
        self.run_btn = ttk.Button(bb, text="▶ Procesar", command=self._run)
        self.run_btn.pack(side="left")
        self.prog = ttk.Label(bb, text="")
        self.prog.pack(side="left", padx=10)
        ttk.Button(bb, text="Cerrar", command=self.destroy).pack(side="right")

    def _add(self):
        fs = filedialog.askopenfilenames(parent=self, filetypes=[("Audio / video", AUDIO_TYPES), ("Todos", "*.*")])
        for f in fs:
            if f not in self.files:
                self.files.append(f)
                self.lb.insert("end", os.path.basename(f))

    def _remove(self):
        for i in reversed(self.lb.curselection()):
            self.lb.delete(i)
            self.files.pop(i)

    def _pick_out(self):
        d = filedialog.askdirectory(parent=self)
        if d:
            self.out.set(d)

    def _run(self):
        if not self.files:
            return
        if self.cur_voice.get():
            params, voice, suffix = dict(self.app.voice()), True, "_" + self.app.line()["character"]
        elif self.voice.current() <= 0:
            params, voice, suffix = dict(DEFAULTS), False, "_limpio"
        else:
            name = self.names[self.voice.current()]
            params, voice, suffix = preset_params(name), True, "_" + "".join(ch for ch in name if ch.isalnum())[:20]
        cleanup = dict(self.app.project.cleanup) if self.clean.get() else None
        if cleanup is not None:
            cleanup["enabled"] = True
        prof = self.app.project.noise_profile() if cleanup and cleanup.get("use_profile") else None
        fmt, loud = self.fmt.get(), LOUDNESS_TARGETS.get(self.loud.get())
        files, out = list(self.files), self.out.get()
        self.run_btn.state(["disabled"])

        def progress(i, n, name):
            self.after(0, lambda: self.prog.config(text=f"{i}/{n}  {name}"))

        def work():
            ok, errs = batch_process(files, params, cleanup, out, fmt, loud, suffix, voice, prof, progress)
            self.after(0, lambda: self._done(ok, errs, out))
        threading.Thread(target=work, daemon=True).start()

    def _done(self, ok, errs, out):
        self.run_btn.state(["!disabled"])
        msg = f"Listo: {len(ok)} archivo(s) en\n{out}"
        if errs:
            msg += "\n\nCon errores:\n" + "\n".join(errs[:8])
        if messagebox.askyesno(APP, msg + "\n\n¿Abrir la carpeta?", parent=self):
            Studio._open_folder(out)


class PodcastWindow(tk.Toplevel):
    """Modo podcast / transmisión en vivo: sesión continua grabada a disco, marcadores,
    pads de sonido (F1-F8), cambio de voz al instante y limpieza al aire."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("🎙 Podcast en vivo")
        self.geometry("760x620")
        self.configure(bg="#15161a")
        self.session = None
        self.markers = []
        self.t0 = None
        self.pads = [None] * 8
        st = load_settings()
        self.pad_paths = (list(st.get("pads") or []) + [None] * 8)[:8]
        hdr = tk.Frame(self, bg="#15161a")
        hdr.pack(fill="x", padx=10, pady=8)
        self.air_btn = tk.Button(hdr, text="🔴  INICIAR SESIÓN / AL AIRE", font=("Segoe UI", 16, "bold"), bg="#b71c1c",
                                 fg="white", activebackground="#b71c1c", relief="flat", height=2, command=self.toggle_session)
        self.air_btn.pack(side="left", fill="x", expand=True)
        self.clock = tk.Label(hdr, text="00:00:00", font=("Consolas", 30, "bold"), fg="#9e9e9e", bg="#000", padx=12)
        self.clock.pack(side="left", padx=8)
        row = tk.Frame(self, bg="#15161a")
        row.pack(fill="x", padx=10)
        tk.Button(row, text="📍 Marcador (M)", font=("Segoe UI", 11, "bold"), bg="#1565c0", fg="white", relief="flat",
                  command=self.marker, width=16).pack(side="left")
        self.mk_lbl = tk.Label(row, text="Sin marcadores", fg="#bbb", bg="#15161a", font=("Segoe UI", 10))
        self.mk_lbl.pack(side="left", padx=10)

        pf = tk.LabelFrame(self, text=" Pads de sonido (clic = sonar · botón derecho = asignar audio) ", fg="#ddd",
                           bg="#15161a", font=("Segoe UI", 10, "bold"))
        pf.pack(fill="x", padx=10, pady=8)
        self.pad_btns = []
        for i in range(8):
            b = tk.Button(pf, text="", font=("Segoe UI", 10, "bold"), bg="#263238", fg="white", relief="flat",
                          width=16, height=3, wraplength=140, command=lambda i=i: self.fire(i))
            b.grid(row=i // 4, column=i % 4, padx=4, pady=4)
            b.bind("<Button-3>", lambda e, i=i: self.assign(i))
            self.pad_btns.append(b)
        pr = tk.Frame(pf, bg="#15161a")
        pr.grid(row=2, column=0, columnspan=4, sticky="we", pady=4)
        tk.Label(pr, text="Volumen pads", fg="#ddd", bg="#15161a").pack(side="left")
        self.pad_vol = tk.DoubleVar(value=0.8)
        ttk.Scale(pr, from_=0, to=1.2, variable=self.pad_vol, length=200,
                  command=lambda v: self.app.audio.pad_gain(float(v))).pack(side="left", padx=6)
        tk.Button(pr, text="■ Silenciar pads", bg="#424242", fg="white", relief="flat",
                  command=self.app.audio.pads_stop).pack(side="left", padx=8)

        vf = tk.LabelFrame(self, text=" Voz al aire (teclas 1-9) ", fg="#ddd", bg="#15161a", font=("Segoe UI", 10, "bold"))
        vf.pack(fill="x", padx=10, pady=4)
        for i, name in enumerate(FAVORITES[:9]):
            tk.Button(vf, text=f"{i + 1}  {name[:22]}", bg="#37474f", fg="white", relief="flat", width=24, anchor="w",
                      command=lambda n=name: self.app.quick_preset(n, force=True)).grid(row=i // 3, column=i % 3, padx=3, pady=3)
        cf = tk.Frame(self, bg="#15161a")
        cf.pack(fill="x", padx=10, pady=4)
        self.clean = tk.BooleanVar(value=self.app.project.cleanup.get("enabled", False))
        tk.Checkbutton(cf, text="🧹 Limpieza de ruido al aire", variable=self.clean, command=self.toggle_clean, bg="#15161a",
                       fg="#ddd", selectcolor="#333", activebackground="#15161a", font=("Segoe UI", 10)).pack(side="left")
        tk.Button(cf, text="Ajustes de limpieza…", command=self.app.open_cleanup, bg="#424242", fg="white",
                  relief="flat").pack(side="left", padx=8)
        tk.Label(self, text="Para transmitir por Zoom, Discord u OBS: instala VB-CABLE (gratis), elige como Salida "
                            "«CABLE Input» y en la otra app usa como micrófono «CABLE Output».\n"
                            "La sesión se graba en la carpeta del proyecto → sesiones: «programa.wav» (lo que sale al "
                            "aire) y «voz_limpia.wav» (micrófono sin efectos, para re-editar).",
                 fg="#9e9e9e", bg="#15161a", justify="left", wraplength=720, font=("Segoe UI", 9)).pack(padx=10, pady=8, anchor="w")
        for i in range(8):
            self.bind(f"<F{i + 1}>", lambda e, i=i: self.fire(i))
            self.app.root.bind(f"<F{i + 1}>", lambda e, i=i: self.fire(i))
        self.bind("<m>", lambda e: self.marker())
        self.bind("<M>", lambda e: self.marker())
        for i, name in enumerate(FAVORITES[:9]):
            self.bind(str(i + 1), lambda e, n=name: self.app.quick_preset(n, force=True))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._load_pads()
        self._tick()

    # ------------------------------------------------------------ pads
    def _load_pads(self):
        for i, p in enumerate(self.pad_paths):
            self.pads[i] = None
            if p and os.path.exists(p):
                try:
                    self.pads[i] = read_mono(p, self.app.project.sr)[0]
                except Exception:
                    self.pads[i] = None
            name = os.path.splitext(os.path.basename(p))[0][:28] if (p and self.pads[i] is not None) else "(vacío)"
            self.pad_btns[i].config(text=f"F{i + 1}\n{name}", bg="#00695c" if self.pads[i] is not None else "#263238")

    def assign(self, i):
        p = filedialog.askopenfilename(parent=self, title=f"Audio para el pad F{i + 1}",
                                       filetypes=[("Audio", AUDIO_TYPES), ("Todos", "*.*")])
        if not p:
            return
        self.pad_paths[i] = p
        save_settings({**load_settings(), "pads": self.pad_paths})
        self._load_pads()

    def fire(self, i):
        if self.pads[i] is None:
            self.assign(i)
            return
        if not self.app.open_audio(need_input=False):
            return
        try:
            self.app.audio.pad(self.pads[i])
            self.pad_btns[i].config(bg="#26a69a")
            self.after(200, lambda: self.pad_btns[i].config(bg="#00695c"))
        except Exception as ex:  # noqa: BLE001
            self.app.set_status(f"No pude sonar el pad: {ex}")

    # ------------------------------------------------------------ sesión
    def toggle_session(self):
        if self.session:
            self.stop_session()
            return
        if not self.app.open_audio() or not self.app.audio.has_input:
            messagebox.showerror(APP, "Necesito el micrófono encendido para la sesión en vivo.", parent=self)
            return
        folder = os.path.join(self.app.project.folder, "sesiones", time.strftime("%Y-%m-%d_%H%M%S"))
        try:
            self.session = self.app.audio.session_start(folder)
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, f"No pude iniciar la sesión: {ex}", parent=self)
            return
        self.session["folder"] = folder
        self.markers = []
        self.t0 = time.monotonic()
        self.air_btn.config(text="⏹  TERMINAR SESIÓN", bg="#424242")
        self.clock.config(fg="#ff1744")
        self.mk_lbl.config(text="Sin marcadores")

    def marker(self):
        if not self.session:
            return
        t = self.app.audio.session_seconds() or (time.monotonic() - self.t0)
        self.markers.append(t)
        self._write_markers()
        self.mk_lbl.config(text=f"{len(self.markers)} marcador(es) · último en {fmt_tc(t)}")

    def _write_markers(self):
        if not self.session:
            return
        try:
            with open(os.path.join(self.session["folder"], "marcadores.txt"), "w", encoding="utf-8") as f:
                for i, t in enumerate(self.markers, 1):
                    f.write(f"{i}\t{fmt_tc(t)}\t{t:.2f}\n")
        except OSError:
            pass

    def stop_session(self):
        if not self.session:
            return
        folder = self.session["folder"]
        try:
            res = self.app.audio.session_stop() or {}
        except Exception as ex:  # noqa: BLE001
            res = {}
            self.app.set_status(f"La sesión se cerró con un error: {ex}")
        self._write_markers()
        self.session = None
        self.air_btn.config(text="🔴  INICIAR SESIÓN / AL AIRE", bg="#b71c1c")
        self.clock.config(fg="#9e9e9e")
        secs = res.get("seconds", 0)
        self.app._touch()
        msg = f"Sesión guardada ({fmt_tc(secs)}) en:\n{folder}\n\n"
        if secs and secs < 20 * 60:
            if messagebox.askyesno(APP, msg + "¿Agregarla al proyecto como línea nueva para editarla?", parent=self):
                try:
                    audio, _ = read_mono(res["dry"], self.app.project.sr)
                    ln = self.app.project.add_line(self.app.line()["character"] if self.app.line() else "NARRADOR",
                                                   f"Sesión en vivo {time.strftime('%d/%m %H:%M')}")
                    self.app.project.add_take(ln, audio, label="Sesión (voz limpia)", src="podcast en vivo")
                    self.app.cur = self.app.project.lines.index(ln)
                    self.app._save_now()
                    self.app.refresh_all()
                except Exception as ex:  # noqa: BLE001
                    messagebox.showerror(APP, f"No pude importarla: {ex}", parent=self)
        elif messagebox.askyesno(APP, msg + "¿Abrir la carpeta?", parent=self):
            Studio._open_folder(folder)

    def toggle_clean(self):
        self.app.project.cleanup["enabled"] = bool(self.clean.get())
        self.app.cleanup_changed()

    def close(self):
        if self.session and not messagebox.askyesno(APP, "Hay una sesión al aire. ¿Terminarla y cerrar?", parent=self):
            return
        self.stop_session()
        for i in range(8):
            self.app.root.unbind(f"<F{i + 1}>")
        self.destroy()

    def _tick(self):
        if not self.winfo_exists():
            return
        if self.session:
            t = self.app.audio.session_seconds()
            if t is None:
                t = time.monotonic() - self.t0
            h, r = divmod(int(t), 3600)
            m, sec = divmod(r, 60)
            self.clock.config(text=f"{h:02d}:{m:02d}:{sec:02d}")
        self.after(200, self._tick)


# ====================================================================== app
class Studio:
    def __init__(self, root):
        self.root = root
        root.geometry("1420x940")
        root.configure(bg=COLOR_BG)
        self.project = self._startup_project()
        self.cur = 0
        self.rec_mode = "new"          # new | append | replace | punch
        self.rec_take = None
        self.punch = None
        self._saved_at = None
        self.audio = AudioClient()      # motor de audio en proceso separado
        self.recording = False
        self.rec_line = None
        self.rec_guide_start = None
        self.countdown_left = 0
        self.guide_audio = None
        self.undo = {}               # archivo de toma -> [(audio, start)]
        self.redo = {}
        self.clip = None             # portapapeles de audio
        self.wet_cache = {}
        self.view = (0, 0)
        self.sel = None
        self.cursor = 0
        self._drag = None
        self.view_audio = np.zeros(0, np.float32)
        self.ab_bypass = False
        self._restarting = False
        self._last_restart = 0.0
        self._last_autosave = time.monotonic()
        self._warned = set()

        self._build_menu()
        self._build_ui()
        if self.project.recovered:
            self.root.after(800, lambda: messagebox.showinfo(
                APP, "Revisé el proyecto al abrirlo:\n\n• " + "\n• ".join(self.project.recovered[:12]) +
                "\n\n(Se guardó con estos arreglos.)"))
            self._save_now()
        self._no_focus(root)
        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.refresh_all()
        self._tick()

    # ------------------------------------------------------------------ UI
    def _build_menu(self):
        m = tk.Menu(self.root)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label="Nuevo proyecto…", accelerator="Ctrl+N", command=self.new_project)
        f.add_command(label="Abrir proyecto…", accelerator="Ctrl+O", command=self.open_project)
        self.recent_menu = tk.Menu(f, tearoff=0, postcommand=self._fill_recent)
        f.add_cascade(label="Proyectos recientes", menu=self.recent_menu)
        f.add_command(label="Guardar", accelerator="Ctrl+S", command=self.save)
        f.add_command(label="Guardar como…", command=self.save_as)
        f.add_command(label="Renombrar proyecto…", command=self.rename_project)
        f.add_separator()
        f.add_command(label="Importar audio / clips…", accelerator="Ctrl+I", command=self.import_audio)
        f.add_command(label="Importar guion (.txt)…", command=self.import_script)
        f.add_command(label="Cargar pista guía (video/audio de referencia)…", command=self.load_guide)
        f.add_command(label="Quitar pista guía", command=self.clear_guide)
        f.add_separator()
        f.add_command(label="♻ Papelera de tomas (restaurar)…", command=self.open_trash)
        f.add_command(label="Abrir carpeta del proyecto", command=lambda: self._open_folder(self.project.folder))
        f.add_separator()
        f.add_command(label="Salir", command=self.quit)
        m.add_cascade(label="Archivo", menu=f)

        g = tk.Menu(m, tearoff=0)
        g.add_command(label="⏺ Grabar nueva toma", accelerator="R", command=lambda: self.toggle_record("new"))
        g.add_command(label="⏸ Pausa / continuar", accelerator="P", command=self.pause_record)
        g.add_command(label="⏹ Detener", accelerator="Esc", command=self.stop_all)
        g.add_separator()
        g.add_command(label="➕ Seguir grabando al final de la toma", accelerator="A", command=lambda: self.toggle_record("append"))
        g.add_command(label="↻ Regrabar (reemplazar la toma actual)", accelerator="Shift+R", command=lambda: self.toggle_record("replace"))
        g.add_command(label="✂ Punch-in (regrabar sólo la selección)", accelerator="J", command=lambda: self.toggle_record("punch"))
        g.add_command(label="⚡ Grabación rápida (línea nueva + grabar)", accelerator="Q", command=self.quick_record)
        g.add_separator()
        g.add_command(label="🎙 Modo podcast en vivo…", command=self.open_podcast)
        m.add_cascade(label="Grabar", menu=g)

        e = tk.Menu(m, tearoff=0)
        e.add_command(label="Línea actual (toma ★ con voz)…", command=self.export_line)
        e.add_command(label="Selección / toma visible…", command=self.export_selection)
        e.add_command(label="Todas las líneas (un archivo por línea)", command=self.export_stems)
        e.add_command(label="Diálogo / programa completo (todas seguidas)", command=self.export_dialogue)
        e.add_command(label="Alineado a la guía (doblaje, por timecode)", command=self.export_aligned)
        e.add_separator()
        self.fmt_var = tk.StringVar(value=self.project.export.get("fmt"))
        self.loud_var = tk.StringVar(value=self.project.export.get("loud"))
        fm = tk.Menu(e, tearoff=0)
        for k in EXPORT_FORMATS:
            fm.add_radiobutton(label=k, variable=self.fmt_var, value=k, command=self._export_opts)
        e.add_cascade(label="Formato", menu=fm)
        lm = tk.Menu(e, tearoff=0)
        for k in LOUDNESS_TARGETS:
            lm.add_radiobutton(label=k, variable=self.loud_var, value=k, command=self._export_opts)
        e.add_cascade(label="Volumen final (loudness)", menu=lm)
        e.add_command(label="Pausa entre líneas…", command=self.set_gap)
        m.add_cascade(label="Exportar", menu=e)

        v = tk.Menu(m, tearoff=0)
        v.add_command(label="Editar voz del personaje actual…", command=self.edit_voice)
        v.add_command(label="Gestionar personajes…", command=self.manage_characters)
        v.add_command(label="🧹 Limpieza de ruido y mejora de voz…", command=self.open_cleanup)
        m.add_cascade(label="Voces", menu=v)

        t = tk.Menu(m, tearoff=0)
        t.add_command(label="Procesar archivos por lotes…", command=lambda: BatchWindow(self))
        t.add_command(label="Medir volumen de la toma (LUFS)", command=self.measure_take)
        t.add_command(label="Refrescar dispositivos de audio", command=self.refresh_devices)
        t.add_command(label="Reiniciar motor de audio", command=self.restart_engine)
        t.add_command(label="Probar salida (tono de prueba)", command=self.test_tone)
        t.add_command(label="Abrir carpeta de VozLoca", command=lambda: self._open_folder(APP_DIR))
        self.open_last_var = tk.BooleanVar(value=load_settings().get("open_last", True))
        t.add_checkbutton(label="Abrir el último proyecto al iniciar", variable=self.open_last_var,
                          command=lambda: save_settings({**load_settings(), "open_last": self.open_last_var.get()}))
        m.add_cascade(label="Herramientas", menu=t)

        h = tk.Menu(m, tearoff=0)
        h.add_command(label="Atajos de teclado", command=lambda: messagebox.showinfo(APP, __doc__))
        h.add_command(label="Bluetooth y audio: consejos", command=self.bt_help)
        h.add_separator()
        h.add_command(label="Acerca de VozLoca Studio…", command=self.show_about)
        h.add_command(label="Información del sistema y audio", command=self.show_system_info)
        m.add_cascade(label="Ayuda", menu=h)
        self.root.config(menu=m)

    def _build_ui(self):
        # ━━━━ barra de estado inferior ━━━━
        self.status = tk.Label(self.root, text="", bg=COLOR_PANEL, fg=COLOR_TEXT_DIM,
                               anchor="w", padx=10, pady=4, relief="flat", bd=0)
        self.status.pack(fill="x", side="bottom")

        # ━━━━ contenedor principal con padding ━━━━
        main = ttk.Frame(self.root, style="Panel.TFrame")
        main.pack(fill="both", expand=True, padx=10, pady=10)

        # ━━━━ barra de audio (superior) ━━━━
        self._build_audio_bar(main)
        main.bind_all("<Configure>", lambda e: None)  # placeholder no-op

        # ━━━━ área central (paned: guion | edición) ━━━━
        pw = ttk.PanedWindow(main, orient="horizontal")
        pw.pack(fill="both", expand=True, pady=(8, 0))

        # ---- panel izquierdo: guion ----
        left = ttk.Frame(pw, style="Surface.TFrame")
        pw.add(left, weight=2)

        hdr = ttk.Frame(left, style="Surface.TFrame")
        hdr.pack(fill="x", padx=10, pady=(10, 6))
        ttk.Label(hdr, text="GUION", style="Title.TLabel").pack(side="left")
        ttk.Button(hdr, text="+ Línea", command=self.add_line).pack(side="right", padx=2)
        ttk.Button(hdr, text="Importar…", command=self.import_script).pack(side="right", padx=2)

        cols = ("n", "who", "text", "tc", "takes")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse",
                                 style="Treeview")
        for c, t, w in zip(cols, ("#", "Personaje", "Texto", "TC guía", "Tomas"),
                           (36, 100, 260, 80, 50)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, stretch=(c == "text"), anchor="w" if c == "text" else "center")
        self.tree.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.tree.bind("<<TreeviewSelect>>", self._tree_select)
        self.tree.bind("<Double-1>", lambda e: self.edit_line())

        lb = ttk.Frame(left, style="Surface.TFrame")
        lb.pack(fill="x", padx=10, pady=(0, 10))
        for txt, cmd in (("Editar", self.edit_line), ("Borrar", self.del_line),
                         ("▲", lambda: self.move_line(-1)), ("▼", lambda: self.move_line(1))):
            ttk.Button(lb, text=txt, command=cmd, width=10).pack(side="left", padx=2)

        # ---- panel derecho: estación de grabación / edición ----
        right = ttk.Frame(pw, style="Surface.TFrame")
        pw.add(right, weight=3)

        # cabecera: personaje + voz
        head = ttk.Frame(right, style="Surface.TFrame")
        head.pack(fill="x", padx=12, pady=(10, 4))
        self.who_lbl = ttk.Label(head, text="", style="Title.TLabel")
        self.who_lbl.pack(side="left")
        ttk.Label(head, text="   Voz:", style="Muted.TLabel").pack(side="left", padx=(8, 2))
        self.preset_cb = ttk.Combobox(head, state="readonly", width=44, height=30)
        self.preset_cb.pack(side="left", padx=4)
        self.preset_cb.bind("<<ComboboxSelected>>", self._combo_pick)
        self.refresh_preset_combo()
        ttk.Button(head, text="🎛 Editar voz…", command=self.edit_voice).pack(side="left", padx=6)
        self.voice_lbl = ttk.Label(head, text="", style="Muted.TLabel")
        self.voice_lbl.pack(side="left", padx=4)

        # prompter de texto
        self.prompter = tk.Label(right, text="", font=FONTO_BIG, wraplength=760, justify="left",
                                 bg=COLOR_SURFACE, fg=COLOR_TEXT, anchor="w", padx=14, pady=10,
                                 highlightbackground=COLOR_BORDER, highlightthickness=1)
        self.prompter.pack(fill="x", padx=12, pady=(0, 6))

        # opciones de grabación
        rec = ttk.Frame(right, style="Surface.TFrame")
        rec.pack(fill="x", padx=12, pady=(0, 6))
        ttk.Label(rec, text="Cuenta atrás:", style="Muted.TLabel").pack(side="left")
        self.cd_var = tk.IntVar(value=2)
        ttk.Spinbox(rec, from_=0, to=10, width=3, textvariable=self.cd_var).pack(side="left", padx=(2, 10))
        self.guide_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(rec, text="Sonar guía", variable=self.guide_var,
                        style="TCheckbutton").pack(side="left", padx=6)
        self.trim_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(rec, text="Auto-recortar silencios", variable=self.trim_var,
                        style="TCheckbutton").pack(side="left", padx=6)
        self.adv_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(rec, text="Avanzar línea al parar", variable=self.adv_var,
                        style="TCheckbutton").pack(side="left", padx=6)

        # lista de tomas
        tk_ = ttk.LabelFrame(right, text="Tomas de esta línea", style="TLabelframe")
        tk_.pack(fill="x", padx=12, pady=(0, 6))
        self.takes_lb = tk.Listbox(tk_, height=5, exportselection=False, font=FONTO_UI,
                                   bg=COLOR_INPUT, fg=COLOR_TEXT, selectbackground=COLOR_ACCENT,
                                   selectforeground=COLOR_TEXT, borderwidth=0, highlightthickness=0,
                                   activestyle="none")
        self.takes_lb.pack(side="left", fill="x", expand=True, padx=6, pady=6)
        self.takes_lb.bind("<<ListboxSelect>>", self._take_select)
        self.takes_lb.bind("<Double-1>", lambda e: self.label_take())
        tb = ttk.Frame(tk_, style="Surface.TFrame")
        tb.pack(side="left", padx=6, pady=6)
        for i, (txt, cmd) in enumerate((("★ Usar para exportar", self.mark_take),
                                        ("✎ Etiquetar", self.label_take),
                                        ("📂 Importar audio…", self.import_audio),
                                        ("⧉ Duplicar", self.dup_take),
                                        ("🗑 Borrar", self.del_take),
                                        ("♻ Papelera", self.open_trash))):
            ttk.Button(tb, text=txt, command=cmd, width=16).grid(row=i // 2, column=i % 2,
                                                                  sticky="we", padx=1, pady=1)
        self.fx_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(tb, text="Aplicar voz y limpieza", variable=self.fx_var,
                        style="TCheckbutton", command=self._fx_toggle).grid(row=3, column=0,
                                                                            columnspan=2, sticky="w")

        # vista húmeda / etiquetas
        vw = ttk.Frame(right, style="Surface.TFrame")
        vw.pack(fill="x", padx=12, pady=(0, 6))
        self.wet_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(vw, text="Ver / oír con voz y limpieza", variable=self.wet_var,
                        style="TCheckbutton", command=self.refresh_wave).pack(side="left")
        self.sel_lbl = ttk.Label(vw, text="", style="Muted.TLabel")
        self.sel_lbl.pack(side="left", padx=12)
        self.info_lbl = ttk.Label(vw, text="", style="Muted.TLabel")
        self.info_lbl.pack(side="right")

        # forma de onda
        self.wave = tk.Canvas(right, height=200, bg="#0e1118", highlightthickness=0,
                              highlightbackground=COLOR_BORDER)
        self.wave.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self.wave.bind("<Configure>", lambda e: self.draw_wave())
        self.wave.bind("<Button-1>", self._wave_down)
        self.wave.bind("<Shift-Button-1>", self._wave_extend)
        self.wave.bind("<B1-Motion>", self._wave_drag)
        self.wave.bind("<ButtonRelease-1>", self._wave_up)
        self.wave.bind("<Double-Button-1>", lambda e: self.select_all())
        self.wave.bind("<MouseWheel>", self._wave_wheel)
        self.wave.bind("<Button-4>", lambda e: self._zoom(0.8, e.x))
        self.wave.bind("<Button-5>", lambda e: self._zoom(1.25, e.x))

        # botones de edición / procesar / ver
        self._build_edit_toolbar(right)

        # barra de transporte grande (estudio)
        self._build_transport()


    # ------------------------------------------------------------------ acerca de / sistema
    def show_about(self):
        import platform
        messagebox.showinfo(
            APP,
            f"VozLoca Studio 2.0.0\n\n"
            f"Estudio de voz en off, doblaje, podcast y postproducción\n"
            f"con voces transformadas en tiempo real.\n\n"
            f"Sistema: {platform.system()} {platform.release()}\n"
            f"Python: {platform.python_version()}\n\n"
            f"Motor de audio en proceso separado (sin congelados de la interfaz).\n"
            f"Procesamiento vectorizado con NumPy / SciPy.\n\n"
            f"© 2026 VozLoca Studio",
            parent=self.root)

    def show_system_info(self):
        import platform
        lines = [
            f"Sistema: {platform.system()} {platform.release()} ({platform.machine()})",
            f"Python: {platform.python_version()}",
            f"Procesador: {platform.processor() or '(no detectado)'}",
        ]
        try:
            import sounddevice as sd
            devs = sd.query_devices()
            lines.append("")
            lines.append(f"Dispositivos de audio: {len(devs)}")
            for i, d in enumerate(devs[:12]):
                kinds = []
                if d["max_input_channels"] > 0:
                    kinds.append("ENTRADA")
                if d["max_output_channels"] > 0:
                    kinds.append("SALIDA")
                lines.append(f"  [{i}] {d['name'][:40]} ({', '.join(kinds)})")
        except Exception as ex:
            lines.append(f"\nAudio: error al listar dispositivos ({ex})")
        messagebox.showinfo(APP, "\n".join(lines), parent=self.root)

    def _build_audio_bar(self, parent):
        """Barra de control de audio (dispositivos, latencia, medidor, salud)."""
        bar = ttk.LabelFrame(parent, text="Audio", style="TLabelframe")
        bar.pack(fill="x", pady=(0, 8))

        # fila 1: tipo, mic, salida, refrescar
        r1 = ttk.Frame(bar, style="Surface.TFrame")
        r1.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(r1, text="Tipo:", style="Muted.TLabel").pack(side="left")
        self.api_cb = ttk.Combobox(r1, values=aio.API_FILTERS, state="readonly", width=24)
        self.api_cb.current(0)
        self.api_cb.pack(side="left", padx=(4, 10))
        self.api_cb.bind("<<ComboboxSelected>>", lambda e: self._fill_devices())
        ttk.Label(r1, text="Mic:", style="Muted.TLabel").pack(side="left")
        self.in_cb = ttk.Combobox(r1, state="readonly", width=34)
        self.in_cb.pack(side="left", padx=(4, 10))
        ttk.Label(r1, text="Salida:", style="Muted.TLabel").pack(side="left")
        self.out_cb = ttk.Combobox(r1, state="readonly", width=34)
        self.out_cb.pack(side="left", padx=(4, 10))
        self.out_cb.bind("<<ComboboxSelected>>", lambda e: self._out_changed())
        ttk.Button(r1, text="🔄 Refrescar", command=self.refresh_devices).pack(side="left", padx=6)

        # fila 2: latencia, encender, monitor, medidor, salud, limpieza
        r2 = ttk.Frame(bar, style="Surface.TFrame")
        r2.pack(fill="x", padx=8, pady=(2, 6))
        ttk.Label(r2, text="Latencia:", style="Muted.TLabel").pack(side="left")
        self.lat_cb = ttk.Combobox(r2, values=list(aio.LATENCY_MODES), state="readonly", width=22)
        self.lat_cb.current(0)
        self.lat_cb.pack(side="left", padx=(4, 12))
        self.power_btn = ttk.Button(r2, text="▶ Encender audio", command=self.toggle_audio)
        self.power_btn.pack(side="left")
        self.mon_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(r2, text="Monitor en vivo", variable=self.mon_var,
                        style="TCheckbutton",
                        command=lambda: self.audio.set_monitor(self.mon_var.get())).pack(side="left", padx=8)
        self.meter = tk.Canvas(r2, width=170, height=12, bg=COLOR_INPUT, highlightthickness=0)
        self.meter.pack(side="left", padx=10)
        self.health_lbl = tk.Label(r2, text="● apagado", bg=COLOR_SURFACE, fg=COLOR_TEXT_DIM,
                                   font=("Segoe UI", 9))
        self.health_lbl.pack(side="left", padx=6)
        self.clean_btn = tk.Button(r2, text="🧹 Limpieza: OFF", command=self.open_cleanup,
                                   bg=COLOR_SURFACE, fg=COLOR_TEXT_DIM, activebackground=COLOR_BORDER,
                                   activeforeground=COLOR_TEXT, relief="flat", bd=0,
                                   font=("Segoe UI", 9), padx=6)
        self.clean_btn.pack(side="left", padx=8)

        self._fill_devices()

    def _build_edit_toolbar(self, parent):
        """Barra de botones de edición, procesamiento y vista debajo de la forma de onda."""
        cont = ttk.Frame(parent, style="Surface.TFrame")
        cont.pack(fill="x", padx=12, pady=(0, 10))

        # fila: selección
        r1 = ttk.Frame(cont, style="Surface.TFrame")
        r1.pack(fill="x", pady=(0, 3))
        ttk.Label(r1, text="Selección:", style="Muted.TLabel").pack(side="left")
        for txt, cmd in (("✂ Cortar", self.cut), ("Copiar", self.copy), ("Pegar", self.paste),
                         ("Borrar", lambda: self.edit(ed.delete, True)),
                         ("Recortar", lambda: self.edit(ed.trim_to, True)),
                         ("Silenciar", lambda: self.edit(ed.silence, True)),
                         ("Insertar silencio…", self.insert_silence),
                         ("Invertir", lambda: self.edit(ed.reverse, True)),
                         ("Todo", self.select_all)):
            ttk.Button(r1, text=txt, command=cmd).pack(side="left", padx=1)

        # fila: procesar
        r2 = ttk.Frame(cont, style="Surface.TFrame")
        r2.pack(fill="x", pady=(0, 3))
        ttk.Label(r2, text="Procesar:", style="Muted.TLabel").pack(side="left")
        for txt, cmd in (("Fade in", lambda: self.edit(ed.fade_in, True)),
                         ("Fade out", lambda: self.edit(ed.fade_out, True)),
                         ("Ganancia…", self.gain_dialog),
                         ("Normalizar", lambda: self.edit(ed.normalize, False)),
                         ("Auto-recortar", lambda: self.edit(lambda x, a, b: ed.auto_trim(x, self.project.sr), False)),
                         ("🧹 Limpiar toma", self.bake_cleanup),
                         ("⭳ Fijar voz", self.bounce_take)):
            ttk.Button(r2, text=txt, command=cmd).pack(side="left", padx=1)

        # fila: deshacer / rehacer / zoom / exportar
        r3 = ttk.Frame(cont, style="Surface.TFrame")
        r3.pack(fill="x", pady=(0, 3))
        ttk.Label(r3, text="Ver:", style="Muted.TLabel").pack(side="left")
        for txt, cmd in (("↶ Deshacer", self.undo_edit), ("↷ Rehacer", self.redo_edit),
                         ("Zoom a selección", self.zoom_sel), ("Zoom total", self.zoom_all),
                         ("💾 Exportar selección…", self.export_selection)):
            ttk.Button(r3, text=txt, command=cmd).pack(side="left", padx=1)

        ttk.Label(parent, text="Arrastra = seleccionar · clic = cursor · Shift+clic = extender · doble clic = todo · "
                               "sin selección, Ganancia y Normalizar actúan sobre toda la toma",
                  style="Small.Muted.TLabel").pack(side="bottom", padx=12, pady=(0, 4), anchor="w")

    def _build_transport(self):
        """Barra de grabación grande, estilo estudio."""
        bar = tk.Frame(self.root, bg="#1d1f24", padx=6, pady=6)
        bar.pack(fill="x", padx=8)
        f = ("Segoe UI", 11, "bold")

        def btn(parent, text, cmd, bg, fg="white", w=11):
            b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=bg, font=f,
                          relief="flat", width=w, height=2, cursor="hand2", bd=0)
            b.pack(side="left", padx=3)
            return b
        g1 = tk.Frame(bar, bg="#1d1f24")
        g1.pack(side="left")
        self.rec_btn = btn(g1, "⏺ GRABAR\nnueva toma (R)", lambda: self.toggle_record("new"), "#c62828", w=13)
        self.pause_btn = btn(g1, "⏸ PAUSA\n(P)", self.pause_record, "#5d4037", w=9)
        self.stop_btn = btn(g1, "⏹ DETENER\n(Esc)", self.stop_all, "#424242", w=9)
        self.play_btn = btn(g1, "▶ REPRODUCIR\n(Espacio)", self.play_toggle, "#2e7d32", w=12)
        btn(g1, "⏮\nInicio", self.go_start, "#37474f", w=6)
        self.loop_var = tk.BooleanVar(value=False)
        self.loop_btn = btn(g1, "🔁 Bucle\n(L)", self.toggle_loop, "#37474f", w=7)
        tk.Frame(bar, bg="#444", width=2).pack(side="left", fill="y", padx=8)
        g2 = tk.Frame(bar, bg="#1d1f24")
        g2.pack(side="left")
        btn(g2, "➕ SEGUIR\ngrabando (A)", lambda: self.toggle_record("append"), "#ad1457", w=11)
        btn(g2, "↻ REGRABAR\ntoma (Shift+R)", lambda: self.toggle_record("replace"), "#6a1b9a", w=12)
        btn(g2, "✂ PUNCH-IN\nselección (J)", lambda: self.toggle_record("punch"), "#4527a0", w=12)
        btn(g2, "⚡ RÁPIDA\nlínea+grabar (Q)", self.quick_record, "#00695c", w=13)
        btn(g2, "🎙 PODCAST\nen vivo", self.open_podcast, "#e65100", w=10)
        disp = tk.Frame(bar, bg="#000", padx=10, pady=2)
        disp.pack(side="right", padx=4)
        self.time_lbl = tk.Label(disp, text="0:00.00", font=("Consolas", 24, "bold"), fg="#4fc3f7", bg="#000")
        self.time_lbl.pack()
        self.mode_lbl = tk.Label(disp, text="LISTO", font=("Segoe UI", 9, "bold"), fg="#9e9e9e", bg="#000")
        self.mode_lbl.pack()
        self.saved_lbl = tk.Label(bar, text="", font=("Segoe UI", 9), fg="#81c784", bg="#1d1f24")
        self.saved_lbl.pack(side="right", padx=6)

    def _no_focus(self, w):
        for ch in w.winfo_children():
            if ch.winfo_class() in ("Button", "TButton", "TCheckbutton", "TRadiobutton"):
                ch.configure(takefocus=0)
            self._no_focus(ch)

    def _bind_keys(self):
        r = self.root
        k = self._key
        for i, name in enumerate(FAVORITES[:9]):
            r.bind(str(i + 1), lambda e, n=name: self.quick_preset(n))
        r.bind("<r>", lambda e: k(lambda: self.toggle_record("new")))
        r.bind("<R>", lambda e: k(lambda: self.toggle_record("replace")))       # Shift+R
        for key, fn in (("p", self.pause_record), ("a", lambda: self.toggle_record("append")),
                        ("j", lambda: self.toggle_record("punch")), ("q", self.quick_record), ("l", self.toggle_loop)):
            r.bind(f"<{key}>", lambda e, fn=fn: k(fn))
            r.bind(f"<{key.upper()}>", lambda e, fn=fn: k(fn))
        r.bind("<Escape>", lambda e: self.stop_all())
        r.bind("<Home>", lambda e: k(self.go_start))
        r.bind("<space>", lambda e: (k(self.play_toggle), "break")[1])
        r.bind("<Control-z>", lambda e: self.undo_edit())
        r.bind("<Control-y>", lambda e: self.redo_edit())
        r.bind("<Control-x>", lambda e: self.cut())
        r.bind("<Control-c>", lambda e: self.copy())
        r.bind("<Control-v>", lambda e: self.paste())
        r.bind("<Control-a>", lambda e: (self.select_all(), "break")[1])
        r.bind("<Control-s>", lambda e: self.save())
        r.bind("<Control-o>", lambda e: self.open_project())
        r.bind("<Control-n>", lambda e: self.new_project())
        r.bind("<Control-i>", lambda e: self.import_audio())
        r.bind("<Delete>", lambda e: self.edit(ed.delete, True))

    def go_start(self):
        self.cursor = 0
        self.sel = None
        self.view = (0, len(self.view_audio))
        self.draw_wave()
        self._sel_label()

    def toggle_loop(self):
        self.loop_var.set(not self.loop_var.get())
        self.loop_btn.config(bg="#0277bd" if self.loop_var.get() else "#37474f")
        self.set_status("Bucle " + ("activado: la reproducción se repite" if self.loop_var.get() else "desactivado"))

    def open_podcast(self):
        if getattr(self, "_pod", None) is not None and self._pod.winfo_exists():
            self._pod.lift()
            return
        self._pod = PodcastWindow(self)

    def _typing(self):
        w = self.root.focus_get()
        return w is not None and w.__class__.__name__ in ("Entry", "Spinbox", "Text")

    def _key(self, fn):
        if not self._typing():
            fn()

    # ------------------------------------------------------------------ estado actual
    def line(self):
        if 0 <= self.cur < len(self.project.lines):
            return self.project.lines[self.cur]
        return None

    def take(self):
        ln = self.line()
        return self.project.selected_take(ln) if ln else None

    def voice(self):
        ln = self.line()
        return self.project.characters.get(ln["character"], DEFAULTS) if ln else DEFAULTS

    # ------------------------------------------------------------------ refresco
    def refresh_all(self):
        self.refresh_tree()
        self.refresh_line()
        self._title()
        self._clean_label()

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i, ln in enumerate(self.project.lines):
            mark = f"{len(ln['takes'])}" + (" ★" if ln["takes"] else "")
            self.tree.insert("", "end", iid=str(i), values=(i + 1, ln["character"], ln["text"], fmt_tc(ln.get("tc")), mark))
        if self.project.lines:
            self.cur = min(self.cur, len(self.project.lines) - 1)
            self.tree.selection_set(str(self.cur))
            self.tree.see(str(self.cur))

    def refresh_line(self):
        ln = self.line()
        if not ln:
            self.who_lbl.config(text="(sin líneas)")
            self.prompter.config(text="")
            self.takes_lb.delete(0, "end")
            self.refresh_wave()
            return
        self.who_lbl.config(text=ln["character"])
        self.voice_lbl.config(text=self._voice_desc(self.voice()))
        self.preset_cb.set(self.voice().get("_preset", "") or "(personalizada)")
        self.prompter.config(text=ln["text"])
        self.refresh_line_takes()
        self._push_voice()
        self.refresh_wave(reset_view=True)

    def refresh_line_takes(self):
        ln = self.line()
        if not ln:
            return
        sel = ln["sel"]
        self.takes_lb.delete(0, "end")
        for i, t in enumerate(ln["takes"]):
            stars = "★" * int(t.get("rating", 0)) if t.get("rating") else ""
            tags = []
            if not t.get("fx", True):
                tags.append("voz fijada")
            if t.get("missing"):
                tags.append("⚠ FALTA ARCHIVO")
            if t.get("note"):
                tags.append("📝 " + t["note"][:30])
            mark = "▶ " if i == sel else "   "
            self.takes_lb.insert("end", f"{mark}{t.get('label', 'Toma ' + str(t['n']))}  {stars}   ·  {t.get('dur', 0):.1f}s  ·  "
                                        f"{t['date'][5:10]} {t['date'][11:16]}" + ("  ·  " + " · ".join(tags) if tags else ""))
            if i == sel:
                self.takes_lb.itemconfig(i, fg="#1565c0")
        if sel >= 0:
            self.takes_lb.selection_set(sel)
        take = self.take()
        self.fx_var.set(take.get("fx", True) if take else True)

    @staticmethod
    def _voice_desc(p):
        bits = []
        if p.get("pitch_mix", 0) > 0 and p.get("pitch"):
            bits.append(f"tono {p['pitch']:+.1f}")
        if p.get("pitch_mix", 0) > 0 and p.get("formant"):
            bits.append(f"formantes {p['formant']:+.1f}")
        if p.get("band_lo", 20) > 30 or p.get("band_hi", 20000) < 18000:
            bits.append(f"banda {p.get('band_lo', 20):.0f}-{p.get('band_hi', 20000):.0f} Hz")
        if p.get("reverb", 0) > 0:
            bits.append("reverb")
        if p.get("robot", 0) > 0:
            bits.append("robot")
        if p.get("comb_mix", 0) > 0:
            bits.append(f"delay {p['comb_ms']:.0f}ms")
        if p.get("chorus", 0) > 0:
            bits.append("chorus")
        if p.get("drive", 1) > 1:
            bits.append("drive")
        if p.get("noise", 0) > 0 or p.get("crackle", 0) > 0:
            bits.append("estática")
        return ", ".join(bits) if bits else "natural"

    def _title(self):
        self.root.title(f"{APP} — {self.project.name}{' *' if self.project.dirty else ''}")

    def set_status(self, s):
        self.status.config(text=s)

    def _clean_label(self):
        on = self.project.cleanup.get("enabled")
        self.clean_btn.config(text="🧹 Limpieza: ON" if on else "🧹 Limpieza: OFF",
                              bg="#2e7d32" if on else self.root.cget("bg"), fg="white" if on else "black")

    # ------------------------------------------------------------------ forma de onda
    def _cleanup_now(self):
        c = dict(self.project.cleanup)
        if self.ab_bypass:
            c["enabled"] = False
        return c

    def _wet_key(self, take):
        return (take["file"], take.get("v"), take.get("fx", True), json.dumps(self.voice(), sort_keys=True),
                json.dumps(self._cleanup_now(), sort_keys=True))

    def refresh_wave(self, reset_view=False):
        take = self.take()
        if take is None:
            self.view_audio = np.zeros(0, np.float32)
        else:
            dry = self.project.take_audio(take)
            if self.wet_var.get() and take.get("fx", True):
                k = self._wet_key(take)
                if k not in self.wet_cache:
                    if len(self.wet_cache) > 20:
                        self.wet_cache.clear()
                    self.wet_cache[k] = render(dry, self.project.sr, self.voice(), cleanup=self._cleanup_now(),
                                               profile=self.project.noise_profile())
                self.view_audio = self.wet_cache[k]
            else:
                self.view_audio = dry
        n = len(self.view_audio)
        if reset_view or self.view[1] > n or self.view[1] <= self.view[0]:
            self.view = (0, n)
            self.sel = None
            self.cursor = 0
        self.draw_wave()
        if take is not None:
            dur = len(self.project.take_audio(take)) / self.project.sr
            st = take.get("start")
            self.info_lbl.config(text=f"{fmt_s(dur)}  ·  pico {ed.peak_db(self.view_audio):.1f} dBFS"
                                      + (f"  ·  inicia en guía {fmt_tc(st)}" if st is not None else ""))
        else:
            self.info_lbl.config(text="")
        self._sel_label()

    def _sel_label(self):
        sr = self.project.sr
        if self.sel:
            a, b = self.sel
            self.sel_lbl.config(text=f"Sel {fmt_s(a / sr)} – {fmt_s(b / sr)}  ({(b - a) / sr:.2f} s)")
        else:
            self.sel_lbl.config(text=f"Cursor {fmt_s(self.cursor / sr)}" + ("  ·  portapapeles: "
                                f"{len(self.clip) / sr:.2f}s" if self.clip is not None else ""))

    def _px2s(self, px):
        w = max(1, self.wave.winfo_width())
        v0, v1 = self.view
        return int(np.clip(v0 + px / w * (v1 - v0), 0, len(self.view_audio)))

    def _s2px(self, s):
        w = max(1, self.wave.winfo_width())
        v0, v1 = self.view
        return (s - v0) / max(1, v1 - v0) * w

    def draw_wave(self):
        c = self.wave
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        x = self.view_audio
        sr = self.project.sr
        if self.recording:
            c.create_text(W / 2, H / 2, text="● GRABANDO…", fill="#f55", font=("Segoe UI", 22, "bold"), tags="cd")
            return
        if len(x) == 0:
            c.create_text(W / 2, H / 2, text="Sin toma — pulsa R para grabar o 📂 para importar audio",
                          fill="#888", font=("Segoe UI", 14))
            return
        v0, v1 = self.view
        mid = H / 2
        if self.sel:
            a, b = sorted(self.sel)
            c.create_rectangle(self._s2px(a), 0, self._s2px(b), H, fill="#1f3b5c", width=0)
        seg = x[v0:v1]
        if len(seg) > W * 2:
            idx = np.unique(np.linspace(0, len(seg), W, endpoint=False).astype(int))
            mx = np.maximum.reduceat(seg, idx)
            mn = np.minimum.reduceat(seg, idx)
            for px, (hi, lo) in enumerate(zip(mx, mn)):
                c.create_line(px, mid - hi * mid * 0.95, px, mid - lo * mid * 0.95 + 1, fill="#4fc3f7")
        elif len(seg) > 1:
            pts = []
            for i, val in enumerate(seg):
                pts += [i / (len(seg) - 1) * W, mid - val * mid * 0.95]
            c.create_line(*pts, fill="#4fc3f7")
        c.create_line(0, mid, W, mid, fill="#30363d")
        span = (v1 - v0) / sr
        step = next((s for s in (0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 300) if span / s < 12), 600)
        t = np.ceil(v0 / sr / step) * step
        while t * sr < v1:
            px = self._s2px(t * sr)
            c.create_line(px, H - 10, px, H, fill="#555")
            c.create_text(px + 2, H - 12, text=fmt_s(t), fill="#888", anchor="sw", font=("Segoe UI", 8))
            t += step
        cx = self._s2px(self.cursor)
        c.create_line(cx, 0, cx, H, fill="#ffd54f", dash=(3, 2))
        c.create_line(0, 0, 0, 0, fill="#ff5252", width=2, tags="playhead")

    def _wave_down(self, e):
        self._drag = self._px2s(e.x)

    def _wave_extend(self, e):
        s = self._px2s(e.x)
        anchor = self.sel[0] if self.sel else self.cursor
        self.sel = tuple(sorted((anchor, s)))
        self._drag = None
        self.draw_wave()
        self._sel_label()
        return "break"

    def _wave_drag(self, e):
        if self._drag is not None:
            self.sel = (self._drag, self._px2s(e.x))
            self.draw_wave()

    def _wave_up(self, e):
        if self._drag is None:
            return
        s = self._px2s(e.x)
        if abs(self._s2px(s) - self._s2px(self._drag)) < 3:
            self.sel = None
            self.cursor = s
        else:
            self.sel = tuple(sorted((self._drag, s)))
            self.cursor = self.sel[0]
        self._drag = None
        self.draw_wave()
        self._sel_label()

    def _wave_wheel(self, e):
        if e.state & 0x0001:
            v0, v1 = self.view
            d = int((v1 - v0) * 0.15) * (-1 if e.delta > 0 else 1)
            n = len(self.view_audio)
            d = max(-v0, min(n - v1, d))
            self.view = (v0 + d, v1 + d)
            self.draw_wave()
        else:
            self._zoom(0.8 if e.delta > 0 else 1.25, e.x)

    def _zoom(self, f, px):
        n = len(self.view_audio)
        if n == 0:
            return
        center = self._px2s(px)
        v0, v1 = self.view
        span = int(np.clip((v1 - v0) * f, 200, n))
        a = int(np.clip(center - (center - v0) * span / max(1, v1 - v0), 0, n - span))
        self.view = (a, a + span)
        self.draw_wave()

    def zoom_all(self):
        self.view = (0, len(self.view_audio))
        self.draw_wave()

    def zoom_sel(self):
        if self.sel and self.sel[1] - self.sel[0] > 50:
            pad = (self.sel[1] - self.sel[0]) // 20
            self.view = (max(0, self.sel[0] - pad), min(len(self.view_audio), self.sel[1] + pad))
            self.draw_wave()

    def select_all(self):
        if len(self.view_audio):
            self.sel = (0, len(self.project.take_audio(self.take())) if self.take() else len(self.view_audio))
            self.draw_wave()
            self._sel_label()

    # ------------------------------------------------------------------ edición
    def _apply(self, take, y, lead=0, label=""):
        x = self.project.take_audio(take)
        stack = self.undo.setdefault(take["file"], [])
        stack.append((x.copy(), take.get("start")))
        del stack[:-40]
        self.redo[take["file"]] = []
        if lead and take.get("start") is not None:
            take["start"] = round(take["start"] + lead / self.project.sr, 4)
        self.project.write_take(take, y)
        self._save_now()
        self.refresh_wave()
        self.refresh_line_takes()
        if label:
            self.set_status(label)

    def edit(self, fn, needs_sel):
        take = self.take()
        if take is None or self.recording or self._typing():
            return
        x = self.project.take_audio(take)
        if needs_sel and not self.sel:
            self.set_status("Primero selecciona una zona arrastrando sobre la forma de onda.")
            return
        a, b = self.sel if self.sel else (0, len(x))
        a, b = min(a, len(x)), min(b, len(x))
        if needs_sel and b <= a:
            return
        y, lead = fn(x, a, b)
        if len(y) == 0:
            self.set_status("La edición dejaría la toma vacía; cancelada.")
            return
        self.sel = None
        self._apply(take, y, lead)

    def cut(self):
        if self._typing() or not self.sel or not self.take():
            return
        x = self.project.take_audio(self.take())
        a, b = self.sel
        self.clip = x[a:min(b, len(x))].copy()
        self.cursor = a
        self.edit(ed.delete, True)
        self.set_status(f"Cortado {len(self.clip) / self.project.sr:.2f} s al portapapeles.")

    def copy(self):
        if self._typing() or not self.sel or not self.take():
            return
        x = self.project.take_audio(self.take())
        a, b = self.sel
        self.clip = x[a:min(b, len(x))].copy()
        self._sel_label()
        self.set_status(f"Copiado {len(self.clip) / self.project.sr:.2f} s.")

    def paste(self):
        take = self.take()
        if self._typing() or self.clip is None or take is None:
            return
        x = self.project.take_audio(take)
        pos = min(self.cursor, len(x))
        y, _ = ed.insert(x, pos, self.clip)
        self.sel = (pos, pos + len(self.clip))
        self._apply(take, y, 0, f"Pegado {len(self.clip) / self.project.sr:.2f} s en {fmt_s(pos / self.project.sr)}.")
        self.sel = (pos, pos + len(self.clip))
        self.draw_wave()

    def insert_silence(self):
        take = self.take()
        if take is None:
            return
        sec = ask_number(self.root, "Insertar silencio", "Segundos de silencio en el cursor:", 0.5, 0.01, 30, 0.1)
        if sec:
            x = self.project.take_audio(take)
            pos = min(self.cursor, len(x))
            y, _ = ed.insert(x, pos, np.zeros(int(sec * self.project.sr), np.float32))
            self._apply(take, y, 0, f"Insertado {sec:.2f} s de silencio.")

    def gain_dialog(self):
        if self.take() is None:
            return
        db = ask_number(self.root, "Ganancia", "Ganancia en dB (negativo = más bajo):", 3.0, -30, 30, 0.5)
        if db:
            self.edit(lambda x, a, b: ed.gain(x, a, b, db), False)

    def undo_edit(self):
        take = self.take()
        if take is None or self._typing():
            return
        stack = self.undo.get(take["file"])
        if not stack:
            self.set_status("Nada que deshacer en esta toma.")
            return
        audio, start = stack.pop()
        self.redo.setdefault(take["file"], []).append((self.project.take_audio(take).copy(), take.get("start")))
        take["start"] = start
        self.project.write_take(take, audio)
        self._save_now()
        self.refresh_wave()
        self.refresh_line_takes()
        self.set_status("Deshecho.")

    def redo_edit(self):
        take = self.take()
        if take is None or self._typing():
            return
        stack = self.redo.get(take["file"])
        if not stack:
            self.set_status("Nada que rehacer.")
            return
        audio, start = stack.pop()
        self.undo.setdefault(take["file"], []).append((self.project.take_audio(take).copy(), take.get("start")))
        take["start"] = start
        self.project.write_take(take, audio)
        self._save_now()
        self.refresh_wave()
        self.refresh_line_takes()
        self.set_status("Rehecho.")

    def bake_cleanup(self):
        """Aplica la limpieza de forma permanente a la toma (con deshacer)."""
        take = self.take()
        if take is None:
            return
        c = dict(self.project.cleanup)
        c["enabled"] = True
        dry = self.project.take_audio(take)
        y = render(dry, self.project.sr, DEFAULTS, cleanup=c, profile=self.project.noise_profile(), voice=False)
        y = np.clip(y[:len(dry)], -1, 1).astype(np.float32)
        self._apply(take, y, 0, "Limpieza aplicada a la toma (Ctrl+Z para deshacer). "
                                "Tip: desactiva la limpieza global para no aplicarla dos veces.")

    def bounce_take(self):
        """Crea una toma nueva con la voz y limpieza ya aplicadas (para encadenar efectos o mandarla así)."""
        ln, take = self.line(), self.take()
        if take is None:
            return
        y = self.project.render_take(ln, take, normalize=False)
        voz = self.voice().get("_preset", "voz")
        new = self.project.add_take(ln, np.clip(y, -1, 1), start=take.get("start"),
                                    label=f"{take['label']} + {voz}"[:60], src=f"de {take['label']} con {voz}")
        new["fx"] = False
        self._save_now()
        self.refresh_all()
        self.set_status(f"«{new['label']}» creada con la voz fijada. Puedes aplicarle OTRA voz activando "
                        "'Aplicar voz y limpieza a esta toma'.")

    def _fx_toggle(self):
        take = self.take()
        if take:
            take["fx"] = bool(self.fx_var.get())
            self._touch()
            self.refresh_wave()
            self.refresh_line_takes()

    # ------------------------------------------------------------------ guion
    def _tree_select(self, e):
        s = self.tree.selection()
        if s and int(s[0]) != self.cur:
            self.stop_play()
            self.cur = int(s[0])
            self.refresh_line()

    def add_line(self):
        ln = self.line()
        d = LineDialog(self.root, self.project.characters, ln["character"] if ln else "NARRADOR", title="Nueva línea")
        if d.result:
            self.project.add_line(*d.result, index=self.cur + 1 if ln else None)
            self.cur = self.cur + 1 if ln else 0
            self.refresh_all()
        self._touch()

    def edit_line(self):
        ln = self.line()
        if not ln:
            return
        d = LineDialog(self.root, self.project.characters, ln["character"], ln["text"], ln.get("tc"), "Editar línea")
        if d.result:
            ch, text, tc = d.result
            if ch not in self.project.characters:
                self.project.characters[ch] = preset_params(NATURAL)
            ln.update(character=ch, text=text, tc=tc)
            self.project.dirty = True
            self.refresh_all()
        self._touch()

    def del_line(self):
        ln = self.line()
        if ln and messagebox.askyesno(APP, f"¿Borrar la línea {self.cur + 1} y sus {len(ln['takes'])} toma(s)?\n"
                                           "(las tomas van a la papelera y se pueden restaurar)"):
            self.project.remove_line(self.cur)
            self.cur = max(0, self.cur - 1)
            self.refresh_all()
        self._touch()

    def move_line(self, d):
        if self.line():
            self.cur = self.project.move_line(self.cur, d)
            self.refresh_tree()
            self._title()
        self._touch()

    def _is_placeholder(self):
        ls = self.project.lines
        return len(ls) == 1 and not ls[0]["takes"] and ls[0]["text"].startswith("Escribe o importa")

    def import_script(self):
        p = filedialog.askopenfilename(title="Guion .txt  (PERSONAJE: texto)", filetypes=[("Texto", "*.txt"), ("Todos", "*.*")])
        if not p:
            return
        if self._is_placeholder():
            self.project.lines.clear()
        n = self.project.import_script(p)
        self.cur = 0
        self.refresh_all()
        self.set_status(f"Importadas {n} líneas. Personajes: {', '.join(self.project.characters)}")
        self._touch()

    # ------------------------------------------------------------------ tomas
    def _take_select(self, e):
        s = self.takes_lb.curselection()
        ln = self.line()
        if s and ln:
            self.stop_play()
            ln["sel"] = s[0]
            self.project.dirty = True
            self.refresh_line_takes()
            self.refresh_wave(reset_view=True)
            self.refresh_tree()

    def mark_take(self):
        s = self.takes_lb.curselection()
        ln = self.line()
        if s and ln:
            ln["sel"] = s[0]
            self._save_now()
            self.refresh_line_takes()
            self.refresh_tree()
            self.set_status(f"«{ln['takes'][s[0]]['label']}» es la toma que se exporta para esta línea (▶).")

    def del_take(self):
        s = self.takes_lb.curselection()
        ln = self.line()
        if not (s and ln):
            self.set_status("Selecciona la toma a borrar en la lista de tomas.")
            return
        t = ln["takes"][s[0]]
        if messagebox.askyesno(APP, f"¿Borrar «{t['label']}» ({t.get('dur', 0):.1f}s)?\n\n"
                                    "Va a la papelera del proyecto: puedes restaurarla en Archivo → Papelera."):
            self.stop_play()
            self.project.remove_take(ln, s[0])
            self._save_now()
            self.refresh_all()
            self.set_status(f"«{t['label']}» enviada a la papelera.")

    def dup_take(self):
        ln, take = self.line(), self.take()
        if take is None:
            return
        new = self.project.add_take(ln, self.project.take_audio(take).copy(), start=take.get("start"),
                                    label=f"{take['label']} (copia)", src=f"copia de {take['label']}")
        new["fx"] = take.get("fx", True)
        self._save_now()
        self.refresh_all()

    def label_take(self):
        """Etiqueta, calificación y nota de la toma (aparecen en la lista y en los archivos exportados)."""
        ln, take = self.line(), self.take()
        if take is None:
            return
        top = tk.Toplevel(self.root)
        top.title("Etiquetar toma")
        top.transient(self.root)
        ttk.Label(top, text="Nombre de la toma:").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        e = ttk.Entry(top, width=40)
        e.insert(0, take.get("label", ""))
        e.grid(row=0, column=1, padx=8)
        ttk.Label(top, text="Calificación:").grid(row=1, column=0, sticky="w", padx=8)
        rv = tk.IntVar(value=int(take.get("rating", 0)))
        rf = ttk.Frame(top)
        rf.grid(row=1, column=1, sticky="w", padx=8)
        for i in range(0, 6):
            ttk.Radiobutton(rf, text="sin" if i == 0 else "★" * i, value=i, variable=rv).pack(side="left")
        ttk.Label(top, text="Nota:").grid(row=2, column=0, sticky="w", padx=8)
        n = ttk.Entry(top, width=40)
        n.insert(0, take.get("note", ""))
        n.grid(row=2, column=1, padx=8, pady=4)
        use = tk.BooleanVar(value=ln["takes"].index(take) == ln["sel"])
        ttk.Checkbutton(top, text="Usar esta toma para exportar (▶)", variable=use).grid(row=3, column=1, sticky="w", padx=8)

        def ok():
            take["label"] = e.get().strip() or f"Toma {take['n']}"
            take["rating"] = rv.get()
            take["note"] = n.get().strip()
            if use.get():
                ln["sel"] = ln["takes"].index(take)
            self._save_now()
            self.refresh_line_takes()
            top.destroy()
        ttk.Button(top, text="Guardar", command=ok).grid(row=4, column=1, sticky="e", padx=8, pady=8)
        top.bind("<Return>", lambda ev: ok())
        e.focus_set()
        e.select_range(0, "end")

    def open_trash(self):
        p = self.project
        top = tk.Toplevel(self.root)
        top.title("♻ Papelera de tomas")
        top.geometry("640x360")
        lb = tk.Listbox(top, font=("Segoe UI", 10))
        lb.pack(fill="both", expand=True, padx=8, pady=8)

        def fill():
            lb.delete(0, "end")
            for it in p.trash:
                t = it["take"]
                lb.insert("end", f"{it['deleted'][5:16].replace('T', ' ')}  ·  {it.get('character', '')}  ·  "
                                 f"{t.get('label', '')}  ({t.get('dur', 0):.1f}s)  ·  «{it.get('text', '')[:35]}»")
            if not p.trash:
                lb.insert("end", "(la papelera está vacía)")

        def restore():
            s = lb.curselection()
            if not s or not p.trash:
                return
            try:
                line, new = p.restore_take(s[0])
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP, str(ex), parent=top)
                return
            self.cur = p.lines.index(line)
            self._save_now()
            self.refresh_all()
            fill()
            self.set_status(f"Restaurada como «{new['label']}».")

        def empty():
            if p.trash and messagebox.askyesno(APP, "¿Vaciar la papelera? Esto borra los archivos para siempre.", parent=top):
                n = p.empty_trash()
                self._save_now()
                fill()
                self.set_status(f"Papelera vaciada ({n} archivos).")
        b = ttk.Frame(top)
        b.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(b, text="♻ Restaurar seleccionada", command=restore).pack(side="left")
        ttk.Button(b, text="Vaciar papelera", command=empty).pack(side="left", padx=6)
        ttk.Button(b, text="Cerrar", command=top.destroy).pack(side="right")
        fill()

    def import_audio(self):
        fs = filedialog.askopenfilenames(title="Importar audio, clips o video",
                                         filetypes=[("Audio / video", AUDIO_TYPES), ("Todos", "*.*")])
        if not fs:
            return
        ln = self.line()
        as_lines = True
        if ln and not self._is_placeholder():
            r = messagebox.askyesnocancel(APP, f"Importar {len(fs)} archivo(s):\n\n"
                                               "SÍ = una línea nueva por archivo\n"
                                               f"NO = como tomas de la línea actual ({ln['character']})")
            if r is None:
                return
            as_lines = r
        if self._is_placeholder():
            self.project.lines.clear()
        ch = ln["character"] if ln else "NARRADOR"
        errors, n_ok = [], 0
        self.set_status("Importando…")
        self.root.update_idletasks()
        for f in fs:
            try:
                audio, _ = read_mono(f, self.project.sr)
            except Exception as ex:  # noqa: BLE001
                errors.append(f"{os.path.basename(f)}: {ex}")
                continue
            name = os.path.splitext(os.path.basename(f))[0]
            if as_lines or not self.project.lines:
                target = self.project.add_line(ch, name)
            else:
                target = self.line()
            self.project.add_take(target, np.clip(audio, -1, 1), start=target.get("tc"),
                                         label=os.path.splitext(os.path.basename(f))[0][:40], src="importado")
            n_ok += 1
        if as_lines and n_ok:
            self.cur = len(self.project.lines) - 1
        self.refresh_all()
        msg = f"Importados {n_ok} archivo(s). Elige una voz en 'Voz:' para aplicarla."
        if errors:
            messagebox.showwarning(APP, msg + "\n\nNo se pudieron importar:\n" + "\n".join(errors[:6]))
        self.set_status(msg)

    # ------------------------------------------------------------------ voces
    def _push_voice(self):
        self.audio.set_voice(self.voice())
        self.audio.set_cleanup(self._cleanup_now(), self.project.noise_profile())

    def refresh_preset_combo(self):
        self._combo_items = [name for items in PRESET_GROUPS.values() for name in items]
        self.preset_cb.config(values=[f"{PRESET_CATEGORY[n]}  ›  {n}" for n in self._combo_items])

    def _combo_pick(self, e):
        i = self.preset_cb.current()
        if 0 <= i < len(self._combo_items):
            self.quick_preset(self._combo_items[i], force=True)
        self.root.focus_set()

    def voice_changed(self, preset=None):
        ln = self.line()
        if ln:
            v = self.project.characters.get(ln["character"])
            if v is not None:
                if preset:
                    v["_preset"] = preset
                elif v.get("_preset") and not v["_preset"].endswith("(modificado)"):
                    v["_preset"] += " (modificado)"
                self.preset_cb.set(v.get("_preset") or "(personalizada)")
        self.project.dirty = True
        self._push_voice()
        self.voice_lbl.config(text=self._voice_desc(self.voice()))
        self._title()

    def cleanup_changed(self):
        self.project.dirty = True
        self._push_voice()
        self._clean_label()
        self.refresh_wave()
        self._title()

    def open_cleanup(self):
        CleanupWindow(self)

    def edit_voice(self):
        ln = self.line()
        if ln:
            VoiceEditor(self, ln["character"])

    def quick_preset(self, name, force=False):
        ln = self.line()
        if not ln or name not in PRESETS:
            return
        if not force and self._typing():
            return
        voice = self.project.characters.setdefault(ln["character"], {})
        voice.clear()
        voice.update(preset_params(name))
        self.voice_changed(preset=name)
        self.refresh_wave()
        self.set_status(f"Voz de {ln['character']}: {name}  ({PRESET_CATEGORY[name]})")

    def manage_characters(self):
        win = tk.Toplevel(self.root)
        win.title("Personajes")
        lb = tk.Listbox(win, width=30, height=12)
        lb.pack(side="left", fill="both", padx=6, pady=6)

        def fill():
            lb.delete(0, "end")
            for c in sorted(self.project.characters):
                n = sum(1 for ln in self.project.lines if ln["character"] == c)
                lb.insert("end", f"{c}  ({n} líneas)")

        def cur():
            s = lb.curselection()
            return sorted(self.project.characters)[s[0]] if s else None

        def new():
            d = LineDialog(win, self.project.characters, "", "(línea de ejemplo)", title="Nuevo personaje")
            if d.result:
                self.project.add_line(*d.result)
                self.refresh_all()
                fill()

        def rename():
            c = cur()
            if not c:
                return
            top = tk.Toplevel(win)
            top.title("Renombrar")
            e = ttk.Entry(top)
            e.insert(0, c)
            e.pack(padx=10, pady=10)

            def ok():
                newn = e.get().strip().upper()
                if newn and newn != c:
                    self.project.characters[newn] = self.project.characters.pop(c)
                    for ln in self.project.lines:
                        if ln["character"] == c:
                            ln["character"] = newn
                    self.project.dirty = True
                    self.refresh_all()
                    fill()
                top.destroy()
            ttk.Button(top, text="OK", command=ok).pack(pady=4)

        def delete():
            c = cur()
            if c and any(ln["character"] == c for ln in self.project.lines):
                messagebox.showinfo(APP, "Ese personaje tiene líneas; reasígnalas primero.", parent=win)
            elif c and len(self.project.characters) > 1:
                del self.project.characters[c]
                self.project.dirty = True
                fill()

        def voice():
            c = cur()
            if c:
                VoiceEditor(self, c)

        b = ttk.Frame(win)
        b.pack(side="left", fill="y", padx=6, pady=6)
        for t, cmd in (("Nuevo…", new), ("Renombrar…", rename), ("Borrar", delete), ("Editar voz…", voice)):
            ttk.Button(b, text=t, command=cmd).pack(fill="x", pady=2)
        fill()

    # ------------------------------------------------------------------ dispositivos
    def _fill_devices(self, then=None):
        """Pide la lista al motor de audio en segundo plano (la ventana no espera)."""
        api = self.api_cb.get() or aio.API_FILTERS[0]

        def work():
            try:
                res = self.audio.devices(api)
                err = None
            except Exception as ex:  # noqa: BLE001
                res, err = None, ex
            self.root.after(0, lambda: self._apply_devices(res, err, then))
        threading.Thread(target=work, daemon=True).start()

    def _apply_devices(self, res, err, then=None):
        if err is not None or res is None:
            self.in_devs, self.out_devs, dflt = [], [], (-1, -1)
            self.set_status(f"No pude leer los dispositivos: {err}. Pulsa 🔄 Refrescar.")
        else:
            self.in_devs, self.out_devs, dflt = res
        prev_in, prev_out = self.in_cb.get(), self.out_cb.get()
        self.in_cb.config(values=[d["label"] for d in self.in_devs])
        self.out_cb.config(values=[d["label"] for d in self.out_devs])

        def pick(cb, lst, prev, default):
            labels = [d["label"] for d in lst]
            if prev in labels:
                cb.current(labels.index(prev))
                return
            good = [i for i, d in enumerate(lst) if not aio.is_handsfree(d["name"])]
            for i, d in enumerate(lst):
                if d["index"] == default and (i in good or not good):
                    cb.current(i)
                    return
            if good:
                cb.current(good[0])
            elif lst:
                cb.current(0)
            else:
                cb.set("")
        pick(self.in_cb, self.in_devs, prev_in, dflt[0])
        pick(self.out_cb, self.out_devs, prev_out, dflt[1])
        self._out_changed(quiet=True)
        if err is None and res is not None and not self.status.cget("text").startswith("●"):
            self.set_status(f"Listo · {len(self.in_devs)} micrófonos, {len(self.out_devs)} salidas. "
                            "Pulsa ▶ Encender audio.")
        if then:
            then()

    def _out_changed(self, quiet=False):
        d = self._sel_dev(self.out_cb, self.out_devs)
        if d and aio.is_bluetooth(d["name"]):
            self.lat_cb.set("Alta (Bluetooth)")
            if not quiet:
                self.set_status("Salida Bluetooth detectada: latencia 'Alta' activada. Para monitorearte en vivo "
                                "usa audífonos con cable (el Bluetooth siempre trae retraso).")

    @staticmethod
    def _sel_dev(cb, lst):
        i = cb.current()
        return lst[i] if 0 <= i < len(lst) else None

    def refresh_devices(self):
        if self.recording:
            return
        was_on = self.audio.has_output
        self.close_audio()
        self.set_status("Buscando dispositivos… (reiniciando el motor de audio)")
        self.root.update_idletasks()

        def work():
            try:
                self.audio.restart(reopen=False)  # PortAudio limpio: ve aparatos recién conectados
            except Exception:
                pass
            self.root.after(0, lambda: self._fill_devices(then=self.open_audio if was_on else None))
        threading.Thread(target=work, daemon=True).start()

    def restart_engine(self):
        self.set_status("Reiniciando el motor de audio…")

        def work():
            try:
                self.audio.restart(reopen=True)
                msg = "Motor de audio reiniciado ✔"
            except Exception as ex:  # noqa: BLE001
                msg = f"No pude reiniciar el audio: {ex}"
            self.root.after(0, lambda: (self.set_status(msg), self._sync_power()))
        threading.Thread(target=work, daemon=True).start()

    def bt_help(self):
        messagebox.showinfo(APP, "AUDIO Y BLUETOOTH\n\n"
                            "• Si conectas una bocina o audífonos después de abrir VozLoca, pulsa 🔄 Refrescar.\n"
                            "• Bocina/audífonos Bluetooth: perfectos para REPRODUCIR. Para escucharte mientras "
                            "grabas (monitor) usa audífonos con cable: el Bluetooth siempre tiene 150-300 ms de retraso.\n"
                            "• NO uses el micrófono de unos audífonos Bluetooth (dice 'Hands-Free' o 'manos libres'): "
                            "Windows cambia a 'modo llamada', baja la calidad y silencia la salida estéreo. "
                            "Usa el mic de la laptop o uno USB.\n"
                            "• Si algo no suena: Herramientas → Probar salida. Si el tono no se oye, cambia 'Tipo' "
                            "a MME y vuelve a encender el audio.\n"
                            "• El audio corre en un proceso aparte: si se traba, VozLoca lo reinicia solo y la "
                            "ventana nunca se congela. También puedes usar Herramientas → Reiniciar motor de audio.")

    # ------------------------------------------------------------------ audio
    def _sync_power(self):
        self.power_btn.config(text="■ Apagar audio" if self.audio.has_output else "▶ Encender audio")

    def toggle_audio(self):
        if self.audio.has_output or self.audio.has_input:
            self.close_audio()
        else:
            self.open_audio()

    def open_audio(self, need_input=True):
        if self.audio.has_output and (self.audio.has_input or not need_input):
            return True
        din = self._sel_dev(self.in_cb, self.in_devs)
        dout = self._sel_dev(self.out_cb, self.out_devs)
        if dout is None:
            messagebox.showerror(APP, "No hay salida de audio seleccionada. Pulsa 🔄 Refrescar.")
            return False
        if din is not None and aio.is_handsfree(din["name"]) and dout and aio.is_bluetooth(dout["name"]):
            if not messagebox.askyesno(APP, "Elegiste el micrófono de unos audífonos/bocina Bluetooth ('manos libres').\n\n"
                                            "Eso suele dejar MUDA la salida Bluetooth (Windows cambia a modo llamada).\n\n"
                                            "¿Continuar de todos modos? (Recomendado: No, y elegir el mic de la laptop)"):
                return False
        self._push_voice()
        self.set_status("Abriendo audio…")
        self.root.update_idletasks()
        try:
            res = self.audio.open(din, dout, self.project.sr, self.lat_cb.get(), monitor=self.mon_var.get())
        except Exception as ex:  # noqa: BLE001
            self.audio.close()
            if self.audio.need_restart:
                self.restart_engine()
            messagebox.showerror(APP, f"No pude abrir la salida '{dout['name']}':\n{ex}\n\n"
                                      "Prueba: 🔄 Refrescar, cambia 'Tipo' a MME, o elige otra salida.")
            self.set_status("Audio apagado")
            self._sync_power()
            return False
        self._sync_power()
        lat = res.get("lat", 0) * 1000
        self.set_status(f"Audio encendido · {self.project.sr} Hz · salida: {dout['name']} · "
                        f"latencia ≈ {lat:.0f} ms" + ("" if res.get("has_in") else " · SIN micrófono"))
        for w in res.get("warns", []):
            if w not in self._warned:
                self._warned.add(w)
                messagebox.showwarning(APP, w)
        return True

    def close_audio(self):
        if self.recording:
            self.toggle_record()
        self.audio.close()
        self._sync_power()
        self.set_status("Audio apagado")

    def test_tone(self):
        if not self.open_audio(need_input=False):
            return
        sr = self.project.sr
        t = np.arange(int(sr * 1.0)) / sr
        tone = (0.25 * np.sin(2 * np.pi * 440 * t) * np.minimum(1, np.minimum(t, 1 - t) * 20)).astype(np.float32)
        try:
            self.audio.play(tone, kind="test")
            self.set_status("Tono de prueba de 440 Hz… si no lo oyes, cambia la salida o el 'Tipo' (MME).")
        except Exception as ex:  # noqa: BLE001
            self.set_status(f"No pude reproducir: {ex}")

    # ------------------------------------------------------------------ guía
    def load_guide(self):
        p = filedialog.askopenfilename(title="Pista guía (audio del video original)",
                                       filetypes=[("Audio / video", AUDIO_TYPES), ("Todos", "*.*")])
        if p:
            self.project.guide = p
            self.project.dirty = True
            self.guide_audio = None
            if self._load_guide_audio():
                self.set_status(f"Guía cargada: {os.path.basename(p)} ({fmt_s(len(self.guide_audio) / self.project.sr)})")
            self._title()

    def clear_guide(self):
        self.project.guide = None
        self.guide_audio = None
        self.project.dirty = True
        self._title()

    def _load_guide_audio(self):
        if self.guide_audio is None and self.project.guide:
            try:
                self.guide_audio = read_mono(self.project.guide, self.project.sr)[0]
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP, f"No pude leer la pista guía:\n{ex}")
                self.project.guide = None
                return False
        return self.guide_audio is not None

    def _guide_from(self, t_sec, length=None):
        g = self.guide_audio
        a = int(max(0, t_sec) * self.project.sr)
        seg = g[a:] if length is None else g[a:a + length]
        return seg * (10 ** (self.project.guide_gain_db / 20))

    # ------------------------------------------------------------------ grabar
    def toggle_record(self, mode="new"):
        """R / botones: inicia o detiene la grabación. Modos: new, append, replace, punch."""
        if self.recording:
            self._stop_record()
            return
        if self._typing():
            return
        ln = self.line()
        if not ln:
            self.project.add_line("NARRADOR", "Grabación libre")
            self.cur = 0
            self.refresh_all()
            ln = self.line()
        take = self.take()
        if mode in ("append", "replace", "punch") and take is None:
            mode = "new"  # no hay toma: se graba una nueva
        if mode == "punch" and not (self.sel and self.sel[1] - self.sel[0] > self.project.sr * 0.05):
            messagebox.showinfo(APP, "Para PUNCH-IN primero selecciona en la forma de onda la parte que quieres "
                                     "regrabar. Sonará un poco antes (pre-roll) y grabarás encima de esa zona.")
            return
        if mode in ("append", "replace", "punch") and not take.get("fx", True):
            if not messagebox.askyesno(APP, "Esta toma tiene la voz ya 'fijada'. Lo que grabes se guardará limpio "
                                            "y sin efecto. ¿Continuar?"):
                return
        if not self.open_audio():
            return
        if not self.audio.has_input:
            messagebox.showerror(APP, "El micrófono no está disponible. Elige otro en 'Mic' y pulsa ▶ Encender audio "
                                      "(apaga y enciende si ya estaba encendido).")
            return
        self.stop_play()
        self.rec_mode, self.rec_take = mode, take if mode != "new" else None
        cd = max(0, int(self.cd_var.get() or 0)) if mode in ("new", "replace") else 0
        self.rec_guide_start = None
        self.punch = None
        if mode == "punch":
            a, b = self.sel
            pre = int(self.project.sr * 2.0)
            src = self.view_audio
            pa = max(0, a - pre)
            self.punch = dict(a=a, b=b, pre=a - pa)
            try:
                self.audio.play(src[pa:a].astype(np.float32), base=pa, kind="guide")   # pre-roll
            except Exception:
                pass
        elif self.guide_var.get() and mode in ("new", "replace") and self._load_guide_audio():
            gs = max(0.0, (ln.get("tc") or 0.0) - cd)
            self.rec_guide_start = gs
            try:
                self.audio.play(self._guide_from(gs), kind="guide")
            except Exception:
                self.rec_guide_start = None
        try:
            self.audio.rec_start()
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, f"No pude empezar a grabar: {ex}")
            return
        self.rec_line = ln
        self.recording = True
        self.countdown_left = cd
        labels = {"new": "● GRABANDO nueva toma", "append": "● SIGUIENDO la toma", "replace": "● REGRABANDO la toma",
                  "punch": "● PUNCH-IN (sonando pre-roll…)"}
        self.mode_lbl.config(text=labels[mode], fg="#ff5252")
        self.rec_btn.config(text="⏹ PARAR\ngrabación (R)", bg="#7f0000")
        self.draw_wave()
        self._countdown()

    def pause_record(self):
        if not self.recording:
            return
        try:
            on = not self.audio.rec_paused()
            self.audio.rec_pause(on)
            self.mode_lbl.config(text="⏸ EN PAUSA — P para continuar" if on else "● GRABANDO", fg="#ffb300" if on else "#ff5252")
            self.pause_btn.config(bg="#ff8f00" if on else "#5d4037")
        except Exception as ex:  # noqa: BLE001
            self.set_status(f"No pude pausar: {ex}")

    def stop_all(self):
        if self.recording:
            self._stop_record()
        else:
            self.stop_play()

    def quick_record(self):
        """Línea nueva (mismo personaje) y empieza a grabar de inmediato."""
        if self.recording:
            self._stop_record()
            return
        ln = self.line()
        ch = ln["character"] if ln else "NARRADOR"
        n = sum(1 for x in self.project.lines if x["text"].startswith("Grabación ")) + 1
        self.project.add_line(ch, f"Grabación {n}", index=self.cur + 1 if ln else None)
        self.cur = self.cur + 1 if ln else 0
        self.refresh_all()
        self.toggle_record("new")

    def _countdown(self):
        if not self.recording:
            return
        c = self.wave
        W, H = c.winfo_width(), c.winfo_height()
        c.delete("all")
        if self.countdown_left > 0:
            c.create_text(W / 2, H / 2, text=str(self.countdown_left), fill="#ffd54f",
                          font=("Segoe UI", 64, "bold"), tags="cd")
            self.countdown_left -= 1
            self.root.after(1000, self._countdown)
        else:
            msg = {"append": "● SIGUE HABLANDO — se pega al final", "replace": "● REGRABANDO — habla ahora",
                   "punch": "● PUNCH-IN — entra cuando termine el pre-roll"}.get(self.rec_mode, "● GRABANDO — habla ahora")
            c.create_text(W / 2, H / 2, text=msg, fill="#f55", font=("Segoe UI", 22, "bold"), tags="cd")

    def _stop_record(self):
        self.recording = False
        self.rec_btn.config(text="⏺ GRABAR\nnueva toma (R)", bg="#c62828")
        self.pause_btn.config(bg="#5d4037")
        self.mode_lbl.config(text="LISTO", fg="#9e9e9e")
        lat_total = self.audio.latency_total()
        try:
            audio = self.audio.rec_stop()
        except Exception as ex:  # noqa: BLE001
            audio = np.zeros(0, np.float32)
            self.set_status(f"Se perdió la grabación por un fallo del audio: {ex}")
        self.audio.stop()
        sr = self.project.sr
        lat = int(lat_total * sr)
        mode, ln, take = self.rec_mode, self.rec_line, self.rec_take
        start = self.rec_guide_start
        if start is not None or mode == "punch":
            audio = audio[lat:]  # compensar latencia (lo que oías vs. lo que entró)
        if mode == "punch" and self.punch:
            audio = audio[self.punch["pre"]:]  # quitar lo grabado durante el pre-roll
        if len(audio) < sr * 0.2:
            self.set_status("Grabación demasiado corta; descartada.")
            self.refresh_wave()
            return
        if mode in ("append", "replace", "punch") and take is not None and take in ln["takes"]:
            old = self.project.take_audio(take).copy()
            stack = self.undo.setdefault(take["file"], [])
            stack.append((old, take.get("start")))
            self.redo[take["file"]] = []
            if mode == "append":
                self.project.append_to_take(take, audio)
                msg = f"Añadidos {len(audio) / sr:.1f}s al final de «{take['label']}» (Ctrl+Z deshace)."
            elif mode == "replace":
                if self.trim_var.get():
                    audio, _ = ed.auto_trim(audio, sr)
                self.project.write_take(take, audio)
                msg = f"«{take['label']}» regrabada ({len(audio) / sr:.1f}s). La versión anterior: Ctrl+Z."
            else:
                a, b = self.punch["a"], self.punch["b"]
                self.project.replace_region(take, a, b, audio)
                self.sel = (a, a + len(audio))
                msg = f"Punch-in: reemplazados {(b - a) / sr:.1f}s por {len(audio) / sr:.1f}s nuevos (Ctrl+Z deshace)."
        else:
            lead = 0
            if self.trim_var.get():
                trimmed, lead = ed.auto_trim(audio, sr)
                if len(trimmed) > sr * 0.1:
                    audio = trimmed
                else:
                    lead = 0
            if start is not None:
                start = round(start + lead / sr, 4)
            take = self.project.add_take(ln, audio, start=start)
            msg = f"Guardada «{take['label']}» ({take['dur']:.1f}s) — {ln['character']}"
        if ln in self.project.lines:
            self.cur = self.project.lines.index(ln)
        self._save_now()
        self.set_status(msg)
        if mode == "new" and self.adv_var.get() and self.cur < len(self.project.lines) - 1:
            self.cur += 1
        self.refresh_all()
        if mode == "punch" and self.sel:
            self.draw_wave()

    # ------------------------------------------------------------------ reproducir
    def play_toggle(self):
        if self.recording:
            return
        if self.audio.playing_kind():
            self.stop_play()
        else:
            self.play()

    def play(self, keep_pos=False):
        if self.recording or len(self.view_audio) == 0:
            return
        if not self.open_audio(need_input=False):
            return
        x = self.view_audio
        a, b = self.sel if self.sel else (self.cursor, len(x))
        if b - a < 10:
            a, b = 0, len(x)
        start_at = 0
        if keep_pos and self.audio.playing_kind():
            pos = self.audio.play_position() or a
            start_at = int(np.clip(pos - a, 0, max(0, b - a - 1)))
        buf = x[a:b].astype(np.float32).copy()
        take = self.take()
        if self.guide_var.get() and take and take.get("start") is not None and self._load_guide_audio():
            g = self._guide_from(take["start"] + a / self.project.sr, len(buf))
            buf[:len(g)] += g
        try:
            self.audio.play(buf, base=a, kind="take", loop=self.loop_var.get(), start=start_at)
        except Exception as ex:  # noqa: BLE001
            self.set_status(f"No pude reproducir: {ex}")

    def stop_play(self):
        self.audio.stop()
        self.wave.coords("playhead", 0, 0, 0, 0)

    # ------------------------------------------------------------------ exportar
    def _export_guard(self):
        if not any(self.project.selected_take(ln) for ln in self.project.lines):
            messagebox.showinfo(APP, "Todavía no hay tomas para exportar.")
            return False
        return True

    def _export_opts(self):
        self.project.export.update(fmt=self.fmt_var.get(), loud=self.loud_var.get())
        self.project.dirty = True
        self.set_status(f"Exportar como: {self.fmt_var.get()}  ·  {self.loud_var.get()}")

    def _ext(self):
        return EXPORT_FORMATS.get(self.fmt_var.get(), ("", "", ".wav"))[2]

    def export_line(self):
        ln = self.line()
        if not ln or not self.project.selected_take(ln):
            messagebox.showinfo(APP, "Esta línea no tiene toma.")
            return
        ext = self._ext()
        p = filedialog.asksaveasfilename(defaultextension=ext, initialdir=self.project.export_dir,
                                         initialfile=self.project.line_filename(ln, ext), filetypes=[("Audio", "*" + ext)])
        if p:
            p = self.project.export_line(ln, p)
            self.set_status(f"Exportado: {p}")

    def export_selection(self):
        if len(self.view_audio) == 0:
            return
        a, b = self.sel if self.sel else (0, len(self.view_audio))
        seg = self.view_audio[a:b]
        ln, take = self.line(), self.take()
        ext = self._ext()
        name = f"{safe_name(self.project.name)}_{safe_name(ln['character'])}_{safe_name(take['label'] if take else 'seleccion')}{ext}" \
            if ln else "seleccion" + ext
        p = filedialog.asksaveasfilename(defaultextension=ext, initialdir=self.project.export_dir,
                                         initialfile=name, filetypes=[("Audio", "*" + ext)])
        if p:
            p = write_audio_file(p, seg, self.project.sr, self.fmt_var.get(), LOUDNESS_TARGETS.get(self.loud_var.get()),
                                 self.project._meta(ln, take))
            self.set_status(f"Exportado ({'con voz' if self.wet_var.get() else 'limpio'}): {p}")

    def export_stems(self):
        if self._export_guard():
            self.set_status("Exportando…")
            self.root.update_idletasks()
            out = self.project.export_stems()
            self._done(f"Exportados {len(out)} archivos ({self.fmt_var.get()}, {self.loud_var.get()}) en:\n"
                       f"{self.project.export_dir}", self.project.export_dir)

    def export_dialogue(self):
        if self._export_guard():
            self.set_status("Exportando…")
            self.root.update_idletasks()
            p = self.project.export_dialogue()
            self._done(f"Programa completo exportado:\n{p}", self.project.export_dir)

    def export_aligned(self):
        if self._export_guard():
            p, missing = self.project.export_aligned()
            if not p:
                messagebox.showinfo(APP, "Ninguna toma tiene timecode. Asigna TC a las líneas o graba con pista guía.")
                return
            extra = f"\n\n{missing} línea(s) sin timecode quedaron fuera." if missing else ""
            self._done(f"Pista de doblaje alineada (mismo largo que la guía):\n{p}{extra}", self.project.export_dir)

    def measure_take(self):
        if len(self.view_audio) == 0:
            return
        x = self.view_audio
        lu = integrated_lufs(x, self.project.sr)
        pk = 20 * np.log10(np.abs(x).max() + 1e-9)
        messagebox.showinfo(APP, f"Toma visible ({'con voz/limpieza' if self.wet_var.get() else 'limpia'}):\n\n"
                                 f"Sonoridad integrada: {lu:.1f} LUFS\nPico: {pk:.1f} dBFS\n\n"
                                 "Referencias: podcast -16 LUFS · streaming -14 · TV/radio (EBU R128) -23.\n"
                                 "Al exportar, VozLoca la lleva sola al objetivo elegido en Exportar → Volumen final.")

    def set_gap(self):
        v = ask_number(self.root, "Pausa entre líneas", "Milisegundos entre líneas:", self.project.gap_ms, 0, 5000, 50)
        if v is not None:
            self.project.gap_ms = int(v)
            self.project.dirty = True

    def _done(self, msg, folder):
        if messagebox.askyesno(APP, msg + "\n\n¿Abrir la carpeta?"):
            self._open_folder(folder)

    @staticmethod
    def _open_folder(folder):
        try:
            os.startfile(folder)  # Windows
        except Exception:
            pass

    # ------------------------------------------------------------------ proyecto
    def _confirm_discard(self):
        if not self.project.dirty:
            return True
        if not self.project.exists_on_disk and not any(ln["takes"] for ln in self.project.lines):
            return True  # proyecto vacío: nada que perder
        r = messagebox.askyesnocancel(APP, "Hay cambios sin guardar. ¿Guardar antes?")
        if r is None:
            return False
        if r:
            self.save()
        return True

    def _save_now(self, quiet=True):
        """Guardado inmediato tras cada cambio importante (grabar, borrar, etiquetar…)."""
        try:
            self.project.save()
            self._saved_at = time.strftime("%H:%M:%S")
            self.saved_lbl.config(text=f"💾 Guardado {self._saved_at}", fg="#81c784")
            self._last_autosave = time.monotonic()
        except Exception as ex:  # noqa: BLE001
            self.saved_lbl.config(text="⚠ NO SE PUDO GUARDAR", fg="#ff5252")
            if not quiet:
                messagebox.showerror(APP, f"No pude guardar:\n{ex}")
        self._title()

    def save(self):
        self._save_now(quiet=False)
        self.set_status(f"Proyecto guardado en {self.project.folder}")

    def save_as(self):
        d = filedialog.askdirectory(title="Elige (o crea) una carpeta para el proyecto")
        if d:
            target = d if not os.listdir(d) else os.path.join(d, self.project.name)
            self.project.save_as(target)
            self._title()
            self.set_status(f"Proyecto guardado en {target}")

    def _ask_text(self, title, label, value=""):
        top = tk.Toplevel(self.root)
        top.title(title)
        top.transient(self.root)
        ttk.Label(top, text=label).pack(padx=12, pady=(10, 4), anchor="w")
        e = ttk.Entry(top, width=44)
        e.insert(0, value)
        e.pack(padx=12)
        res = {}

        def ok():
            res["v"] = e.get().strip()
            top.destroy()
        ttk.Button(top, text="Aceptar", command=ok).pack(pady=8)
        top.bind("<Return>", lambda ev: ok())
        top.bind("<Escape>", lambda ev: top.destroy())
        e.focus_set()
        e.select_range(0, "end")
        top.grab_set()
        top.wait_window()
        return res.get("v")

    def _startup_project(self):
        st = load_settings()
        last = st.get("last")
        if st.get("open_last", True) and last and os.path.exists(os.path.join(last, PROJECT_FILE)):
            try:
                return Project.load(last)
            except Exception:
                pass
        p = Project(Project.default_folder())
        p.add_line("NARRADOR", "Escribe o importa tu guion. Selecciona una línea y pulsa R para grabar.")
        return p

    def new_project(self):
        if self.recording or not self._confirm_discard():
            return
        name = self._ask_text("Nuevo proyecto", "Nombre del proyecto (p. ej. «Podcast ep 12», «Doblaje corto»):",
                              time.strftime("Proyecto %Y-%m-%d %H%M"))
        if not name:
            return
        p = Project(Project.default_folder(name))
        p.name = name
        p.add_line("NARRADOR", "Línea 1")
        self._reset(p)
        self.refresh_all()
        self.set_status(f"Proyecto nuevo «{name}». Se guarda solo al grabar la primera toma.")

    def rename_project(self):
        name = self._ask_text("Renombrar proyecto", "Nuevo nombre:", self.project.name)
        if not name:
            return
        try:
            self.project.rename(name)
            if self.project.exists_on_disk or any(ln["takes"] for ln in self.project.lines):
                self._save_now(quiet=False)
            self._title()
            self.set_status(f"Proyecto renombrado: {self.project.folder}")
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, f"No pude renombrar:\n{ex}")

    def _fill_recent(self):
        m = self.recent_menu
        m.delete(0, "end")
        rec = recent_projects()
        if not rec:
            m.add_command(label="(sin proyectos recientes)", state="disabled")
        for r in rec:
            m.add_command(label=os.path.basename(r) + "   —   " + r, command=lambda r=r: self._open_path(r))

    def _open_path(self, path):
        if self.recording or not self._confirm_discard():
            return
        try:
            proj = Project.load(path)
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, f"No pude abrir el proyecto:\n{ex}")
            return
        self._reset(proj)
        self.refresh_all()
        self.set_status(f"Abierto: {proj.folder}")
        if proj.recovered:
            messagebox.showinfo(APP, "Revisé el proyecto al abrirlo:\n\n• " + "\n• ".join(proj.recovered[:12]))
            self._save_now()

    def open_project(self):
        p = filedialog.askopenfilename(title="Abrir proyecto", initialdir=os.path.join(APP_DIR, "Proyectos"),
                                       filetypes=[("Proyecto VozLoca", PROJECT_FILE)])
        if p:
            self._open_path(p)

    def _reset(self, proj):
        was_on = self.audio.has_output
        self.close_audio()
        self.project = proj
        self.cur = 0
        self.undo.clear()
        self.redo.clear()
        self.wet_cache.clear()
        self.guide_audio = None
        self.sel = None
        self.fmt_var.set(proj.export.get("fmt"))
        self.loud_var.set(proj.export.get("loud"))
        self.saved_lbl.config(text="")
        self._clean_label()
        if was_on:
            self.open_audio()

    def quit(self):
        if self.recording:
            self._stop_record()
        pod = getattr(self, "_pod", None)
        if pod is not None and pod.winfo_exists():
            pod.stop_session()
        if self._confirm_discard():
            self.close_audio()
            try:
                self.audio.kill()
            except Exception:
                pass
            self.root.destroy()

    def _touch(self):
        """Marca cambios y guarda al instante si el proyecto ya existe en disco."""
        self.project.dirty = True
        if self.project.exists_on_disk or any(ln["takes"] for ln in self.project.lines):
            self._save_now()
        else:
            self._title()

    # ------------------------------------------------------------------ bucle de UI
    def _tick(self):
        try:
            self._tick_body()
        finally:
            self.root.after(40, self._tick)

    def _tick_body(self):
        lvl = min(1.0, self.audio.level)
        self.meter.delete("all")
        col = "#3c3" if lvl < 0.7 else ("#fc3" if lvl < 0.95 else "#f33")
        self.meter.create_rectangle(0, 0, 180 * lvl, 14, fill=col, width=0)
        # vigilancia del motor de audio: si murió o no responde, se reinicia (la ventana sigue viva)
        if self.audio.stuck() and not self._restarting and time.monotonic() - self._last_restart > 5:
            self._restarting = True
            self._last_restart = time.monotonic()
            was_rec = self.recording
            if was_rec:
                self.recording = False
                self.rec_btn.config(text="⏺ GRABAR\nnueva toma (R)", bg="#c62828")
                self.mode_lbl.config(text="LISTO", fg="#9e9e9e")
            self.health_lbl.config(text="● reiniciando motor de audio…", fg="#ef6c00")

            def work():
                try:
                    self.audio.restart(reopen=True)
                    msg = "Motor de audio reiniciado automáticamente ✔" + (" (la toma en curso se perdió)" if was_rec else "")
                except Exception as ex:  # noqa: BLE001
                    msg = f"El audio no responde ({ex}). Pulsa 🔄 Refrescar."
                self.root.after(0, lambda: (setattr(self, "_restarting", False), self.set_status(msg), self._sync_power()))
            threading.Thread(target=work, daemon=True).start()
        h = self.audio.health()
        if self._restarting:
            pass
        elif h == "off":
            self.health_lbl.config(text="● apagado", fg="#888")
        elif h == "ok":
            self.health_lbl.config(text="● audio OK" + ("" if self.audio.has_input else " (sin mic)"), fg="#2e7d32")
        else:
            self.health_lbl.config(text=f"● {h}", fg="#c62828")
        sr = self.project.sr
        if self.audio.playing_kind() == 1 and not self.recording:
            s = self.audio.play_position()
            if s is not None:
                x = self._s2px(s)
                self.wave.coords("playhead", x, 0, x, self.wave.winfo_height())
                self.time_lbl.config(text=fmt_s(s / sr), fg="#81c784")
                if self.mode_lbl.cget("text") == "LISTO":
                    self.mode_lbl.config(text="▶ REPRODUCIENDO" + ("  🔁" if self.loop_var.get() else ""), fg="#81c784")
        else:
            self.wave.coords("playhead", 0, 0, 0, 0)
            if not self.recording:
                if self.mode_lbl.cget("text").startswith("▶"):
                    self.mode_lbl.config(text="LISTO", fg="#9e9e9e")
                pos = self.sel[0] if self.sel else self.cursor
                self.time_lbl.config(text=fmt_s(pos / sr), fg="#4fc3f7")
        if self.recording:
            secs = self.audio.rec_seconds()
            self.time_lbl.config(text=fmt_s(secs), fg="#ff5252" if not self.audio.rec_paused() else "#ffb300")
            self.set_status(f"● Grabando {fmt_s(secs)} — {self.rec_line['character']}   ·   R = parar · P = pausa")
        has_work = self.project.exists_on_disk or any(ln["takes"] for ln in self.project.lines)
        if self.project.dirty and has_work and time.monotonic() - self._last_autosave > AUTOSAVE_S and not self.recording:
            self._save_now()
        self._title()


def _log_error(text):
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n{text}\n")
    except Exception:
        pass


def _fatal(text):
    _log_error(text)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "VozLoca no pudo iniciar.\n\n" + text[-1500:] +
                                         f"\n\nDetalle guardado en:\n{ERROR_LOG}", APP, 0x10)
    except Exception:
        print(text)


def main():
    load_user_presets()
    root = tk.Tk()
    _setup_ttk_styles()

    def report(exc, val, tb):  # errores dentro de botones/menús: se registran, la app sigue
        import traceback
        txt = "".join(traceback.format_exception(exc, val, tb))
        _log_error(txt)
        try:
            app.set_status(f"⚠ Error: {val} (detalle en vozloca_error.log)")
        except Exception:
            pass
    root.report_callback_exception = report
    app = Studio(root)
    root.mainloop()


if __name__ == "__main__":
    mp.freeze_support()
    try:
        main()
    except Exception:
        import traceback
        _fatal(traceback.format_exc())
