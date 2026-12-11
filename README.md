# Afinador digital basado en análisis espectral

Proyecto final de Teoría de la Información y Sistemas de Comunicación (UNAL, 2026-2).
Implementa la metodología de la propuesta (Entrega 1).

## Instalación

```bash
pip install -r requirements.txt
```

(`soundfile` es opcional: si no está instalado, se usa `scipy.io.wavfile`.)

## Estructura

```
afinador/                 paquete
  audio.py                lectura WAV, mono, quitar DC, normalizar a ±1        (IV-B)
  segmentacion.py         envolvente RMS, ataque y tramo estable              (IV-B)
  estimadores.py          pico FFT (Hann + ceros + parábola), HPS, YIN         (IV-C, III-E)
  notas.py                nota temperada más cercana y cents, ec. (4) y (5)    (III-D)
  armonicos.py            picos k·f0, Parseval, inarmonicidad, decaimiento     (IV-F)
  evaluacion.py           error vs celular, clasificación de fallas, MAE        (IV-E)
  ruido.py                AWGN con SNR conocida y barrido de SNR
  analisis.py             análisis de un archivo, estudio de ventanas          (IV-C)
  graficas.py             figuras para el artículo
afinar.py                 afinar un solo archivo (con indicador tipo aguja)
procesar_banco.py         procesar todo el banco y evaluar contra el celular
comparar_timbre.py        comparar el timbre de dos instrumentos en la misma nota
robustez_ruido.py         barrido de ruido gaussiano con SNR conocida (30 a −15 dB)
articulo/                 script que genera las figuras del artículo final
generar_sinteticos.py     banco de prueba sintético (para probar sin grabar)
datos/registro_plantilla.csv
interfaz/                 afinador con interfaz gráfica (ver «Interfaz»)
  lectura.py              arma la lectura en pantalla con las funciones de afinador/
  servidor.py             servidor local, solo biblioteca estándar
  web/                    la pantalla: HTML, CSS y JavaScript sin dependencias
  pruebas/                pruebas de la lectura y del servidor
```

## Prueba rápida (sin grabaciones)

```bash
python generar_sinteticos.py
python procesar_banco.py datos/registro_sintetico.csv --salida resultados_sinteticos
python comparar_timbre.py datos/sinteticos/timbre_guitarra_La3.wav datos/sinteticos/timbre_piano_La3.wav --etiquetas Guitarra Piano
python afinar.py datos/sinteticos/guitarra_desafinada_Mi2_-35c.wav --graficar
python robustez_ruido.py datos/registro_sintetico.csv --salida resultados_sinteticos
python articulo/figuras_articulo.py resultados_sinteticos articulo/fig
```

`procesar_banco.py --emular-audacity` agrega el Método 2 emulado (espectro promediado tipo
Audacity). Con grabaciones reales se usa la lectura hecha a mano (`audacity_hz`).

## Robustez frente al ruido

`robustez_ruido.py` suma ruido gaussiano blanco a cada grabación del registro con SNR
conocida (medida sobre el tramo analizado), con 10 realizaciones por nivel, y reporta la
tasa de acierto y el MAE de cada método por SNR (`ruido.csv`, `ruido_resumen.csv`,
`ruido_acierto.png`). Incluye la variante `yin_pb`: YIN con pasa bajas de 2 kHz.

## Interfaz

```bash
python -m interfaz
```

Abre el afinador en una ventana propia (Edge o Chrome; si no hay ninguno, en el navegador
predeterminado). No instala nada nuevo: el servidor usa solo la biblioteca estándar y llama a
las funciones de `afinador/` sin modificarlas, así que lo que se ve en pantalla es lo mismo
que calculan `afinar.py` y `procesar_banco.py`.

- **En vivo**: escucha el micrófono y analiza los últimos 0,35 s unas diez veces por
  segundo. La aguja sigue a YIN, igual que `afinar.py`, y marca «Afinado» dentro de ±5 cents.
  Solo muestra una nota si el nivel supera −50 dBFS y la aperiodicidad de YIN es menor que 0,3.
- **Archivo**: analiza un WAV con `analizar_archivo` (tramo estable después del ataque).
  Se puede arrastrar a la ventana, elegirlo o tomarlo de `grabaciones/` y `datos/sinteticos/`.
- **Abajo**: el espectro del tramo con los armónicos k·f0 y la f0 de cada método. La marca
  dice si coincide con YIN (✓), si cayó en un armónico (×2, ×3…), en un subarmónico (÷2…) o
  en otra parte (≠).

Opciones: `--puerto 8765` y `--sin-ventana` (solo imprime la dirección). Las pruebas se
corren con `python -m unittest discover -s interfaz/pruebas -t .`

## Flujo con las grabaciones reales

1. **Grabar** cada nota en WAV mono, 16 bits, 44,1 kHz, de 2 a 3 s (Audacity o la
   grabadora del celular). Desactivar la supresión de ruido. Mientras suena, anotar la
   lectura del afinador del celular: nota, Hz y cents.
2. **Medir con Audacity** (Método 2): `Analizar > Dibujar espectro`, ventana Hann, tamaño
   de 8192 a 65536. Leer con el cursor la frecuencia del pico principal.
3. **Llenar el registro**: copiar `datos/registro_plantilla.csv` a `datos/registro.csv`,
   con una fila por archivo. Las columnas `celular_hz` y `audacity_hz` son las que se usan
   para calcular el error.
4. **Procesar**:
   ```bash
   python procesar_banco.py datos/registro.csv
   python comparar_timbre.py grabaciones/guitarra_La3.wav grabaciones/piano_La3.wav --etiquetas Guitarra Piano
   ```

### Qué genera `procesar_banco.py`

| Archivo | Contenido | Objetivo |
|---|---|---|
| `resultados.csv` | f0, nota, cents, error y clase de error por método | 2, 3, 4 |
| `resumen.csv`, `resumen_registro.csv` | MAE y error máximo por instrumento y por registro, con y sin errores de armónico | 4 |
| `ventanas.csv`, `figuras/*_ventanas.png` | 0,1 / 0,25 / 0,5 / 1 s: Δf, error sin interpolar, con relleno, con parábola | 2 |
| `figuras/*_espectro.png` | espectro con las estimaciones y los armónicos marcados | 5, 6 |
| `figuras/*_onda.png` | señal, envolvente RMS y tramo analizado | preproceso |
| `armonicos.csv` | amplitud en dB, fracción de potencia (Parseval) y desviación de k·f0 | 6 |
| `errores_por_archivo.png` | error de cada método con las líneas de 2f0, 3f0, 4f0 | 5 |

Clases de error: `correcto` (|e| < 50 cents), `armónico k` (e ≈ 1200·log2 k: 1200, 1902,
2400…) y `subarmónico k`.

## Métodos

- **Pico de la FFT** (Método 1, el de la propuesta): ventana de Hann, relleno con ceros ×4,
  máximo entre 60 y 1500 Hz e interpolación parabólica en dB, ec. (3).
- **HPS** (dominio de la frecuencia) y **YIN** (dominio del tiempo): la propuesta los menciona como referencia conceptual. Están
  implementados para mostrar *por qué* falla el pico de la FFT y cómo se corrige. El
  indicador de `afinar.py` usa YIN.

## Resultados con el banco sintético (para validar el código)

- **Pico FFT**: falla con error de armónico 2 (+1200 cents) en las tres cuerdas graves de
  la guitarra. Esto pasa porque la respuesta del micrófono atenúa la fundamental. También
  falla en todas las notas de voz, donde gana el armónico más cercano al formante (k = 2, 5, 7),
  y en la fundamental ausente. Cuando acierta, el error es menor de 1 cent.
- **HPS**: corrige la guitarra. Falla en la fundamental ausente y en la voz grave (La2).
- **YIN**: acierta las 23 notas. En el piano queda unos 13 cents alto porque la
  inarmonicidad (parciales por encima de k·f0) acorta el periodo aparente. Esto sirve como
  punto de discusión.
- **Ventanas**: sin relleno ni interpolación, el error máximo es de 21 cents con 0,1 s
  (Δf = 10 Hz) y de 2,5 cents con 1 s. Con relleno ×8 baja a 5 y 0,7 cents. Con la parábola
  queda en unos 0,5 cents para todas las duraciones. Además, sin relleno, en una nota por
  duración (0,1, 0,25 y 0,5 s) ganó el 2.º armónico (+1200 cents): si la fundamental cae entre dos bins, su pico se ve
  más bajo (pérdida por *scalloping*). El relleno con ceros solo interpola el espectro: no
  cambia la resolución real fs/N.

Las cifras con grabaciones reales serán otras. Lo sintético solo sirve para verificar que
cada etapa hace lo que debe.
