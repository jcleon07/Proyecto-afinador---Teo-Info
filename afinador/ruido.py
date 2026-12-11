"""Robustez frente al ruido: se suma ruido gaussiano blanco con SNR conocida.

Responde a la observación de la Entrega 1: para comparar "niveles de ruido" no basta
con grabar en un solo ambiente. Aquí se toma cada grabación, se le suma ruido de
potencia controlada y se repite la estimación para varias SNR y varias realizaciones.

    SNR = 10·log10(P_señal / P_ruido),   P_ruido = P_señal · 10^(−SNR/10)

P_señal se mide en el tramo estable que se analiza (después del ataque), que es la
parte que ven los estimadores. El ruido se suma a toda la grabación y se analiza el
mismo tramo que en la señal limpia, para aislar el efecto del ruido sobre el estimador
(sin mezclarlo con fallas de la segmentación).
"""

import numpy as np

from .audio import cargar_wav, preprocesar
from .segmentacion import extraer_segmento
from .estimadores import f0_pico_fft, f0_hps, f0_yin, f0_espectro_promediado
from .evaluacion import error_cents, clasificar_error

PASA_BAJAS_HZ = 2000.0   # filtro previo de "yin_pb": deja f0 y los primeros armónicos


def agregar_ruido(x, snr_db, potencia_senal=None, rng=None):
    """Devuelve x + ruido gaussiano blanco con la SNR pedida (en dB)."""
    rng = np.random.default_rng() if rng is None else rng
    p = np.mean(x ** 2) if potencia_senal is None else potencia_senal
    sigma = np.sqrt(p * 10 ** (-snr_db / 10))
    return x + rng.normal(0.0, sigma, len(x))


def _estimar(x, inicio, N, fs, fmin, fmax):
    seg = x[inicio:inicio + N]
    res = {"fft": f0_pico_fft(seg, fs, fmin, fmax)[0],
           "hps": f0_hps(seg, fs, fmin, fmax)[0],
           "audacity_emul": f0_espectro_promediado(x[inicio:], fs, fmin=fmin, fmax=fmax)[0]}
    for nombre, pb in (("yin", None), ("yin_pb", PASA_BAJAS_HZ)):
        try:
            res[nombre] = f0_yin(seg, fs, fmin, fmax, pasa_bajas_hz=pb)[0]
        except ValueError:
            res[nombre] = float("nan")
    return res


def barrido_snr(ruta, f_referencia, snrs=(30, 20, 10, 5, 0, -5, -10), realizaciones=10,
                duracion=0.5, fmin=60.0, fmax=1500.0, semilla=0):
    """Estima f0 de una grabación con ruido agregado a varias SNR.

    Devuelve una lista de filas: una por (SNR, realización, método), con f0, error
    en cents frente a la referencia y clase de error. La fila con snr_db = inf es la
    grabación sin ruido agregado.
    """
    x, fs = cargar_wav(ruta)
    x = preprocesar(x)
    seg, inicio = extraer_segmento(x, fs, duracion)
    N = len(seg)
    p_senal = float(np.mean(seg ** 2))
    rng = np.random.default_rng(semilla)

    filas = []

    def anotar(snr, r, f0s):
        for m, f in f0s.items():
            e = error_cents(f, f_referencia)
            filas.append({"snr_db": snr, "realizacion": r, "metodo": m, "f0": f,
                          "error_cents": e, "clase": clasificar_error(e)})

    anotar(np.inf, 0, _estimar(x, inicio, N, fs, fmin, fmax))
    for snr in snrs:
        for r in range(realizaciones):
            xr = agregar_ruido(x, snr, p_senal, rng)
            anotar(snr, r, _estimar(xr, inicio, N, fs, fmin, fmax))
    return filas
