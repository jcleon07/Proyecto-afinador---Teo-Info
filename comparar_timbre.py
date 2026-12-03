"""Compara el timbre de dos (o más) instrumentos que tocan la misma nota.

Uso:
    python comparar_timbre.py guitarra_La3.wav piano_La3.wav --etiquetas Guitarra Piano
    python comparar_timbre.py a.wav b.wav --f0 220      # fija f0 (si no, se estima con YIN)

Genera en resultados/timbre/: perfil armónico + Parseval + inarmonicidad,
decaimiento de los parciales, espectrogramas, y una tabla timbre.csv.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from afinador import analizar_archivo, analizar_armonicos, decaimiento_armonicos
from afinador import graficas as G


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("wavs", nargs="+")
    p.add_argument("--etiquetas", nargs="+")
    p.add_argument("--f0", type=float, help="f0 común (Hz); por defecto YIN de cada archivo")
    p.add_argument("--armonicos", type=int, default=10)
    p.add_argument("--salida", default="resultados/timbre")
    a = p.parse_args()

    etiquetas = a.etiquetas or [Path(w).stem for w in a.wavs]
    out = Path(a.salida)
    out.mkdir(parents=True, exist_ok=True)

    perfiles, curvas, filas = {}, {}, []
    for wav, lab in zip(a.wavs, etiquetas):
        r = analizar_archivo(wav, duracion=0.5)
        f0 = a.f0 or r["f0"]["yin"]
        arm = analizar_armonicos(r["segmento"], r["fs"], f0, a.armonicos)
        perfiles[lab] = arm
        # el decaimiento se mide desde el ataque hasta el final de la grabación
        curvas[lab] = decaimiento_armonicos(r["x"][r["inicio"]:], r["fs"], f0)
        G.graficar_espectrograma(r["x"], r["fs"], fmax=min(r["fs"] / 2, 12 * f0),
                                 titulo=f"Espectrograma - {lab}",
                                 ruta=out / f"espectrograma_{lab}.png")
        filas.append({
            "instrumento": lab, "archivo": wav, "f0_hz": f0,
            "armonico_dominante": arm["armonico_dominante"],
            "centroide_hz": arm["centroide_hz"], "centroide_rel_f0": arm["centroide_rel"],
            "fraccion_potencia_f0_%": 100 * arm["fraccion_potencia"][0],
            "fraccion_potencia_k2a10_%": 100 * np.nansum(arm["fraccion_potencia"][1:]),
            "potencia_en_armonicos_%": 100 * arm["fraccion_total_armonicos"],
            "inarmonicidad_B": arm["inarmonicidad_B"],
            "desv_k10_cents": arm["desviacion_cents"][-1],
            **{f"decaimiento_k{i + 1}_dB_s": v for i, v in enumerate(curvas[lab][2])},
        })

    G.graficar_timbre(perfiles, "Comparación de timbre", out / "timbre_perfiles.png")
    G.graficar_decaimiento(curvas, "Decaimiento temporal de los parciales", out / "timbre_decaimiento.png")
    df = pd.DataFrame(filas)
    df.to_csv(out / "timbre.csv", index=False, float_format="%.4g")
    print(df.T.to_string(header=False))
    print(f"\nFiguras y tabla en {out}/")


if __name__ == "__main__":
    main()
