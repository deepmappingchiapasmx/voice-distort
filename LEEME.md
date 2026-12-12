# VozLoca Studio

Estudio para **voz en off, doblaje y diálogos** con voces transformadas en vivo, al estilo de Marc Rebillet (Boss RC-505 + Zoom V6), pero en digital.

## Cómo abrirlo (Windows)

1. Abre la carpeta donde clonaste o descomprimiste el proyecto.
2. Doble clic en **`INICIAR.bat`**.
   - **La primera vez** sale una ventana negra que instala todo (necesita internet y tarda 1–3 minutos). Espera a que termine.
   - Las siguientes veces abre directo.
3. **Si no abre** o se cierra sola, haz doble clic en **`DIAGNOSTICO.bat`**. Abre VozLoca mostrando cualquier error en pantalla. Toma una foto de esa ventana o revisa el archivo `vozloca_error.log` de la misma carpeta.
4. Opcional: `CREAR_EXE.bat` genera `dist\VozLoca\VozLoca.exe`, por si no quieres depender del .bat. Vuelve a crearlo cada vez que actualices los archivos.

**Todo se guarda en esta misma carpeta:** tus proyectos en `Proyectos\`, los archivos procesados por lotes en `Procesados\` y tus presets en `mis_presets.json`.

## Por qué ya no se traba
El audio corre en un **proceso aparte** (el "motor de audio"). Aunque el efecto sea pesado o el Bluetooth falle, la ventana no se congela. Si el motor deja de responder, VozLoca lo **reinicia solo** y reabre tus aparatos; el indicador de la barra de Audio se pone naranja mientras tanto. También puedes forzarlo en *Herramientas → Reiniciar motor de audio*.

## Audio y Bluetooth (léelo si algo no suena)
- **¿Conectaste una bocina o audífonos con la app abierta?** Pulsa **🔄 Refrescar** en la barra de Audio y elígelos en *Salida*.
- **¿No se oye nada?** Usa *Herramientas → Probar salida*. Si el tono no suena, cambia *Tipo* a **MME** y vuelve a encender el audio.
- **Bocina o audífonos Bluetooth:** funcionan perfecto para **reproducir**. Al elegirlos, la latencia se pone sola en *Alta (Bluetooth)*. Para **escucharte en vivo mientras grabas**, mejor usa audífonos con cable: el Bluetooth siempre trae 150–300 ms de retraso.
- **No uses el micrófono de unos audífonos Bluetooth.** Windows los pasa a "modo llamada", baja la calidad a la de un teléfono y puede silenciar la bocina. Usa el micrófono de la laptop o uno USB.
- **Si la bocina se desconecta,** el indicador se pone rojo y VozLoca intenta reconectarse sola. Al volver a encenderla, pulsa **🔄 Refrescar**.
- **Monitor:** si sólo quieres grabar y escuchar después, desactiva *Monitor*. Es lo más estable con Bluetooth.
- El micrófono y la salida ahora funcionan por separado: si el micrófono falla, puedes seguir reproduciendo y editando.


## Flujo de trabajo (estudio de locución y doblaje)

1. **Proyecto.** *Archivo → Nuevo proyecto* te pide un nombre (por ejemplo «Podcast ep 12»).
   - Al abrir VozLoca se carga el último proyecto en el que trabajaste. También están *Proyectos recientes* y *Renombrar proyecto*.
   - **Todo se guarda solo** después de cada grabación, borrado, edición o etiqueta. Arriba a la derecha verás «💾 Guardado hh:mm:ss».
   - No se crean carpetas vacías: un proyecto nuevo aparece en disco hasta que grabas.
2. **Guion.** Escribe líneas con *+ Línea* o importa un `.txt` con este formato:
   ```
   [00:00:12.5] NARRADOR: Había una vez...
   ROBOT: Soy el robot.
   ```
3. **Voz.** Elige la voz en el menú **Voz:** (86 voces en 9 categorías), en **🎛 Editar voz…** o con las teclas **1-9**.
4. **Grabar.** Usa la barra grande de arriba:

   | Botón | Tecla | Qué hace |
   |---|---|---|
   | ⏺ GRABAR | R | Graba una **toma nueva** (R otra vez para parar) |
   | ⏸ PAUSA | P | Pausa la grabación sin cortar la toma; P de nuevo continúa |
   | ⏹ DETENER | Esc | Para la grabación o la reproducción |
   | ➕ SEGUIR | A | **Sigue grabando** al final de la toma actual |
   | ↻ REGRABAR | Shift+R | **Reemplaza** la toma actual (Ctrl+Z recupera la anterior) |
   | ✂ PUNCH-IN | J | Regraba **sólo la parte seleccionada**: suena 2 s antes y grabas encima |
   | ⚡ RÁPIDA | Q | Crea una línea nueva y empieza a grabar al instante |
   | 🎙 PODCAST | — | Abre el modo en vivo |

   El reloj grande muestra el tiempo de grabación (rojo), la pausa (ámbar) o la posición de reproducción (verde).
5. **Tomas.** Cada intento queda como una toma:
   - **✎ Etiquetar** (o doble clic): nombre, calificación ★ a ★★★★★ y una nota.
   - **★ Usar para exportar** marca con ▶ la toma que se exporta.
   - **🗑 Borrar** manda la toma a la **♻ Papelera**, desde donde se puede restaurar. Los nombres de archivo nunca se repiten.
6. **Editar.** Arrastra sobre la forma de onda para seleccionar. Tienes cortar, copiar, pegar, borrar, recortar, silenciar, insertar silencio, invertir, fades, ganancia, normalizar, deshacer y rehacer, y zoom.
7. **Exportar.** En el menú *Exportar* eliges el **Formato** y el **Volumen final**:
   - Formatos: **WAV 24-bit**, **WAV 16-bit**, **FLAC** o **MP3**.
   - Volumen final: **-16 LUFS** (podcast, Spotify, YouTube), -14 (streaming), -19 (podcast mono), **-23 (TV y radio, EBU R128)**, -27 (doblaje cine) o pico -1 dBFS. Un limitador evita que algo pase de -1 dBFS.
   - Los archivos llevan el nombre del proyecto, el número, el personaje, la etiqueta y el texto, y van etiquetados por dentro (título = texto, artista = personaje, álbum = proyecto).
   - *Herramientas → Medir volumen* te dice los LUFS de una toma.

### Si algo falla al guardar o cerrar
- Al abrir un proyecto, VozLoca lo **revisa solo**:
  - Rescata tomas grabadas que no alcanzaron a guardarse.
  - Corrige duraciones que no coinciden.
  - Registra en la papelera tomas borradas con versiones anteriores, para que puedas restaurarlas.
- Si el archivo del proyecto se daña, lo abre desde su respaldo automático (`proyecto.vozloca.bak`).

## 🎙 Podcast en vivo
*Grabar → Modo podcast en vivo* (o el botón 🎙 PODCAST):
- **🔴 Iniciar sesión:** graba todo **directo a disco**, sin límite de duración, en `Proyectos\<proyecto>\sesiones\<fecha>\`. Se guardan dos archivos: `programa.wav` (lo que sale al aire, con efectos y pads) y `voz_limpia.wav` (el micrófono sin procesar, para re-editar).
- **📍 Marcador (M):** apunta momentos clave en `marcadores.txt`, para editar después.
- **8 pads de sonido (F1–F8):** asigna con clic derecho cortinillas, aplausos o jingles; se recuerdan para la próxima vez.
- **Voz al aire (1–9)** y **limpieza al aire** con un clic.
- **Para transmitir por Zoom, Discord u OBS:** instala VB-CABLE (gratis), elige como *Salida* «CABLE Input», y en la otra app usa como micrófono «CABLE Output».

## Voces (86 presets en 9 categorías)

**Motor de alta calidad.** Las voces humanas usan un vocoder con bloqueo de fase, que mueve el **tono** y los **formantes** (el "tamaño de la garganta") por separado. Así, una voz masculina subida suena a mujer y no a ardilla. En las pruebas deja menos de la mitad de "trémolo" metálico que el método clásico. Las voces estilo RC-505 usan a propósito el motor clásico, por su sonido característico. En *Editar voz → Tono y formantes* puedes cambiar *Calidad* y *Aire/respiración*.

**Cambio de género:**
- **Hombre → Mujer:** tono +7 y formantes +3.2 (+20 %). Además quita pecho, suma brillo y un poco de aire. Lleva una voz de 120 Hz a unos 180 Hz.
- **Mujer → Hombre:** tono -4 y formantes -2.8, con +4 dB de pecho.
- Si una voz suena "ardilla", baja el tono y sube los formantes. Si suena a "hombre agudo", sube los formantes o el aire.

**Reverb realista:** los espacios (cabina, baño, auto, auditorio, catedral, estadio…) usan reverb por convolución, que suena a un cuarto de verdad y no metálica.

**Locución profesional:** Natural (EQ + compresor) · Locutor de estudio (cálido) · Locutor radio FM · Locutora radio FM (voz femenina) · Voz comercial / spot publicitario · Narrador de documental · Narrador de tráiler (épico) · Locutor deportivo (estadio) · Presentador de noticias TV · Podcast íntimo · Audiolibro / narrador neutro · ASMR / susurro cercano

**Voces femeninas:** Hombre → Mujer · Hombre → Mujer joven · Hombre → Mujer adulta (grave) · Hombre → Mujer suave (susurrada) · Hombre → Locutora de radio · Hombre → Chica adolescente · Hombre → Abuela · Mujer → más dulce · Mujer → más aguda · Mujer → más grave (contralto)

**Voces masculinas:** Hombre → más grave (barítono) · Hombre muy profundo (bajo) · Locutor grave de radio · Hombre joven · Chico adolescente · Mujer → Hombre · Mujer → Hombre grave · Voz rasposa / ronca · Anciano · Gigante

**Niños:** Niño (desde voz de hombre) · Niña (desde voz de hombre) · Niño / niña (desde voz de mujer) · Bebé de caricatura

**Doblaje y caricaturas:** Héroe épico · Villano elegante · Narrador de cuentos · Pato / caricatura nasal · Ogro · Bruja · Hada · Duende / gnomo · Zombi · Demonio · Fantasma · Voz de Dios (catedral)

**Radio, teléfono y medios:** Radio antigua AM (años 40) · Radio mal sintonizada · Radio FM en el auto · Teléfono fijo · Celular / videollamada · Walkie-talkie / radio policía · Piloto de avión / intercomunicador · Transmisión desde el espacio · Megáfono · Altavoz de aeropuerto / estación · Tocadiscos / gramófono · Bocina pequeña / laptop · Juguete parlante · Noticiero de guerra (1940)

**Espacios y ambientes:** Cabina de locución (seca) · Cuarto pequeño · Sala / living · Baño · Dentro de un auto · Auditorio / teatro · Iglesia / catedral · Estadio · Cueva · Bajo el agua

**Ciencia ficción y robots:** Robot · Robot clásico años 50 · Asistente virtual / IA femenina · Cyborg · Invasor alien (ring mod) · Alien · Holograma · Computadora retro

**Personajes (estilo RC-505):** Voz aguda ("woman voice" RC-505) · Voz grave (villano) · Ardilla (+12) · Monstruo (-12) · Doble octava abajo · Textura granular

**Mis presets.** Ajusta una voz y pulsa *💾 Guardar como mi preset*. Se guarda en `mis_presets.json`.

## 🧹 Limpieza de ruido y mejora de voz (calidad estudio)
Ábrela con el botón **🧹 Limpieza** de la barra de audio. Se aplica en vivo, al escuchar y al exportar.

- **Supresión de ruido de estudio:** usa un filtro de Wiener con estimación "decision-directed", que casi no deja el ruido de "burbujas". En las pausas baja el ruido todavía más.
- **Perfil automático por toma (activo por defecto):** aprende la "huella" del ruido de las pausas de cada grabación, como hacen las herramientas profesionales. También puedes enseñarle a mano: selecciona un tramo sin voz y pulsa *Aprender ruido*.
- **Silenciar pausas:** una puerta adaptativa que aprende tu nivel, así no corta la voz aunque grabes bajito.
- **Quitar zumbido** de 60 Hz (México y EUA) o 50 Hz, **de-esser**, **mejorar voz** y **nivelar volumen**.

| Punto de partida | Para qué |
|---|---|
| Estudio — máxima limpieza | Voz lo más limpia posible |
| Estándar (recomendado) | Uso diario |
| Suave | Cuarto silencioso |
| Cuarto ruidoso / ventilador / A.C. | Ruido constante fuerte |
| Celular / grabación lejana | Grabaciones de baja calidad |
| Podcast / locución | Voz hablada para publicar |
| Sólo nivelar y pulir | Sin quitar ruido |

En pruebas con una grabación real: la separación entre voz y ruido de fondo subió de **22 dB a 46–55 dB**, y el timbre de la voz se conservó (correlación espectral 0.95).

**Consejo de grabación:** si tu micrófono entra bajito (por ejemplo, alrededor de -37 dB). Sube su volumen en *Configuración de sonido de Windows → Entrada → Propiedades* hasta que el medidor llegue a la zona amarilla cuando hablas fuerte. Así la limpieza trabaja mucho mejor.

## Doblaje con pista guía
*Archivo → Cargar pista guía* acepta el audio del video original, o directamente el video si tienes ffmpeg instalado.
Al grabar una línea con timecode, la guía suena desde unos segundos antes para que entres a tiempo. La **latencia se compensa automáticamente** para que la toma quede sincronizada.

## Es no destructivo
Las tomas se guardan **limpias** (sin efecto, float 32-bit) en `tomas/`. La voz del personaje se aplica al escuchar y al exportar, así que puedes cambiar la voz de un personaje después de grabar y todas sus tomas cambian. Las tomas borradas van a la carpeta `papelera/` del proyecto.

## Atajos de teclado
| Tecla | Acción |
|---|---|
| R | Grabar nueva toma / parar |
| P | Pausa / continuar grabación |
| Esc | Detener todo |
| A | Seguir grabando al final de la toma |
| Shift+R | Regrabar (reemplazar la toma actual) |
| J | Punch-in sobre la selección |
| Q | Grabación rápida (línea nueva + grabar) |
| Espacio | Reproducir / parar |
| Inicio · L | Ir al principio · bucle |
| 1–9 | Voces favoritas |
| Ctrl+X / C / V · Supr | Cortar / copiar / pegar · borrar selección |
| Ctrl+Z / Ctrl+Y · Ctrl+A | Deshacer / rehacer · seleccionar todo |
| Ctrl+S / O / N / I | Guardar / abrir / nuevo / importar audio |
| F1–F8 · M | Pads de sonido · marcador (modo podcast) |
| Rueda / Shift+Rueda | Zoom / desplazar |

## Latencia
Elige el micrófono y la salida del tipo **[Windows WASAPI]** para tener la menor latencia. Si no abre, prueba ambos en **[MME]** y configura tu interfaz a 48 kHz en *Configuración de sonido de Windows*.
