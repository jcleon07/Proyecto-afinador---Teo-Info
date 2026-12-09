"""Lectura del afinador para la interfaz.

Toma un tramo de audio (del micrófono o de un archivo) y arma, con las funciones del
paquete `afinador`, lo que se dibuja en pantalla: nota y cents, los tres métodos, los
armónicos y el espectro. Aquí no hay procesamiento de señal propio.
"""

import math

import numpy as np

from afinador import (analizar_archivo, analizar_armonicos, clasificar_error, envolvente_rms,
                      error_cents, espectro, f0_hps, f0_pico_fft, f0_yin, frecuencia_a_nota,
                      preprocesar)

FMIN, FMAX = 60.0, 1500.0          # banda de búsqueda de la propuesta (IV-C)
PISO_DB = -50.0                    # RMS mínimo (dBFS) para aceptar que suena una nota
APERIODICIDAD_MAX = 0.3            # d'(τ) de YIN por encima de esto: no hay periodo claro
ESPECTRO_HZ = (50.0, 5000.0)
ESPECTRO_PUNTOS = 160
ESPECTRO_PISO_DB = -70.0

_SIN_NOTA = {"f0": None, "midi": None, "nota": None, "nota_en": None, "f_nota": None,
             "cents": None, "metodos": None, "armonicos": [], "espectro": None}


def leer_tramo(x, fs, exigir_senal=True):
    """Lectura completa de un tramo de audio.

    La nota que se muestra sale de YIN, igual que en `afinar.py`; el pico de la FFT y
    el HPS se informan al lado, con su relación frente a esa lectura (factor 1 = coincide,
    2 = cayó en el segundo armónico, 0,5 = en la suboctava).

    Con `exigir_senal` (micrófono) el tramo se descarta si es muy débil o si no tiene
    un periodo claro; así el ruido de fondo no mueve la aguja.
    """
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    fs = int(fs)
    rms = float(np.sqrt(np.mean(x ** 2))) if x.size else 0.0
    nivel_db = max(-120.0, 20 * math.log10(rms)) if rms > 0 else -120.0
    lectura = {"activo": False, "nivel_db": round(nivel_db, 1),
               "ventana_s": x.size / fs, "resolucion_hz": fs / x.size if x.size else None,
               **_SIN_NOTA}
    if rms == 0 or (exigir_senal and nivel_db < PISO_DB):
        return lectura

    seg = preprocesar(x)
    try:
        f_yin, info = f0_yin(seg, fs, FMIN, FMAX)
    except ValueError:              # tramo más corto que dos periodos de FMIN
        return lectura
    if not (math.isfinite(f_yin) and f_yin > 0):
        return lectura
    if exigir_senal and info["aperiodicidad"] > APERIODICIDAD_MAX:
        return lectura

    f0s = {"fft": f0_pico_fft(seg, fs, FMIN, FMAX)[0],
           "hps": f0_hps(seg, fs, FMIN, FMAX)[0],
           "yin": f_yin}
    nota = frecuencia_a_nota(f_yin)
    lectura.update({
        "activo": True,
        "f0": round(f_yin, 3),
        "midi": nota["midi"], "nota": nota["nota"], "nota_en": nota["nota_en"],
        "f_nota": round(nota["f_nota"], 4), "cents": round(nota["cents"], 2),
        "metodos": {m: _metodo(f, f_yin) for m, f in f0s.items()},
        "armonicos": _armonicos(seg, fs, f_yin),
        "espectro": _espectro(seg, fs),
    })
    return lectura


def leer_archivo(ruta, duracion=0.5, puntos_onda=480):
    """Lectura de una grabación: el mismo flujo de `afinar.py` más la onda para dibujarla."""
    r = analizar_archivo(ruta, duracion, FMIN, FMAX)
    x, fs, seg, inicio = r["x"], r["fs"], r["segmento"], r["inicio"]
    lectura = leer_tramo(seg, fs, exigir_senal=False)
    t_env, rms = envolvente_rms(x, fs)
    pico = float(rms.max())
    env = np.interp(np.linspace(0, len(x) / fs, puntos_onda), t_env, rms / pico if pico else rms)
    lectura.update({
        "fs": fs,
        "duracion_s": len(x) / fs,
        "tramo": {"inicio_s": inicio / fs, "fin_s": (inicio + len(seg)) / fs},
        "onda": _resumir_onda(x, puntos_onda),
        "envolvente": np.round(env, 3).tolist(),
    })
    return lectura


# ---------------------------------------------------------------------------
# Piezas de la lectura
# ---------------------------------------------------------------------------

def _metodo(f, f_lectura):
    """Estimación de un método y su relación con la lectura (clases de evaluacion.py)."""
    if not (math.isfinite(f) and f > 0):
        return {"f0": None, "nota": None, "cents": None, "factor": None}
    nota = frecuencia_a_nota(f)
    clase = clasificar_error(error_cents(f, f_lectura))
    return {"f0": round(f, 3), "nota": nota["nota"], "cents": round(nota["cents"], 2),
            "factor": _factor(clase)}


def _factor(clase):
    """'correcto' -> 1, 'armónico 2' -> 2, 'subarmónico 2' -> 0,5, otro -> None."""
    if clase == "correcto":
        return 1
    tipo, _, k = clase.partition(" ")
    if tipo == "armónico":
        return int(k)
    if tipo == "subarmónico":
        return 1 / int(k)
    return None


def _armonicos(seg, fs, f0):
    """Picos cercanos a k·f0 con su fracción de potencia (Parseval), listos para dibujar."""
    try:
        arm = analizar_armonicos(seg, fs, f0)
    except ValueError:              # ningún armónico cabe por debajo de fs/2
        return []
    return [{"k": int(k),
             "hz": round(float(arm["frecuencia"][i]), 3),
             "db": round(float(arm["amplitud_rel_db"][i]), 1),
             "fraccion": round(float(arm["fraccion_potencia"][i]), 4),
             "desviacion_cents": round(float(arm["desviacion_cents"][i]), 1)}
            for i, k in enumerate(arm["k"]) if np.isfinite(arm["frecuencia"][i])]


def _espectro(seg, fs):
    """Espectro en dB relativos sobre un eje logarítmico de pocos puntos.

    Cada punto guarda el máximo de su banda, para que los picos no se pierdan al resumir.
    """
    f, mag, _ = espectro(seg, fs, "hann", 4)
    db = 20 * np.log10(mag + 1e-12)
    bordes = np.geomspace(ESPECTRO_HZ[0], min(ESPECTRO_HZ[1], 0.45 * fs), ESPECTRO_PUNTOS + 1)
    centros = np.sqrt(bordes[:-1] * bordes[1:])
    valores = np.interp(centros, f, db)
    i0 = np.searchsorted(f, bordes[:-1])
    i1 = np.searchsorted(f, bordes[1:])
    for j in np.flatnonzero(i1 > i0):
        valores[j] = db[i0[j]:i1[j]].max()
    valores = np.maximum(valores - valores.max(), ESPECTRO_PISO_DB)
    return {"hz": np.round(centros, 2).tolist(), "db": np.round(valores, 1).tolist()}


def _resumir_onda(x, n):
    """Mínimo y máximo de la señal en n tramos iguales (para dibujar la forma de onda)."""
    bordes = np.linspace(0, len(x), n + 1).astype(int)
    minimos, maximos = np.zeros(n), np.zeros(n)
    for i in range(n):
        tramo = x[bordes[i]:bordes[i + 1]]
        if tramo.size:
            minimos[i], maximos[i] = tramo.min(), tramo.max()
    return {"min": np.round(minimos, 3).tolist(), "max": np.round(maximos, 3).tolist()}
