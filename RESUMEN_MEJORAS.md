# VozLoca Studio v2.0 — Resumen de Mejoras

Este documento describe las mejoras aplicadas al software distorsionador de voz
VozLoca Studio, las áreas de oportunidad detectadas, las funciones añadidas y
cómo generar el ejecutable e instalador para Windows.

---

## 1. Análisis del software original

**VozLoca Studio** es un estudio de grabación y procesamiento de voz para Windows
construido con Python, tkinter, NumPy, SciPy, sounddevice y soundfile.

### Funcionalidad existente
- Motor de audio en **proceso separado** (multiprocessing): la interfaz nunca se
  congela aunque el motor de audio falle o use Bluetooth.
- Cadena de efectos completa: EQ, compresor, pitch shift, formantes, robot (ring
  mod), delay, chorus, drive, ruido, crackle, bitcrush, pasa-banda, reverb por
  convolución, limitador.
- Reducción de ruido de estudio (Wiener/Ephraim-Malah), puerta adaptativa,
  de-esser, mejorador de voz, nivelador, eliminación de zumbido 50/60 Hz.
- Gestión de proyectos: guion, personajes, tomas, auto-guardado, papelera,
  exportación a WAV/FLAC/MP3 con normalización LUFS (EBU R128).
- Modo podcast en vivo con grabación directa a disco, pads de sonido (F1-F8),
  marcadores y cambio de voz al instante (teclas 1-9).
- 86 presets de voz en 9 categorías (locución, doblaje, radio, telefonía,
  personajes, ciencia ficción, etc.).

### Áreas de oportunidad detectadas
1. **Empaquetado**: el `.bat` original usaba opciones inválidas con PyInstaller
   (`--windowed`, `--name`, `--specpath` junto a un archivo `.spec`). No había
   `version.txt` para metadatos de Windows.
2. **Procesamiento de dinámica**: faltaba un expander (reducir ruido suave sin
   cortarlo) y un de-clipper (reparar picos saturados).
3. **Interfaz de limpieza**: los controles de expander y de-clipper no estaban
   expuestos al usuario.
4. **Seguridad de proyectos**: solo existía un respaldo `.bak`; no había rotación
   de backups con fecha.
5. **Información al usuario**: faltaban diálogos "Acerca de" e "Información del
   sistema".
6. **Rutas en .exe congelado**: la detección de `APP_DIR` en PyInstaller era
   frágil.

---

## 2. Mejoras aplicadas

### a) `dsp.py` — Motor de procesamiento
- **Clase `Expander`**: reduce el nivel de las partes por debajo de un umbral
  (inverso del compresor), útil para bajar el ruido de fondo de forma suave.
- **Clase `DeClipper`**: intenta reparar muestras saturadas (clipping) mediante
  interpolación lineal sobre las muestras no saturadas.
- **Parámetros nuevos** en `CLEAN_PARAMS`: `expand`, `expand_thresh`,
  `expand_ratio`, `declips`, `declips_thresh`.
- **Clase `CleanupChain`**: incluye `Expander` y `DeClipper` en la cadena de
  procesamiento (entre la puerta y el mejorador de voz).
- **`upgrade_cleanup`**: migración segura de ajustes de versiones anteriores,
  incluyendo las nuevas claves.

### b) `vozloca.py` — Interfaz de usuario (tkinter)
- **Ventana de limpieza (`CleanupWindow`)**: controles deslizantes para
  *Expander (umbral y ratio)* y *De-clipper*, con etiquetas de valor en tiempo
  real. Los presets de limpieza cargan estos valores correctamente.
- **Menú Ayuda → Acerca de**: muestra versión, propósito, sistema y Python.
- **Menú Ayuda → Información del sistema y audio**: lista sistema, procesador,
  Python y dispositivos de audio detectados (entrada/salida).
- Corrección de posición de grid en los controles de zumbido eléctrico.

### c) `project.py` — Gestión de proyectos
- **Auto-backup con rotación**: además del `.bak` simple, se guardan hasta 5
  copias con marca de tiempo (`proyecto.vozloca.bak.YYYYMMDD_HHMMSS`).
- Método `_rotate_backups()` llamado tras cada `save()`.

### d) `paths.py` — Rutas de aplicación
- Documentación corregida en docstring (sin caracteres de escape inválidos).
- Funciones `sessions_dir()` y `icon_path()` para rutas organizadas.

### e) `CREAR_EXE.bat` — Generador de ejecutable
- Corregido para usar PyInstaller con archivo `.spec` (sin opciones incompatibles
  como `--windowed`, `--name`, `--specpath`).
- Verifica que `dist\VozLoca.exe` se generó correctamente.
- Instrucciones para crear instalador con Inno Setup.

### f) Archivos nuevos de build/distribución
| Archivo | Propósito |
|---------|-----------|
| `VozLoca.spec` | Especificación de PyInstaller con hidden imports, datos y version info |
| `version.txt` | Metadatos de Windows (nombre, versión, copyright, descripción) |
| `VozLoca_installer.iss` | Script de Inno Setup para crear un instalador profesional `setup.exe` |

---

## 3. Cómo generar el ejecutable (.exe)

### Opción A: Solo el .exe (portable)
1. Asegúrate de haber ejecutado `INICIAR.bat` al menos una vez (instala
   dependencias en `.venv`).
2. Doble clic en **`CREAR_EXE.bat`**.
3. El resultado está en: `dist\VozLoca.exe` (~23 MB, archivo único).

### Opción B: Instalador profesional (setup.exe)
1. Instala **Inno Setup** desde https://jrsoftware.org/is.php
2. Ejecuta en línea de comandos:
   ```
   iscc VozLoca_installer.iss
   ```
3. El instalador se genera en: `installer_output\VozLoca_Setup_v2.0.0.exe`

---

## 4. Estructura final del proyecto

```
Voice_Distort_V1\
├── vozloca.py              # Aplicación principal (mejorada)
├── dsp.py                  # Motor DSP (expander, de-clipper añadidos)
├── project.py              # Gestión de proyectos (auto-backup rotativo)
├── audio_io.py             # Entrada/salida de audio
├── audio_worker.py         # Motor de audio en proceso separado
├── editing.py              # Edición de audio (recortes, fades, etc.)
├── paths.py                # Rutas de aplicación
├── ajustes.json            # Configuración de usuario (local, no se versiona)
├── requirements.txt        # Dependencias Python
├── INICIAR.bat             # Iniciar la aplicación
├── CREAR_EXE.bat           # Generar .exe (actualizado)
├── DIAGNOSTICO.bat         # Diagnosticar problemas
├── LEEME.md                # Documentación de usuario
├── guion_ejemplo.txt       # Guion de ejemplo
├── VozLoca.spec            # Especificación PyInstaller (NUEVO)
├── version.txt             # Metadatos Windows (NUEVO)
├── VozLoca_installer.iss   # Script Inno Setup (NUEVO)
├── RESUMEN_MEJORAS.md      # Este documento (NUEVO)
├── dist\
│   └── VozLoca.exe         # Ejecutable generado (23 MB)
├── build\                  # Archivos temporales de PyInstaller
├── .venv\                  # Entorno virtual Python
├── Proyectos\              # Proyectos guardados
└── Procesados\             # Exportaciones por lotes
```

---

## 5. Mejoras de interfaz gráfica y distribución (v2.0)

### Nuevo sistema de diseño visual
- **Tema oscuro profesional**: paleta de colores coordinada (fondos `#121418`, paneles `#1b1e26`, superficies `#222630`, acento cian `#4fc3f7`).
- **Tipografía unificada**: Segoe UI para la interfaz, Consolas para números y tiempo.
- **Estilos ttk personalizados**: frames, labels, comboboxes, checkbuttons, notebook y botones con colores consistentes y estados hover/pressed.

### Distribución reorganizada
- **Barra de audio superior**: tipo de API, micrófono, salida, latencia, botón encender/apagar, monitor en vivo, medidor de nivel, indicador de salud y acceso rápido a limpieza — todo en dos filas ordenadas.
- **Panel izquierdo (Guion)**: tarjeta dedicada con encabezado, botones + Línea / Importar, tabla de líneas con columnas claras (#, Personaje, Texto, TC guía, Tomas) y botones de acción bajo la tabla.
- **Panel derecho (Estación de grabación/edición)**:
  - Cabecera con personaje y selector de voz.
  - Prompter de texto grande y legible.
  - Opciones de grabación (cuenta atrás, sonar guía, auto-recortar, avanzar línea).
  - Lista de tomas con botones de acción (usar para exportar, etiquetar, importar, duplicar, borrar, papelera).
  - Vista húmeda/seca y etiquetas de selección/info.
  - **Forma de onda más grande** con fondo oscuro y cursor de reproducción visible.
- **Barra de herramientas de edición**: tres filas organizadas (Selección, Procesar, Ver) con botones agrupados lógicamente.
- **Barra de transporte inferior**: controles grandes de grabación (R, P, Esc, espacio), seguimiento, regrabar, punch-in, rápida, podcast, bucle, inicio, y display de tiempo grande.

### Mejoras de usabilidad
- Colores semánticos: verde (audio OK), ámbar (pausa), rojo (grabación/error), cian (reproducción), morado (bucle).
- Medidor de nivel con cambio de color según intensidad (verde → amarillo → rojo).
- Botones del transporte con estilo de consola de estudio (fondo oscuro, colores de acento).
- Tooltips y leyendas claras para cada sección.

---

## 5. Funcionalidades sugeridas para futuras versiones

- **Vista de espectrograma** en la forma de onda (visualización de frecuencia vs tiempo).
- **Asociación de archivos** `.vozloca` en Windows (abrir proyectos con doble clic).
- **Icono personalizado** para el .exe (agregar `icon="icono.ico"` en `VozLoca.spec`).
- **Soporte ASIO** para latencia ultra-baja en interfaces de audio profesionales.
- **VST/VST3 plugin support** para usar efectos externos.
- **Cola de exportación** para procesar múltiples proyectos en segundo plano.
- **Atajos de teclado personalizables** por el usuario.
- **Sincronización de proyectos en la nube** (Dropbox, OneDrive, Google Drive).

---

**Estado**: Todos los cambios están implementados, probados (importación de módulos exitosa) y el .exe se compila correctamente (23 MB, ventana sin consola, metadatos de Windows embebidos).