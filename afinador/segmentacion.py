"""Detección del ataque con la envolvente RMS y extracción de un tramo estable."""

import numpy as np


def envolvente_rms(x, fs, ventana=0.02, salto=0.005):
    """Envolvente RMS por tramas. Devuelve (t, rms) con t en el centro de cada trama."""
    L = max(1, int(round(ventana * fs)))
    H = max(1, int(round(salto * fs)))
    if len(x) < L:
        return np.array([len(x) / (2 * fs)]), np.array([np.sqrt(np.mean(x ** 2))])
    n_tramas = 1 + (len(x) - L) // H
    idx = np.arange(L)[None, :] + H * np.arange(n_tramas)[:, None]
    rms = np.sqrt(np.mean(x[idx] ** 2, axis=1))
    t = (H * np.arange(n_tramas) + L / 2) / fs
    return t, rms


def extraer_segmento(x, fs, duracion=0.5, retardo=0.08, umbral=0.1):
    """Toma un tramo de `duracion` segundos posterior al ataque de la nota.

    El ataque se ubica en el máximo de la envolvente RMS (primer máximo tras
    superar `umbral`·max). El tramo comienza `retardo` segundos después, para
    excluir el transitorio inicial, cuyo contenido no es armónico.

    Devuelve (segmento, inicio_en_muestras). Si la grabación es corta, el tramo
    se desplaza hacia atrás o se acorta lo necesario.
    """
    N = int(round(duracion * fs))
    t, rms = envolvente_rms(x, fs)
    activo = np.flatnonzero(rms >= umbral * rms.max())
    i0 = activo[0] if activo.size else 0
    # máximo local de la envolvente en los 150 ms siguientes al inicio de actividad
    fin_busqueda = min(len(rms), i0 + max(1, int(0.15 / (t[1] - t[0])) if len(t) > 1 else 1))
    i_pico = i0 + int(np.argmax(rms[i0:fin_busqueda]))
    inicio = int(round((t[i_pico] + retardo) * fs))

    if inicio + N > len(x):
        inicio = max(0, len(x) - N)
    return x[inicio:inicio + N], inicio
