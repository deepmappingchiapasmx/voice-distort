# VozLoca Studio (Voice Distort)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue) ![NumPy/SciPy](https://img.shields.io/badge/DSP-NumPy%20%2B%20SciPy-013243)

> Estudio de **voz en off, doblaje y podcast** con transformación de voz **en vivo**: 86 presets (cambio de género, locutor de radio, robots, caricaturas, espacios), limpieza de ruido de calidad estudio y exportación a LUFS de broadcast. Escrito en Python (NumPy + SciPy + Tkinter).
> *Real-time voice changer and voice-over / dubbing / podcast studio in pure Python. English below.*

## Características

- **Transformación en vivo** con motor de audio en proceso aparte (la interfaz nunca se congela; el motor se reinicia solo si falla).
- **Phase vocoder con bloqueo de fase**: tono y formantes por separado (hombre → mujer sin sonar a "ardilla").
- **86 presets en 9 categorías** + presets propios (`mis_presets.json`).
- **Limpieza de ruido**: filtro de Wiener *decision-directed*, perfil automático por toma, puerta adaptativa, quitar zumbido 50/60 Hz, de-esser, nivelador.
- **Reverb por convolución** (cabina, baño, auto, catedral, estadio…).
- **Proyectos de doblaje no destructivos**: guion por personajes con timecode, tomas limpias en float32, pista guía con compensación de latencia, papelera y respaldo automático.
- **Modo podcast en vivo**: grabación directa a disco, marcadores y 8 pads de sonido.
- **Exportación** WAV 24/16-bit, FLAC o MP3 con normalización a -14/-16/-19/-23/-27 LUFS y limitador.

Manual completo (español): [LEEME.md](LEEME.md).

## Requisitos

- Python 3.11–3.13 (probado con 3.12) con Tkinter.
- Dependencias: `numpy`, `scipy`, `sounddevice` (PortAudio), `soundfile` (libsndfile). Ver [requirements.txt](requirements.txt).
- Opcional: **FFmpeg** en el `PATH` para cargar video como pista guía y exportar MP3.

## Instalación y uso

**Windows:** doble clic en `INICIAR.bat` (crea `.venv` e instala todo la primera vez). Si algo falla, `DIAGNOSTICO.bat`.

**Manual (cualquier sistema):**

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip ...
.venv/bin/python vozloca.py
```

En Linux instala antes `libportaudio2` y `python3-tk`.

**Crear ejecutable (Windows):** `CREAR_EXE.bat` → `dist\VozLoca\VozLoca.exe` (PyInstaller).

## Estructura

```
vozloca.py        # interfaz (Tkinter)
dsp.py            # motor DSP: presets, pitch/formantes, limpieza, reverb, dinámica
audio_io.py       # dispositivos de audio (sounddevice)
audio_worker.py   # motor de audio en proceso aparte
project.py        # proyectos, tomas, render y exportación
editing.py        # utilidades de edición de tomas
paths.py          # rutas de datos junto al programa
```

Los proyectos (`Proyectos/`), procesados y presets personales se crean localmente y **no** se versionan.

## English

**VozLoca Studio** is a real-time voice transformation and recording studio for voice-over, dubbing and live podcasting, written in Python with NumPy/SciPy. It features a phase-locked vocoder with independent pitch and formant shifting, 86 voice presets, studio-grade noise reduction (decision-directed Wiener filtering), convolution reverb, non-destructive dubbing projects with scripts and timecodes, and loudness-normalized export (LUFS). The UI and manual are in Spanish — English translation is one of the open good-first-issues.

## Roadmap

- [ ] Interfaz y manual en inglés / English UI and manual.
- [ ] Pruebas automáticas de los efectos DSP (pytest) / DSP unit tests.
- [ ] Paquete en PyPI con CLI para procesar archivos por lotes / PyPI package with batch CLI.
- [ ] Soporte probado en Linux y macOS.
- [ ] Plugin VST3/CLAP de los presets (a largo plazo).

## Contribuir · Contributing

¿Quieres ayudar? Revisa los issues marcados como [`good first issue`](https://github.com/deepmappingchiapasmx/voice-distort/issues?q=is%3Aopen+label%3A%22good+first+issue%22), lee [CONTRIBUTING.md](CONTRIBUTING.md) y abre un Pull Request. Las preguntas e ideas van en [Discussions](https://github.com/deepmappingchiapasmx/voice-distort/discussions). Este proyecto sigue el [Código de Conducta](CODE_OF_CONDUCT.md) (Contributor Covenant).

Want to help? Check the `good first issue` label, read CONTRIBUTING.md and open a Pull Request. Spanish and English are both welcome.

## Créditos · Credits

Creado por **Estanyol · Deep Mapping** — estudio de videomapping y arte audiovisual en San Cristóbal de las Casas, Chiapas, México.
🌐 [deepmapping-chiapas.mx](https://deepmapping-chiapas.mx) · ✉️ deepmapping.chiapas@gmail.com

## Licencia · License

**MIT** — ver [LICENSE](LICENSE). Las dependencias (NumPy, SciPy, sounddevice, soundfile) conservan sus licencias BSD/MIT.
