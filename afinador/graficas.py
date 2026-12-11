"""Figuras para el artículo (PNG, Matplotlib)."""

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.signal import spectrogram

from .estimadores import espectro
from .segmentacion import envolvente_rms
from .notas import frecuencia_a_nota

# Paleta categórica en orden fijo (validada para daltonismo)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
COLOR_METODO = {"fft": SERIES[0], "hps": SERIES[1], "yin": SERIES[2],
                "audacity": SERIES[3], "audacity_emul": SERIES[3], "yin_pb": SERIES[6], "celular": "#191919"}
ETIQUETA = {"fft": "Pico FFT", "hps": "HPS", "yin": "YIN",
            "audacity": "Audacity", "audacity_emul": "Audacity (emulado)", "yin_pb": "YIN + pasa bajas 2 kHz",
            "celular": "Celular (ref.)"}

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 200, "savefig.bbox": "tight",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#666666", "axes.labelcolor": "#191919",
    "xtick.color": "#666666", "ytick.color": "#666666",
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
    "lines.linewidth": 1.4, "font.size": 9, "legend.frameon": False,
})


def _guardar(fig, ruta):
    if ruta:
        fig.savefig(ruta)
        plt.close(fig)
    return fig


# ---------------------------------------------------------------------------
# Forma de onda, envolvente y tramo analizado
# ---------------------------------------------------------------------------

def graficar_preproceso(x, fs, inicio, N, titulo="", ruta=None):
    t = np.arange(len(x)) / fs
    te, rms = envolvente_rms(x, fs)
    fig, ax = plt.subplots(figsize=(7, 2.6))
    ax.plot(t, x, color="#9c9c9c", lw=0.5, label="Señal")
    ax.plot(te, rms / rms.max(), color=SERIES[0], lw=2, label="Envolvente RMS (norm.)")
    ax.axvspan(inicio / fs, (inicio + N) / fs, color=SERIES[3], alpha=0.25, label="Tramo analizado")
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("Amplitud")
    ax.set_title(titulo)
    ax.legend(loc="upper right", ncol=3)
    return _guardar(fig, ruta)


# ---------------------------------------------------------------------------
# Espectro con las estimaciones y los armónicos
# ---------------------------------------------------------------------------

def graficar_espectro(seg, fs, f0s, armonicos=None, f_ref=None, fmax=None, titulo="", ruta=None):
    f, mag, info = espectro(seg, fs, "hann", 4)
    db = 20 * np.log10(mag / mag.max() + 1e-9)
    if fmax is None:
        base = f_ref or np.nanmedian(list(f0s.values()))
        fmax = min(fs / 2, 11 * base)
    m = f <= fmax
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.plot(f[m], db[m], color="#666666", lw=0.9)
    if armonicos is not None:
        ok = ~np.isnan(armonicos["frecuencia"])
        ax.plot(armonicos["frecuencia"][ok],
                20 * np.log10(armonicos["amplitud"][ok] / mag.max()),
                "o", ms=5, mfc="white", mec="#191919", label="Armónicos k·f0")
    for met, f0 in f0s.items():
        if f0 and np.isfinite(f0):
            nota = frecuencia_a_nota(f0)
            ax.axvline(f0, color=COLOR_METODO.get(met, SERIES[4]), lw=2, ls="--",
                       label=f"{ETIQUETA.get(met, met)}: {f0:.2f} Hz ({nota['nota']}, {nota['cents']:+.0f} c)")
    if f_ref:
        ax.axvline(f_ref, color="#191919", lw=1, label=f"Referencia: {f_ref:.2f} Hz")
    ax.set_xlim(0, fmax)
    ax.set_ylim(-80, 3)
    ax.set_xlabel("Frecuencia (Hz)")
    ax.set_ylabel("Magnitud (dB rel.)")
    ax.set_title(f"{titulo}   [N = {info['N']}, Δf = {info['resolucion_hz']:.2f} Hz]")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=7.5)
    return _guardar(fig, ruta)


# ---------------------------------------------------------------------------
# Estudio de tamaño de ventana
# ---------------------------------------------------------------------------

def graficar_ventanas(filas, titulo="", ruta=None):
    T = [r["duracion_s"] for r in filas]
    fig, axs = plt.subplots(1, 2, figsize=(7.5, 2.8))
    axs[0].plot(T, [r["resolucion_hz"] for r in filas], "o-", color=SERIES[0], ms=6)
    axs[0].set_xlabel("Duración del tramo (s)")
    axs[0].set_ylabel("Δf = fs/N (Hz)")
    axs[0].set_title("Resolución")
    if "error_parabola" in filas[0]:
        for clave, lab, c in [("error_sin_interp", "Sin interpolar", SERIES[1]),
                              ("error_relleno_ceros", "Relleno ×8", SERIES[3]),
                              ("error_parabola", "Relleno ×4 + parábola", SERIES[0])]:
            axs[1].plot(T, [abs(r[clave]) for r in filas], "o-", color=c, ms=6, label=lab)
        axs[1].set_yscale("log")
        axs[1].set_xlabel("Duración del tramo (s)")
        axs[1].set_ylabel("|error| (cents)")
        axs[1].set_title("Error frente a la referencia")
        axs[1].legend(fontsize=7.5)
    else:
        axs[1].axis("off")
    fig.suptitle(titulo)
    fig.tight_layout()
    return _guardar(fig, ruta)


# ---------------------------------------------------------------------------
# Timbre: perfiles armónicos de varios instrumentos en la misma nota
# ---------------------------------------------------------------------------

def graficar_timbre(perfiles, titulo="", ruta=None):
    """perfiles: {etiqueta: dict de analizar_armonicos}."""
    n = len(perfiles)
    ancho = 0.8 / n
    fig, axs = plt.subplots(1, 3, figsize=(11, 3))
    for i, (lab, p) in enumerate(perfiles.items()):
        k = p["k"]
        c = SERIES[i]
        axs[0].bar(k + (i - (n - 1) / 2) * ancho, p["amplitud_rel_db"] + 80, bottom=-80,
                   width=ancho * 0.9, color=c, label=lab)
        axs[1].bar(k + (i - (n - 1) / 2) * ancho, 100 * p["fraccion_potencia"],
                   width=ancho * 0.9, color=c, label=lab)
        axs[2].plot(k, p["desviacion_cents"], "o-", color=c, ms=6,
                    label=f"{lab} (B = {p['inarmonicidad_B']:.1e})")
    axs[0].set_ylim(-80, 3)
    axs[0].set_ylabel("Amplitud relativa (dB)")
    axs[1].set_ylabel("Fracción de potencia (%)")
    axs[2].set_ylabel("Desviación de k·f1 (cents)")
    axs[2].axhline(0, color="#666666", lw=0.8)
    for ax in axs:
        ax.set_xlabel("Armónico k")
        ax.set_xticks(range(1, len(next(iter(perfiles.values()))["k"]) + 1))
        ax.legend(fontsize=7.5)
    axs[0].set_title("Perfil armónico")
    axs[1].set_title("Parseval: potencia por armónico")
    axs[2].set_title("Inarmonicidad")
    fig.suptitle(titulo)
    fig.tight_layout()
    return _guardar(fig, ruta)


def graficar_decaimiento(curvas, titulo="", ruta=None):
    """curvas: {etiqueta: (t, A_db, tasas)} -> un panel por instrumento."""
    fig, axs = plt.subplots(1, len(curvas), figsize=(5 * len(curvas), 2.8), sharey=True, squeeze=False)
    for ax, (lab, (t, A, tasas)) in zip(axs[0], curvas.items()):
        for i in range(A.shape[0]):
            ax.plot(t, A[i], color=SERIES[i % len(SERIES)], label=f"k={i + 1} ({tasas[i]:.0f} dB/s)")
        ax.set_ylim(-70, 3)
        ax.set_xlabel("Tiempo (s)")
        ax.set_title(lab)
        ax.legend(fontsize=7, ncol=2)
    axs[0][0].set_ylabel("Amplitud (dB rel.)")
    fig.suptitle(titulo)
    fig.tight_layout()
    return _guardar(fig, ruta)


def graficar_espectrograma(x, fs, fmax=3000, titulo="", ruta=None):
    nper = 4096 if fs >= 32000 else 2048
    f, t, S = spectrogram(x, fs, window="hann", nperseg=nper, noverlap=nper * 7 // 8)
    m = f <= fmax
    fig, ax = plt.subplots(figsize=(7, 3))
    S_db = 10 * np.log10(S[m] / S.max() + 1e-12)
    im = ax.pcolormesh(t, f[m], S_db, vmin=-80, vmax=0, cmap="Blues", shading="auto")
    fig.colorbar(im, ax=ax, label="dB rel.")
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("Frecuencia (Hz)")
    ax.set_title(titulo)
    ax.grid(False)
    return _guardar(fig, ruta)


# ---------------------------------------------------------------------------
# Errores frente al celular, por archivo y método
# ---------------------------------------------------------------------------

def graficar_errores(df, metodos, ruta=None):
    fig, ax = plt.subplots(figsize=(max(7, 0.45 * len(df)), 3.4))
    x = np.arange(len(df))
    n = len(metodos)
    for i, m in enumerate(metodos):
        e = df[f"error_{m}"].to_numpy(dtype=float)
        ax.plot(x + (i - (n - 1) / 2) * 0.18, e, "o", ms=7, color=COLOR_METODO.get(m, SERIES[i]),
                mec="white", mew=1, label=ETIQUETA.get(m, m))
    for c, lab in [(1200, "2f0"), (1902, "3f0"), (2400, "4f0"), (-1200, "f0/2")]:
        ax.axhline(c, color="#9c9c9c", lw=0.8, ls=":")
        ax.text(len(df) - 0.5, c, lab, color="#666666", fontsize=7, va="center", ha="left")
    ax.axhline(0, color="#666666", lw=0.8)
    ax.set_yscale("symlog", linthresh=10)
    ax.set_ylim(-5000, 5000)
    ax.set_xlim(-0.6, len(df) - 0.4)
    ax.set_xticks(x)
    ax.set_xticklabels(df["archivo"].map(lambda s: str(s).rsplit("/", 1)[-1].replace(".wav", "")),
                       rotation=60, ha="right", fontsize=7)
    ax.set_ylabel("Error vs celular (cents, symlog)")
    ax.legend(ncol=len(metodos), loc="lower left", bbox_to_anchor=(0, 1.0))
    return _guardar(fig, ruta)
