"""Funciones de alto nivel: analizar un archivo y estudiar el tamaño de ventana."""

import numpy as np

from .audio import cargar_wav, preprocesar
from .segmentacion import extraer_segmento
from .estimadores import f0_pico_fft, f0_hps, f0_yin
from .notas import frecuencia_a_nota
from .evaluacion import error_cents

METODOS = ("fft", "hps", "yin")


def estimar_todos(seg, fs, fmin=60.0, fmax=1500.0):
    """Aplica los tres estimadores a un tramo. Devuelve {metodo: f0}."""
    res = {}
    res["fft"], _ = f0_pico_fft(seg, fs, fmin, fmax)
    res["hps"], _ = f0_hps(seg, fs, fmin, fmax)
    try:
        res["yin"], _ = f0_yin(seg, fs, fmin, fmax)
    except ValueError:
        res["yin"] = float("nan")
    return res


def analizar_archivo(ruta, duracion=0.5, fmin=60.0, fmax=1500.0, retardo=0.08):
    """Carga, preprocesa, segmenta y estima f0 con todos los métodos."""
    x, fs = cargar_wav(ruta)
    x = preprocesar(x)
    seg, inicio = extraer_segmento(x, fs, duracion, retardo)
    f0s = estimar_todos(seg, fs, fmin, fmax)
    notas = {m: frecuencia_a_nota(f) for m, f in f0s.items()}
    return {
        "ruta": str(ruta), "x": x, "fs": fs,
        "segmento": seg, "inicio": inicio, "duracion": len(seg) / fs,
        "f0": f0s, "notas": notas,
    }


def estudio_ventanas(x, fs, f_referencia=None, duraciones=(0.1, 0.25, 0.5, 1.0),
                     fmin=60.0, fmax=1500.0, retardo=0.08):
    """Compromiso resolución/duración (Metodología IV-C).

    Para cada duración de tramo calcula f0 por el pico de la FFT con y sin
    interpolación parabólica, la resolución Δf = fs/N y, si se da la referencia,
    el error en cents.
    """
    filas = []
    for T in duraciones:
        seg, _ = extraer_segmento(x, fs, T, retardo)
        if len(seg) < int(0.95 * T * fs):
            continue  # la grabación no alcanza para esta ventana
        f_sin, info = f0_pico_fft(seg, fs, fmin, fmax, relleno=1, interpolar=False)
        f_zp, _ = f0_pico_fft(seg, fs, fmin, fmax, relleno=8, interpolar=False)
        f_con, _ = f0_pico_fft(seg, fs, fmin, fmax, relleno=4, interpolar=True)
        fila = {
            "duracion_s": T,
            "N": len(seg),
            "resolucion_hz": fs / len(seg),
            "f0_sin_interp": f_sin,
            "f0_relleno_ceros": f_zp,
            "f0_parabola": f_con,
        }
        if f_referencia:
            fila["error_sin_interp"] = error_cents(f_sin, f_referencia)
            fila["error_relleno_ceros"] = error_cents(f_zp, f_referencia)
            fila["error_parabola"] = error_cents(f_con, f_referencia)
        filas.append(fila)
    return filas
