"""Análisis armónico y de timbre (Metodología IV-F)."""

import numpy as np
from scipy.signal import stft

from .estimadores import espectro, interpolacion_parabolica


# ---------------------------------------------------------------------------
# Perfil armónico: amplitudes, fracción de potencia (Parseval), inarmonicidad
# ---------------------------------------------------------------------------

def analizar_armonicos(x, fs, f0, n_armonicos=10, relleno=8, ancho=0.4):
    """Localiza los picos cercanos a k·f0, k = 1..n_armonicos.

    Para cada k busca el máximo en [k·f0 − ancho·f0, k·f0 + ancho·f0] (permite que
    los parciales del piano queden algo por encima de k·f0) y lo refina con la
    parábola. Las amplitudes quedan calibradas: una senoide de amplitud A da A.

    Parseval: una senoide de amplitud A_k aporta potencia A_k²/2, así que
        fraccion_k = (A_k²/2) / Σ_j (A_j²/2)
    y `fraccion_total_armonicos` compara Σ A_k²/2 con la potencia media de la
    señal calculada en el tiempo, (1/N) Σ x[n]².

    Devuelve un dict con arreglos por armónico y métricas globales de timbre.
    """
    x = np.asarray(x, dtype=np.float64)
    f, mag, info = espectro(x, fs, "hann", relleno)
    db = 20 * np.log10(mag + 1e-12)
    df = fs / info["Nfft"]

    k_arm = np.arange(1, n_armonicos + 1)
    frec = np.full(n_armonicos, np.nan)
    amp = np.full(n_armonicos, np.nan)
    for i, k in enumerate(k_arm):
        lo, hi = (k - ancho) * f0, (k + ancho) * f0
        if hi >= fs / 2:
            break
        idx = np.flatnonzero((f >= lo) & (f <= hi))
        j = idx[np.argmax(mag[idx])]
        d, pico_db = interpolacion_parabolica(db, j)
        frec[i] = (j + d) * df
        amp[i] = 10 ** (pico_db / 20)

    validos = ~np.isnan(amp)
    pot = amp ** 2 / 2
    pot_arm = np.nansum(pot)
    pot_tiempo = np.mean(x ** 2)

    amp_rel_db = 20 * np.log10(amp / np.nanmax(amp))
    f1 = frec[0]
    desv_cents = 1200 * np.log2(frec / (k_arm * f1))

    # inarmonicidad de cuerda rígida: f_k ≈ k f1 sqrt(1 + B k²)/sqrt(1 + B)
    #   => (f_k / (k f1))² − 1 ≈ B (k² − 1)   (ajuste por mínimos cuadrados)
    m = validos & (k_arm > 1)
    if m.sum() >= 2:
        xk = k_arm[m] ** 2 - 1.0
        yk = (frec[m] / (k_arm[m] * f1)) ** 2 - 1.0
        B = float(np.sum(xk * yk) / np.sum(xk ** 2))
    else:
        B = float("nan")

    centroide = float(np.nansum(frec * pot) / pot_arm)
    return {
        "k": k_arm,
        "frecuencia": frec,
        "amplitud": amp,
        "amplitud_rel_db": amp_rel_db,
        "fraccion_potencia": pot / pot_arm,
        "desviacion_cents": desv_cents,
        "potencia_tiempo": float(pot_tiempo),
        "potencia_armonicos": float(pot_arm),
        "fraccion_total_armonicos": float(pot_arm / pot_tiempo),
        "centroide_hz": centroide,
        "centroide_rel": centroide / f1,
        "armonico_dominante": int(k_arm[np.nanargmax(amp)]),
        "inarmonicidad_B": B,
    }


# ---------------------------------------------------------------------------
# Decaimiento temporal de los parciales
# ---------------------------------------------------------------------------

def decaimiento_armonicos(x, fs, f0, n_armonicos=6, ventana=0.1, piso_db=-60):
    """Sigue la amplitud de cada armónico en el tiempo (STFT) y ajusta una recta en dB.

    Devuelve (t, A_db, tasas) con A_db de forma (n_armonicos, n_tramas) y `tasas`
    en dB/s (negativas = el parcial se apaga).
    """
    nper = int(2 ** np.ceil(np.log2(ventana * fs)))
    f, t, Z = stft(x, fs, window="hann", nperseg=nper, noverlap=nper * 3 // 4, nfft=4 * nper)
    M = np.abs(Z)
    A_db = np.full((n_armonicos, len(t)), np.nan)
    for i in range(n_armonicos):
        fk = (i + 1) * f0
        idx = np.flatnonzero(np.abs(f - fk) <= 0.3 * f0)
        if idx.size == 0:
            continue
        A_db[i] = 20 * np.log10(M[idx].max(axis=0) + 1e-12)
    A_db -= np.nanmax(A_db)

    tasas = np.full(n_armonicos, np.nan)
    for i in range(n_armonicos):
        fila = A_db[i]
        if np.all(np.isnan(fila)):
            continue
        i_max = int(np.nanargmax(fila))
        m = (np.arange(len(t)) >= i_max) & (fila > piso_db)
        if m.sum() >= 3:
            tasas[i] = np.polyfit(t[m], fila[m], 1)[0]
    return t, A_db, tasas
