"""Figuras del artículo final, en tamaño de columna IEEE (3,5 in) o de página (7,16 in).

Lee los CSV que dejan procesar_banco.py, robustez_ruido.py y comparar_timbre.py.

Uso:  python articulo/figuras_articulo.py resultados_sinteticos articulo/fig
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from afinador import analizar_archivo, analizar_armonicos, espectro, decaimiento_armonicos
from afinador.graficas import SERIES, COLOR_METODO, ETIQUETA

plt.rcParams.update({
    "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5, "legend.fontsize": 6.5,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "savefig.dpi": 300, "savefig.bbox": "tight",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": "#e6e6e6", "grid.linewidth": 0.5, "lines.linewidth": 1.2,
    "legend.frameon": False, "axes.edgecolor": "#666666",
})
COL, PAG = 3.5, 7.16
ORDEN = ["fft", "audacity_emul", "hps", "yin", "yin_pb"]


def diagrama(out):
    filas = [["Grabación\nWAV 44,1 kHz", "Preproceso\nmono, −DC, ±1",
              "Ataque (RMS)\ntramo estable", "Hann + ceros\n+ FFT"],
             ["Estimación f0\nFFT·Aud.·HPS·YIN", "Nota y cents\nec. (4)-(5)",
              "Error frente\nal celular"]]
    fig, ax = plt.subplots(figsize=(COL, 1.35))
    ax.set_xlim(0, 4); ax.set_ylim(0, 2); ax.axis("off")
    pos = []
    for j, fila in enumerate(filas):
        y = 1.12 if j == 0 else 0.12
        xs = [0, 1, 2, 3] if j == 0 else [3, 2, 1]   # la segunda fila corre de derecha a izquierda
        for t, x in zip(fila, xs):
            resaltar = t.startswith("Estimación")
            w = 0.9 if not resaltar else 0.9
            ax.add_patch(FancyBboxPatch((x + 0.05, y), w, 0.72, boxstyle="round,pad=0.01,rounding_size=0.06",
                                        fc="#fde9df" if resaltar else "#eef5fd", ec="#666666", lw=0.6))
            ax.text(x + 0.5, y + 0.36, t, ha="center", va="center", fontsize=5.0)
            pos.append((x, y))
    flecha = dict(arrowstyle="->", lw=0.7, color="#444")
    for x in (0, 1, 2):
        ax.annotate("", (x + 1.05, 1.48), (x + 0.95, 1.48), arrowprops=flecha)
    ax.annotate("", (3.5, 0.84), (3.5, 1.12), arrowprops=flecha)
    for x in (3, 2):
        ax.annotate("", (x - 0.05, 0.48), (x + 0.05, 0.48), arrowprops=flecha)
    fig.savefig(out / "fig1_diagrama.png"); plt.close(fig)


def espectro_ejemplo(ruta, f_ref, out, nombre, titulo):
    r = analizar_archivo(ruta)
    seg, fs = r["segmento"], r["fs"]
    f, mag, info = espectro(seg, fs, "hann", 4)
    db = 20 * np.log10(mag / mag.max() + 1e-9)
    fmax = 11 * f_ref
    m = f <= fmax
    arm = analizar_armonicos(seg, fs, f_ref)
    fig, ax = plt.subplots(figsize=(COL, 1.75))
    ax.plot(f[m], db[m], color="#666666", lw=0.7)
    ok = ~np.isnan(arm["frecuencia"])
    ax.plot(arm["frecuencia"][ok], 20 * np.log10(arm["amplitud"][ok] / mag.max()), "o", ms=3.5,
            mfc="white", mec="#191919", mew=0.7, label="k·f0")
    for met in ("fft", "hps", "yin"):
        ax.axvline(r["f0"][met], color=COLOR_METODO[met], ls="--", lw=1.1,
                   label=f"{ETIQUETA[met]}: {r['f0'][met]:.1f} Hz")
    ax.set_xlim(0, fmax); ax.set_ylim(-75, 4)
    ax.set_xlabel("Frecuencia (Hz)"); ax.set_ylabel("Magnitud (dB rel.)")
    ax.set_title(titulo)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=2, fontsize=6)
    fig.savefig(out / nombre); plt.close(fig)


def ventanas(res, out):
    v = pd.read_csv(res / "ventanas.csv")
    v = v[v["error_parabola"].abs() < 50]
    variantes = [("error_sin_interp", "Sin relleno ni interp.", SERIES[1]),
                 ("error_relleno_ceros", "Relleno ×8", SERIES[3]),
                 ("error_parabola", "Relleno ×4 + parábola", SERIES[0])]
    fig, ax = plt.subplots(figsize=(COL, 1.9))
    for col, lab, c in variantes:
        ok = v[v[col].abs() < 50]
        g = ok.groupby("duracion_s")[col].agg(lambda s: s.abs().max())
        ax.plot(g.index, g.values, "o-", color=c, ms=4, label=lab)
    ax.set_yscale("log"); ax.set_xticks([0.1, 0.25, 0.5, 1.0])
    ax.set_xlabel("Duración del tramo (s)"); ax.set_ylabel("|error| máximo (cents)")
    ax.set_ylim(0.3, 300)
    ax.legend(fontsize=6, loc="upper right", ncol=1)
    fig.savefig(out / "fig4_ventanas.png"); plt.close(fig)


def errores(res, out):
    df = pd.read_csv(res / "resultados.csv").iloc[::-1].reset_index(drop=True)
    metodos = [m for m in ORDEN if f"error_{m}" in df]
    fig, ax = plt.subplots(figsize=(COL, 4.0))
    y = np.arange(len(df)); n = len(metodos)
    for i, m in enumerate(metodos):
        ax.plot(df[f"error_{m}"], y + (i - (n - 1) / 2) * 0.17, "o", ms=3.4, mec="white", mew=0.4,
                color=COLOR_METODO[m], label=ETIQUETA[m])
    for c, lab, ha in [(1200, "2f0", "center"), (1200 * np.log2(5), "5f0 ", "right"),
                       (1200 * np.log2(7), " 7f0", "left")]:
        ax.axvline(c, color="#9c9c9c", lw=0.6, ls=":")
    ax.axvline(0, color="#666", lw=0.6)
    ax.set_xscale("symlog", linthresh=10); ax.set_xlim(-30, 5000); ax.set_ylim(-0.6, len(df) + 0.4)
    ax.set_yticks(y)
    ax.set_yticklabels(df["archivo"].map(lambda s: Path(s).stem.replace("guitarra_desafinada", "guit_desaf")
                                          .replace("caso_fundamental_ausente", "fund_ausente")),
                       fontsize=5.6)
    ax.set_xlabel("Error frente a la referencia (cents, escala symlog)")
    ax.legend(ncol=2, loc="lower center", bbox_to_anchor=(0.4, 1.03), fontsize=6)
    fig.savefig(out / "fig5_errores.png"); plt.close(fig)


def timbre(out, wavs, etiquetas, f0=220.0):
    perf = {}
    for w, lab in zip(wavs, etiquetas):
        r = analizar_archivo(w)
        perf[lab] = analizar_armonicos(r["segmento"], r["fs"], f0)
    fig, axs = plt.subplots(2, 1, figsize=(COL, 3.0))
    for i, (lab, p) in enumerate(perf.items()):
        k = p["k"]; c = SERIES[i]; d = (i - 0.5) * 0.38
        axs[0].bar(k + d, p["amplitud_rel_db"] + 60, bottom=-60, width=0.36, color=c, label=lab)
        axs[1].plot(k, p["desviacion_cents"], "o-", ms=3.5, color=c,
                    label=f"{lab} (B = {p['inarmonicidad_B']:.1e})")
    axs[0].set_ylim(-60, 22); axs[0].set_yticks([-60, -40, -20, 0]); axs[0].set_ylabel("Amplitud rel. (dB)")
    axs[0].set_title("(a) Perfil armónico", loc="left")
    axs[1].set_ylabel("Desviación de k·f1 (cents)"); axs[1].set_title("(b) Inarmonicidad", loc="left")
    for ax in axs:
        ax.set_xlabel("Armónico k"); ax.set_xticks(range(1, 11))
    axs[0].legend(fontsize=6, ncol=2, loc="upper right"); axs[1].legend(fontsize=6, loc="upper left")
    fig.tight_layout(); fig.savefig(out / "fig6_timbre.png"); plt.close(fig)


def ruido(res, out):
    r = pd.read_csv(res / "ruido_resumen.csv")
    r = r[np.isfinite(r["snr_db"])]
    paneles = [("todos", "(a) Todo el banco"), ("guitarra", "(b) Guitarra"), ("piano", "(c) Piano"),
               ("voz", "(d) Voz")]
    fig, axs = plt.subplots(2, 2, figsize=(COL, 3.3), sharey=True, sharex=True)
    for ax, (inst, tit) in zip(axs.flat, paneles):
        s = r[r["instrumento"] == inst]
        for m in ORDEN:
            q = s[s["metodo"] == m].sort_values("snr_db")
            if q.empty: continue
            ax.plot(q["snr_db"], q["tasa_acierto_%"], "--" if m in ("audacity_emul", "yin_pb") else "-",
                    marker="o", ms=2.6, lw=1, color=COLOR_METODO[m], label=ETIQUETA[m])
        ax.set_title(tit, loc="left", fontsize=7)
        ax.set_xticks([30, 20, 10, 0, -10])
    axs[0][0].invert_xaxis()
    for ax in axs[1]: ax.set_xlabel("SNR (dB)")
    for ax in axs[:, 0]: ax.set_ylabel("Acierto (%)")
    h, l = axs[0][0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    fig.legend(h, l, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.0), fontsize=6)
    fig.savefig(out / "fig8_ruido.png"); plt.close(fig)


def main():
    res, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    base = Path("datos/sinteticos")
    diagrama(out)
    espectro_ejemplo(base / "guitarra_c6_Mi2.wav", 82.41, out, "fig2_espectro_guitarra.png",
                     "Guitarra, 6.ª cuerda (Mi2 = 82,41 Hz)")
    espectro_ejemplo(base / "voz_La3.wav", 220.0, out, "fig3_espectro_voz.png", "Voz, vocal «a» (La3 = 220 Hz)")
    ventanas(res, out)
    errores(res, out)
    timbre(out, [base / "timbre_guitarra_La3.wav", base / "timbre_piano_La3.wav"], ["Guitarra", "Piano"])
    ruido(res, out)
    print("Figuras en", out)


if __name__ == "__main__":
    main()
