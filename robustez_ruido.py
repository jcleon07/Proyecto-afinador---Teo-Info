"""Robustez de los métodos frente al ruido con SNR conocida.

A cada grabación del registro se le suma ruido gaussiano blanco a varias SNR (medida
sobre el tramo analizado) y se repite la estimación con varias realizaciones del ruido.
Para cada método y SNR se reporta la tasa de acierto (|error| < 50 cents frente al
celular) y el error absoluto medio de los aciertos.

Uso:
    python robustez_ruido.py datos/registro.csv
    python robustez_ruido.py datos/registro_sintetico.csv --salida resultados_sinteticos \\
        --snr 30 20 10 5 0 -5 -10 --realizaciones 10

Salida (en --salida):
    ruido.csv            una fila por archivo, SNR, realización y método
    ruido_resumen.csv    tasa de acierto y MAE por método y SNR (global y por instrumento)
    ruido_acierto.png    tasa de acierto frente a la SNR
    ruido_mae.png        error de los aciertos frente a la SNR
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from afinador import barrido_snr
from afinador.graficas import COLOR_METODO, ETIQUETA, SERIES

METODOS = ["fft", "audacity_emul", "hps", "yin", "yin_pb"]
ESTILO = {"fft": "-", "audacity_emul": "--", "hps": "-", "yin": "-", "yin_pb": "--"}


def resumir(df, por):
    def agg(g):
        ok = g["clase"] == "correcto"
        return pd.Series({
            "n": len(g),
            "tasa_acierto_%": 100 * ok.mean(),
            "tasa_error_armonico_%": 100 * g["clase"].str.startswith("armónico").mean(),
            "MAE_aciertos_cents": g.loc[ok, "error_cents"].abs().mean(),
            "p95_aciertos_cents": g.loc[ok, "error_cents"].abs().quantile(0.95),
        })
    return df.groupby(por).apply(agg, include_groups=False).reset_index()


def graficar(res, columna, etiqueta_y, ruta, escala_log=False):
    instrumentos = ["todos"] + sorted(i for i in res["instrumento"].unique() if i != "todos")
    fig, axs = plt.subplots(1, len(instrumentos), figsize=(3.1 * len(instrumentos), 2.9),
                            sharey=True, squeeze=False)
    for ax, inst in zip(axs[0], instrumentos):
        sub = res[(res["instrumento"] == inst) & np.isfinite(res["snr_db"])]
        for m in METODOS:
            s = sub[sub["metodo"] == m].sort_values("snr_db")
            if s.empty:
                continue
            ax.plot(s["snr_db"], s[columna], ESTILO[m], marker="o", ms=5,
                    color=COLOR_METODO.get(m, SERIES[4]), label=ETIQUETA.get(m, m))
        ax.set_title(inst)
        ax.set_xlabel("SNR (dB)")
        ax.invert_xaxis()
        if escala_log:
            ax.set_yscale("log")
    axs[0][0].set_ylabel(etiqueta_y)
    axs[0][0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(ruta)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("registro")
    p.add_argument("--salida", default="resultados")
    p.add_argument("--snr", type=float, nargs="+", default=[30, 20, 10, 5, 0, -5, -10])
    p.add_argument("--realizaciones", type=int, default=10)
    p.add_argument("--excluir", nargs="*", default=["timbre"],
                   help="instrumentos del registro que no entran al barrido (def. timbre)")
    a = p.parse_args()

    out = Path(a.salida)
    out.mkdir(parents=True, exist_ok=True)
    reg = pd.read_csv(a.registro, dtype=str).fillna("")
    filas = []
    for i, row in reg.iterrows():
        if row["instrumento"] in a.excluir:
            continue
        try:
            f_ref = float(row["celular_hz"])
        except ValueError:
            print(f"  [!] sin referencia del celular: {row['archivo']}")
            continue
        ruta = Path(row["archivo"])
        if not ruta.exists():
            print(f"  [!] no existe: {ruta}")
            continue
        for f in barrido_snr(ruta, f_ref, a.snr, a.realizaciones, semilla=i):
            filas.append({"archivo": row["archivo"], "instrumento": row["instrumento"], **f})
        print(f"  {ruta.name}")

    df = pd.DataFrame(filas)
    df.to_csv(out / "ruido.csv", index=False, float_format="%.3f")
    res = pd.concat([
        resumir(df, ["metodo", "snr_db"]).assign(instrumento="todos"),
        resumir(df, ["instrumento", "metodo", "snr_db"]),
    ], ignore_index=True)
    res.to_csv(out / "ruido_resumen.csv", index=False, float_format="%.2f")
    graficar(res, "tasa_acierto_%", "Tasa de acierto (%)", out / "ruido_acierto.png")
    graficar(res, "MAE_aciertos_cents", "MAE de los aciertos (cents)", out / "ruido_mae.png", True)

    tabla = res[res["instrumento"] == "todos"].pivot(index="snr_db", columns="metodo",
                                                    values="tasa_acierto_%")
    print("\nTasa de acierto global (%) por SNR:")
    print(tabla.sort_index(ascending=False)[[m for m in METODOS if m in tabla]].round(1).to_string())
    print(f"\nResultados en {out}/")


if __name__ == "__main__":
    main()
