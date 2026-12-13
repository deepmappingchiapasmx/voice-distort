# VozLoca Studio (Voice Distort)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue) ![NumPy/SciPy](https://img.shields.io/badge/DSP-NumPy%20%2B%20SciPy-013243)

> Estudio de **voz en off, doblaje y podcast** con transformación de voz **en vivo**: 86 presets (cambio de género, locutor de radio, robots, caricaturas, espacios), limpieza de ruido de calidad estudio y exportación a LUFS de broadcast. Escrito en Python (NumPy + SciPy + Tkinter).
> *Real-time voice changer and voice-over / dubbing / podcast studio in pure Python. English below.*

## Características

- **Transformación en vivo** con motor de audio en proceso aparte (la interfaz nunca se congela; el motor se reinicia solo si falla).
- **Phase vocoder con bloqueo de fase**: tono y formantes por separado (hombre → mujer sin sonar a "ardilla").
- **86 presets en 9 categorías** + presets propios (`mis_presets.json`).
- **Limpieza de ruido**: filtro de Wiener *decision-directed*, perfil automático por toma, puerta adaptativa, quitar zumbido 50/60 Hz, de-esser, nivelador, expander y de-clipper.
- **Reverb por convolución** (cabina, baño, auto, catedral, estadio…).
- **Proyectos de doblaje no destructivos**: guion por personajes con timecode, tomas limpias en float32, pista guía con compensación de latencia, papelera y respaldo automático.
- **Modo podcast en vivo**: grabación directa a disco, marcadores y 8 pads de sonido.
- **Exportación** WAV 24/16-bit, FLAC o MP3 con normalización a -14/-16/-19/-23/-27 LUFS y limitador.

## Novedades (versión 2.0.0 · 13 de diciembre de 2026)

- **Limpieza de ruido:** nuevo **Expander** (baja el ruido suave sin cortarlo de golpe; umbral y ratio ajustables) y **De-clipper** (repara picos saturados), ambos en la ventana de *Limpieza* y desactivados por defecto.
- **Copias de seguridad con fecha:** al guardar un proyecto se conservan hasta 5 copias `proyecto.vozloca.bak.AAAAMMDD_HHMMSS`, además del `.bak` simple.
- **Menú Ayuda:** *Acerca de VozLoca Studio…* e *Información del sistema y audio*.
- **Generar el .exe corregido:** `CREAR_EXE.bat` usa ahora `VozLoca.spec` (PyInstaller) y verifica que se creó `dist\VozLoca.exe`; incluye `version.txt` con los metadatos de Windows.
- **Rutas:** `paths.py` añade `sessions_dir()` e `icon_path()` y detecta mejor la carpeta de la app dentro del .exe.
- Detalle de cada mejora y áreas de oportunidad: [RESUMEN_MEJORAS.md](RESUMEN_MEJORAS.md) y [CHANGELOG.md](CHANGELOG.md).

Manual completo (español): [LEEME.md](LEEME.md).

## Instalación paso a paso

> **Importante:** VozLoca usa el **micrófono y las bocinas** de tu computadora; no funciona sin una tarjeta de audio. Para transmitir en vivo a Zoom/Discord/OBS necesitas además un cable de audio virtual (ver *Modo podcast*).

### Opción A · Windows 10/11 (la más fácil)

**Paso 1. Instala Python.** Descarga **Python 3.12** de <https://www.python.org/downloads/windows/> (*Windows installer 64-bit*). En la primera pantalla del instalador marca **"Add python.exe to PATH"**. Deja marcada la opción *tcl/tk and IDLE* (viene así por defecto; VozLoca necesita Tkinter). Sirven las versiones 3.11, 3.12 y 3.13.

**Paso 2. Descarga VozLoca.** Abre <https://github.com/deepmappingchiapasmx/voice-distort>, pulsa **Code → Download ZIP** (o <https://github.com/deepmappingchiapasmx/voice-distort/archive/refs/heads/main.zip>) y **extrae** el ZIP en una carpeta fija, por ejemplo `C:\VozLoca`. Con Git: `git clone https://github.com/deepmappingchiapasmx/voice-distort.git`.

**Paso 3. Haz doble clic en `INICIAR.bat`.** La **primera vez** se abre una ventana negra que: busca Python, crea el entorno `.venv`, actualiza pip e instala `numpy`, `scipy`, `sounddevice` y `soundfile` (necesita Internet y tarda de 1 a 3 minutos). **No la cierres** hasta que desaparezca sola; después se abre VozLoca. Las siguientes veces abre directo.

**Paso 4. Verifica.** Debe abrirse la ventana de la captura (barra de menús, controles de audio, lista del guion, forma de onda).

![Ventana principal de VozLoca](docs/capturas/01-ventana-principal.png)

**Paso 5. Si no abre**, haz doble clic en `DIAGNOSTICO.bat`: abre VozLoca mostrando los errores en pantalla. También se guarda `vozloca_error.log` en la misma carpeta (adjúntalo, sin datos personales, al reportar un [issue](https://github.com/deepmappingchiapasmx/voice-distort/issues)).

**Opcional · crear un .exe:** primero abre `INICIAR.bat` una vez y luego haz doble clic en `CREAR_EXE.bat`. Genera `dist\VozLoca.exe` (un solo archivo, PyInstaller, con `VozLoca.spec`). Vuelve a generarlo cuando actualices los archivos. Para un instalador (`setup.exe`) el repositorio incluye `VozLoca_installer.iss` (Inno Setup, `iscc VozLoca_installer.iss`); es un **borrador**: espera una carpeta `dist\VozLoca\` y un `icono.ico` que el repositorio no incluye, así que ajústalo antes de usarlo.

### Opción B · Línea de comandos (Windows, macOS y Linux)

Requisitos: **Python 3.11–3.13 con Tkinter**, Git, y PortAudio en Linux.

| Sistema | Instalar requisitos |
| --- | --- |
| Windows | Python de python.org (incluye Tkinter) |
| macOS | Python de python.org (incluye Tk) o `brew install python@3.12 python-tk@3.12` |
| Debian/Ubuntu | `sudo apt install git python3 python3-venv python3-tk libportaudio2 libsndfile1` |
| Todos (opcional) | **FFmpeg** en el PATH, para cargar video como pista guía y exportar MP3 |

```bash
git clone https://github.com/deepmappingchiapasmx/voice-distort.git
cd voice-distort
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip install -r requirements.txt
.venv/bin/python vozloca.py                   # Windows: .venv\Scripts\python vozloca.py
```

Verifica sin abrir la interfaz:

```bash
.venv/bin/python -m py_compile *.py && .venv/bin/python -c "import dsp, project, editing; print('OK')"
```

> **Verificado en Linux** (Debian 13, Python 3.12, Tk 9, bajo Xvfb): instalación de dependencias, arranque de la ventana y todas las capturas de esta guía. **Windows** (`INICIAR.bat`) está documentado leyendo los scripts. **macOS** no se ha probado. En Linux/macOS algunos símbolos de la interfaz (emoji en botones) pueden verse distintos que en Windows.

## Primeros pasos: tu primer doblaje

**1. Configura el audio** (barra superior). Elige *Tipo* (en Windows deja *WASAPI*), tu *Mic* y tu *Salida*, y pulsa **Encender audio**. Para escucharte sin eco usa audífonos y marca *Monitor*. Si conectas un dispositivo nuevo, pulsa **Refrescar**. *(Evita el micrófono de audífonos Bluetooth: Windows baja la calidad al "modo llamada"; ver `Ayuda → Bluetooth y audio`.)*

**2. Importa o escribe tu guion.** `Archivo → Importar guion (.txt)…` con el formato `PERSONAJE: texto` (hay un ejemplo: [`guion_ejemplo.txt`](guion_ejemplo.txt)). Cada línea aparece en la tabla de la izquierda con su personaje.

![Guion importado](docs/capturas/02-guion-importado.png)

**3. Elige la voz de cada personaje.** Selecciona una línea y usa el menú **Voz:** (86 presets) o las teclas **1–9** para tus favoritas. En la captura, ROBOT usa el preset *Robot*. Cambiar la voz de un personaje cambia **todas** sus tomas (el proceso no es destructivo).

**4. Graba.** Con una línea seleccionada pulsa **R** (nueva toma), **P** pausa, **Esc** detiene. Hay cuenta atrás configurable, *Sonar guía*, *Auto-recortar silencios* y *Avanzar línea al parar*. Otras teclas: **A** seguir grabando, **Shift+R** regrabar, **J** punch-in sobre la selección, **Q** grabación rápida. Cada toma se ve como forma de onda y se puede cortar, fundir, normalizar y limpiar.

![Tomas y forma de onda](docs/capturas/03-tomas-y-voces.png)

> *En las capturas las tomas son audio sintético de demostración generado por código (no es una grabación de una persona).*

**5. Afina la voz.** `Voces → Editar voz del personaje actual…` abre el editor con todas las categorías de presets y 5 pestañas (EQ y dinámica, Tono y formantes, Efectos, Radio/medio, Espacio). Los cambios se oyen en vivo.

![Editor de voz](docs/capturas/04-editor-de-voz.png)

**6. Limpia el ruido.** El botón **Limpieza** (o `Voces → Limpieza de ruido y mejora de voz…`) ofrece reducción de ruido, puerta, de-esser, mejora de voz y nivelación, con puntos de partida listos (*Estándar*, *Estudio*, *Cuarto ruidoso*…).

![Limpieza de ruido](docs/capturas/05-limpieza-de-ruido.png)

**7. Exporta.** Menú **Exportar**: la línea actual, la selección, una pista por línea o el diálogo completo. En *Formato* eliges WAV 24/16-bit, FLAC o MP3 y en *Volumen final* el objetivo (-16 LUFS podcast, -23 TV/radio…). Los archivos se guardan dentro de la carpeta del proyecto.

**8. Procesa archivos por lotes** (`Herramientas → Procesar archivos por lotes…`): agrega WAV/MP3/video, elige voz, limpieza, volumen y formato, y pulsa *Procesar*. La salida va a `Procesados/`.

![Proceso por lotes](docs/capturas/06-proceso-por-lotes.png)

**9. Podcast o directo** (`Grabar → Modo podcast en vivo…`): graba sin límite a disco, pone marcadores (**M**), 8 pads de sonido (**F1–F8**) y voces al aire (**1–9**). Para Zoom/Discord/OBS instala VB-CABLE y elige *CABLE Input* como salida.

![Modo podcast](docs/capturas/07-modo-podcast.png)

Guía completa de funciones y presets: [LEEME.md](LEEME.md).

## Solución de problemas

| Síntoma | Solución |
| --- | --- |
| *"No encontré Python"* en `INICIAR.bat` | Instala Python desde python.org y marca *Add python.exe to PATH*; vuelve a abrir `INICIAR.bat`. |
| `INICIAR.bat` muestra *ERROR instalando librerías* | Sin Internet o proxy. Revisa la conexión y reintenta (el script borra `.venv` incompleto). |
| La ventana se cierra sola | Usa `DIAGNOSTICO.bat` y revisa `vozloca_error.log`. |
| `ModuleNotFoundError: No module named 'tkinter'` | Reinstala Python marcando *tcl/tk*, o en Linux `sudo apt install python3-tk`; en macOS `brew install python-tk`. |
| `OSError: PortAudio library not found` (Linux) | `sudo apt install libportaudio2`. |
| No suena nada / no oigo mi voz | Pulsa **Encender audio**, revisa *Salida*, `Herramientas → Probar salida (tono de prueba)` y `Refrescar`. Si conectaste una bocina con la app abierta, pulsa **Refrescar**. |
| Suena a teléfono o se silencia con audífonos Bluetooth | No uses el micrófono Bluetooth; usa el micrófono del equipo o uno con cable (`Ayuda → Bluetooth y audio`). |
| Eco/retroalimentación | Usa audífonos o baja el volumen; desmarca *Monitor*. |
| Voz muy baja y ruidosa | Sube el volumen de entrada en Windows (*Sonido → Entrada → Propiedades*) hasta zona amarilla y usa *Limpieza*. |
| Se traba el audio | El motor corre en otro proceso y se reinicia solo; también `Herramientas → Reiniciar motor de audio`. |
| MP3 o video no se cargan | Instala **FFmpeg** y agrégalo al PATH (en Windows: `winget install --id Gyan.FFmpeg -e`). |

## English quick start

**VozLoca Studio** is a real-time voice changer and voice-over / dubbing / podcast studio in Python (NumPy, SciPy, Tkinter, sounddevice).

1. **Install Python 3.11–3.13 with Tkinter** (python.org installer includes it; Linux: `sudo apt install python3-tk libportaudio2 libsndfile1`).
2. **Get the code:** `git clone https://github.com/deepmappingchiapasmx/voice-distort.git` (or download the ZIP and extract it).
3. **Windows:** double-click `INICIAR.bat` — first run creates `.venv` and installs dependencies (1–3 min). If it fails, run `DIAGNOSTICO.bat`. **Any OS:** `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python vozloca.py`.
4. In the top bar choose your *Mic* and *Output*, press **Encender audio** (Audio on). Use headphones to avoid feedback.
5. *File → Import script (.txt)* (format `CHARACTER: text`, see `guion_ejemplo.txt`), pick a voice per character (86 presets, keys **1–9**), record with **R**, clean noise with the *Limpieza* button, and export from the **Exportar** menu (WAV/FLAC/MP3, LUFS targets).
6. Optional: FFmpeg on PATH for MP3 export and video guide tracks. The UI and manual ([LEEME.md](LEEME.md)) are in Spanish; an English manual is one of the open good-first-issues.

## Estructura

```
vozloca.py        # interfaz (Tkinter)
dsp.py            # motor DSP: presets, pitch/formantes, limpieza, reverb, dinámica
audio_io.py       # dispositivos de audio (sounddevice)
audio_worker.py   # motor de audio en proceso aparte
project.py        # proyectos, tomas, render y exportación
editing.py        # utilidades de edición de tomas
paths.py          # rutas de datos junto al programa
VozLoca.spec      # especificación de PyInstaller (CREAR_EXE.bat)
version.txt       # metadatos de Windows del .exe
VozLoca_installer.iss  # borrador de instalador (Inno Setup)
RESUMEN_MEJORAS.md     # resumen de las mejoras de la versión 2.0
```

Los proyectos (`Proyectos/`), procesados y presets personales se crean localmente y **no** se versionan.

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
