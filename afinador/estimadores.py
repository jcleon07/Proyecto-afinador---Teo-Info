"""Estimadores de la frecuencia fundamental f0.

Dominio de la frecuencia:
- f0_pico_fft            : Método 1 de la propuesta (Hann + relleno con ceros + parábola).
- f0_espectro_promediado : emulación del Método 2 (espectro promediado de Audacity).
- f0_hps                 : producto armónico espectral (referencia para explicar fallas).
Dominio del tiempo:
- f0_yin                 : YIN, función diferencia normalizada (referencia para explicar fallas).
"""

import numpy as np
from scipy.signal import get_window


# ---------------------------------------------------------------------------
# Espectro con ventana y relleno con ceros (ecuación 2)
# ---------------------------------------------------------------------------

def espectro(x, fs, ventana="hann", relleno=4):
    """Espectro de magnitud de un tramo.

    relleno : factor de relleno con ceros; Nfft = siguiente potencia de 2 ≥ relleno·N
              (con relleno = 1 no se rellena: Nfft = N y el espaciado de bins es fs/N).
    El relleno con ceros interpola el espectro (bins más juntos) pero NO mejora la
    resolución real, que sigue siendo Δf = fs/N (depende de la duración del tramo).

    Devuelve (f, mag, info) con mag en escala lineal y amplitudes calibradas de modo
    que una senoide de amplitud A produce un pico de altura ≈ A.
    """
    x = np.asarray(x, dtype=np.float64)
    N = len(x)
    w = get_window(ventana, N, fftbins=True) if ventana else np.ones(N)
    Nfft = N if relleno <= 1 else int(2 ** np.ceil(np.log2(relleno * N)))
    X = np.fft.rfft(x * w, Nfft)
    mag = 2.0 * np.abs(X) / np.sum(w)
    f = np.fft.rfftfreq(Nfft, 1.0 / fs)
    info = {"N": N, "Nfft": Nfft, "resolucion_hz": fs / N, "espaciado_bins_hz": fs / Nfft}
    return f, mag, info


def interpolacion_parabolica(y, k):
    """Ajuste parabólico sobre (y[k-1], y[k], y[k+1]) -> (δ, valor en el vértice).

    δ = ½ (α − γ) / (α − 2β + γ)      (ecuación 3)
    """
    if k <= 0 or k >= len(y) - 1:
        return 0.0, y[k]
    a, b, g = y[k - 1], y[k], y[k + 1]
    den = a - 2 * b + g
    if den == 0:
        return 0.0, b
    d = 0.5 * (a - g) / den
    return d, b - 0.25 * (a - g) * d


# ---------------------------------------------------------------------------
# Método 1: pico de la FFT
# ---------------------------------------------------------------------------

def f0_pico_fft(x, fs, fmin=60.0, fmax=1500.0, relleno=4, interpolar=True, ventana="hann"):
    """f0 = frecuencia del pico de mayor magnitud entre fmin y fmax.

    Es el estimador "ingenuo": si un armónico tiene más energía que la
    fundamental, devuelve 2f0, 3f0, ... (error de 1200, ≈1902 cents, ...).
    """
    f, mag, info = espectro(x, fs, ventana, relleno)
    banda = np.flatnonzero((f >= fmin) & (f <= fmax))
    k = banda[np.argmax(mag[banda])]
    db = 20 * np.log10(mag + 1e-12)
    d, pico_db = interpolacion_parabolica(db, k) if interpolar else (0.0, db[k])
    f0 = (k + d) * fs / info["Nfft"]
    info.update({"bin": int(k), "delta": float(d), "pico_db": float(pico_db)})
    return float(f0), info


# ---------------------------------------------------------------------------
# Emulación del Método 2 (Audacity, "Analizar > Dibujar espectro")
# ---------------------------------------------------------------------------

def f0_espectro_promediado(x, fs, tamano=16384, fmin=60.0, fmax=1500.0):
    """Pico del espectro promediado (Welch), como el analizador de Audacity.

    Audacity divide la selección en bloques de `tamano` puntos con ventana de Hann,
    promedia sus espectros de potencia y muestra el resultado; quien lo usa lee con el
    cursor la frecuencia del pico más alto. Esta función reproduce ese procedimiento
    (bloques con 50 % de solapamiento, pico en [fmin, fmax] refinado con la parábola)
    para tener el Método 2 en el banco sintético y en el barrido de ruido. Con
    grabaciones reales se usa la lectura hecha a mano en Audacity (columna audacity_hz).
    """
    from scipy.signal import welch

    x = np.asarray(x, dtype=np.float64)
    nper = min(tamano, len(x))
    f, P = welch(x, fs, window="hann", nperseg=nper, noverlap=nper // 2, nfft=tamano,
                 scaling="spectrum")
    banda = np.flatnonzero((f >= fmin) & (f <= fmax))
    k = banda[np.argmax(P[banda])]
    d, _ = interpolacion_parabolica(10 * np.log10(P + 1e-20), k)
    return float((k + d) * fs / tamano), {"tamano": tamano, "resolucion_hz": fs / nper}


# ---------------------------------------------------------------------------
# Producto armónico espectral (HPS) - método en el dominio de la frecuencia
# ---------------------------------------------------------------------------

def f0_hps(x, fs, fmin=60.0, fmax=1500.0, n_armonicos=5, relleno=8, ventana="hann"):
    """HPS: multiplica el espectro por sus versiones comprimidas 2, 3, ..., R veces.

    Los armónicos k·f0 se alinean en f0, de modo que el producto tiene su máximo
    en la fundamental aunque esta sea débil o falte ("fundamental ausente").
    """
    f, mag, info = espectro(x, fs, ventana, relleno)
    L = len(mag) // n_armonicos
    log_hps = np.log(mag[:L] + 1e-12)
    for r in range(2, n_armonicos + 1):
        log_hps += np.log(mag[::r][:L] + 1e-12)
    banda = np.flatnonzero((f[:L] >= fmin) & (f[:L] <= fmax))
    k = banda[np.argmax(log_hps[banda])]

    # corrección de octava típica del HPS: si la suboctava tiene un pico casi igual de
    # fuerte en el espectro original, puede que el HPS haya saltado una octava arriba
    k_sub = int(round(k / 2))
    if f[k_sub] >= fmin:
        vec = slice(max(0, k_sub - 2), k_sub + 3)
        if mag[vec].max() > 0.2 * mag[k] and log_hps[vec].max() > log_hps[k] - 2.0:
            k = vec.start + int(np.argmax(log_hps[vec]))

    # refinamiento: parábola sobre el pico del espectro original más cercano a k
    vec = slice(max(1, k - 2), k + 3)
    k_ref = vec.start + int(np.argmax(mag[vec]))
    d, _ = interpolacion_parabolica(20 * np.log10(mag + 1e-12), k_ref)
    f0 = (k_ref + d) * fs / info["Nfft"]
    info.update({"bin": int(k_ref), "n_armonicos": n_armonicos})
    return float(f0), info


# ---------------------------------------------------------------------------
# YIN (de Cheveigné & Kawahara, 2002)
# ---------------------------------------------------------------------------

def f0_yin(x, fs, fmin=60.0, fmax=1500.0, umbral=0.15, trama=0.05, salto=0.0125,
           pasa_bajas_hz=None):
    """YIN por tramas cortas; devuelve la mediana de las estimaciones.

    Trabaja en el dominio del tiempo (busca el periodo T0), por lo que no depende
    de qué armónico tenga más energía. Las tramas son cortas (def. 50 ms, y al menos
    dos periodos de fmin) para que el vibrato no destruya la periodicidad; se
    descartan las tramas más aperiódicas antes de tomar la mediana.

    pasa_bajas_hz : si se da, filtra antes con un Butterworth pasa bajas de orden 6
        (fase cero). El ruido blanco ocupa toda la banda hasta fs/2 y entra completo en
        la función diferencia; el filtro deja solo la banda donde están la fundamental y
        los primeros armónicos, y así sube la SNR efectiva que ve YIN.
    """
    x = np.asarray(x, dtype=np.float64)
    if pasa_bajas_hz:
        from scipy.signal import butter, sosfiltfilt
        x = sosfiltfilt(butter(6, pasa_bajas_hz, fs=fs, output="sos"), x)
    tau_max = int(np.ceil(fs / fmin))
    L = max(int(trama * fs), 2 * tau_max) + tau_max
    if len(x) < L:
        if len(x) <= 2 * tau_max:
            raise ValueError("Tramo demasiado corto para YIN con este fmin.")
        L = len(x)
    H = max(1, int(salto * fs))
    resultados = [_yin_trama(x[i:i + L], fs, fmin, fmax, umbral)
                  for i in range(0, len(x) - L + 1, H)]
    f0s = np.array([r[0] for r in resultados])
    ap = np.array([r[1] for r in resultados])
    buenas = ap <= max(umbral, np.percentile(ap, 50))
    f0 = float(np.median(f0s[buenas]))
    return f0, {"tramas": len(f0s), "tramas_usadas": int(buenas.sum()),
                "aperiodicidad": float(np.median(ap[buenas])),
                "dispersion_cents": float(np.std(1200 * np.log2(f0s[buenas] / f0)))}


def _yin_trama(x, fs, fmin, fmax, umbral):
    """YIN sobre una trama: (f0, aperiodicidad d'(τ) en el mínimo elegido)."""
    tau_min = int(np.floor(fs / fmax))
    tau_max = int(np.ceil(fs / fmin))
    L = len(x)
    W = L - tau_max

    # d(τ) = Σ (x_j − x_{j+τ})² = E1 + E2(τ) − 2 r(τ), calculado con FFT
    n = int(2 ** np.ceil(np.log2(L + W)))
    r = np.fft.irfft(np.fft.rfft(x, n) * np.conj(np.fft.rfft(x[:W], n)), n)[:tau_max + 1]
    cs = np.concatenate(([0.0], np.cumsum(x ** 2)))
    E1 = cs[W]
    tau = np.arange(tau_max + 1)
    E2 = cs[tau + W] - cs[tau]
    d = np.maximum(E1 + E2 - 2 * r, 0.0)

    # d'(τ) = d(τ) · τ / Σ_{j≤τ} d(j)
    dn = np.ones_like(d)
    acum = np.cumsum(d[1:])
    dn[1:] = d[1:] * tau[1:] / np.where(acum > 0, acum, 1.0)

    candidatos = np.flatnonzero(dn[tau_min:] < umbral)
    if candidatos.size:
        t = tau_min + candidatos[0]
        while t + 1 <= tau_max and dn[t + 1] < dn[t]:
            t += 1
    else:
        t = tau_min + int(np.argmin(dn[tau_min:]))

    delta, _ = interpolacion_parabolica(dn, t)
    return fs / (t + delta), float(dn[t])
