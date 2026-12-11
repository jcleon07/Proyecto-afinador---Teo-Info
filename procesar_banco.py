"""Procesa todo el banco de grabaciones y evalúa cada método frente al celular.

Entrada: un CSV (ver datos/registro_plantilla.csv) con una fila por grabación:
    archivo, instrumento, nota_esperada, celular_hz, celular_nota, celular_cents,
    audacity_hz, comentario

  - celular_hz : frecuencia que mostró la app de afinador (referencia).
  - audacity_hz: frecuencia del pico principal leída con "Analizar > Dibujar espectro"
                 (Método 2; se deja vacío si aún no se ha medido).

Salida en la carpeta indicada (def. resultados/):
    resultados.csv        f0, nota, cents, error y clase de error por método y archivo
    resumen.csv           MAE y máximo por instrumento y método
    resumen_registro.csv  lo mismo por registro (grave / medio / agudo)
    ventanas.csv          estudio de 0.1, 0.25, 0.5 y 1 s
    armonicos.csv         perfil armónico (k = 1..10) de cada grabación
    figuras/              espectro, forma de onda y ventanas por archivo; errores globales

Uso:
    python procesar_banco.py datos/registro.csv
    python procesar_banco.py datos/registro_sintetico.csv --salida resultados_sinteticos
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from afinador import (analizar_archivo, f0_espectro_promediado, analizar_armonicos, estudio_ventanas,
                      error_cents, clasificar_error, resumen_errores, frecuencia_a_nota)
from afinador.evaluacion import registro
from afinador import graficas as G


def num(v):
    try:
        v = float(v)
        return v if np.isfinite(v) and v > 0 else None
    except (TypeError, ValueError):
        return None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("registro")
    p.add_argument("--salida", default="resultados")
    p.add_argument("--ventana", type=float, default=0.5)
    p.add_argument("--sin-figuras", action="store_true")
    p.add_argument("--emular-audacity", action="store_true",
                   help="agrega el Método 2 emulado (espectro promediado) como 'audacity_emul'")
    a = p.parse_args()

    out = Path(a.salida)
    fig_dir = out / "figuras"
    fig_dir.mkdir(parents=True, exist_ok=True)
    reg = pd.read_csv(a.registro, dtype=str).fillna("")
    base_dir = Path(a.registro).parent

    filas, filas_vent, filas_arm = [], [], []
    for _, row in reg.iterrows():
        ruta = Path(row["archivo"])
        if not ruta.exists() and (base_dir / ruta).exists():
            ruta = base_dir / ruta
        if not ruta.exists():
            print(f"  [!] no existe: {row['archivo']}")
            continue

        r = analizar_archivo(ruta, a.ventana)
        f_cel = num(row.get("celular_hz"))
        f_aud = num(row.get("audacity_hz"))
        f0s = dict(r["f0"])
        if f_aud:
            f0s["audacity"] = f_aud
        if a.emular_audacity:
            f0s["audacity_emul"], _ = f0_espectro_promediado(r["x"][r["inicio"]:], r["fs"])

        fila = {k: row.get(k, "") for k in ("archivo", "instrumento", "nota_esperada", "comentario")}
        fila["celular_hz"] = f_cel
        fila["registro"] = registro(f_cel)
        for m, f in f0s.items():
            n = frecuencia_a_nota(f)
            e = error_cents(f, f_cel)
            fila.update({f"f0_{m}": f, f"nota_{m}": n["nota"], f"cents_{m}": n["cents"],
                         f"error_{m}": e, f"clase_{m}": clasificar_error(e)})
        filas.append(fila)

        # estudio de ventanas
        for v in estudio_ventanas(r["x"], r["fs"], f_cel):
            filas_vent.append({"archivo": row["archivo"], "instrumento": row["instrumento"], **v})

        # perfil armónico usando la mejor f0 disponible (celular, si no YIN)
        f_ref = f_cel or r["f0"]["yin"]
        arm = analizar_armonicos(r["segmento"], r["fs"], f_ref)
        for i, k in enumerate(arm["k"]):
            filas_arm.append({
                "archivo": row["archivo"], "instrumento": row["instrumento"], "k": int(k),
                "frecuencia_hz": arm["frecuencia"][i], "amplitud_rel_db": arm["amplitud_rel_db"][i],
                "fraccion_potencia": arm["fraccion_potencia"][i],
                "desviacion_cents": arm["desviacion_cents"][i],
            })
        fila.update({"armonico_dominante": arm["armonico_dominante"],
                     "centroide_rel": arm["centroide_rel"],
                     "fraccion_potencia_en_10_armonicos": arm["fraccion_total_armonicos"],
                     "inarmonicidad_B": arm["inarmonicidad_B"]})

        if not a.sin_figuras:
            stem = ruta.stem
            G.graficar_espectro(r["segmento"], r["fs"], f0s, arm, f_cel, titulo=stem,
                                ruta=fig_dir / f"{stem}_espectro.png")
            G.graficar_preproceso(r["x"], r["fs"], r["inicio"], len(r["segmento"]), stem,
                                  fig_dir / f"{stem}_onda.png")
            v = [x for x in filas_vent if x["archivo"] == row["archivo"]]
            if v:
                G.graficar_ventanas(v, stem, fig_dir / f"{stem}_ventanas.png")

        msg = "  ".join(f"{m}={fila[f'f0_{m}']:.2f}({fila[f'clase_{m}']})" for m in f0s)
        print(f"  {ruta.name:<42} ref={f_cel or float('nan'):.2f}  {msg}")

    df = pd.DataFrame(filas)
    metodos = [m for m in ("fft", "audacity", "audacity_emul", "hps", "yin") if f"error_{m}" in df]
    df.to_csv(out / "resultados.csv", index=False, float_format="%.3f")
    pd.DataFrame(filas_vent).to_csv(out / "ventanas.csv", index=False, float_format="%.3f")
    pd.DataFrame(filas_arm).to_csv(out / "armonicos.csv", index=False, float_format="%.4f")

    if df["celular_hz"].notna().any():
        res = resumen_errores(df, metodos, ("instrumento",))
        res.to_csv(out / "resumen.csv", index=False, float_format="%.2f")
        resumen_errores(df, metodos, ("registro",)).to_csv(out / "resumen_registro.csv",
                                                           index=False, float_format="%.2f")
        if not a.sin_figuras:
            G.graficar_errores(df, metodos, out / "errores_por_archivo.png")
        print("\nResumen por instrumento:")
        print(res.to_string(index=False, float_format=lambda v: f"{v:.1f}"))

        fallas = df[[c for c in df if c.startswith("clase_")]].apply(pd.Series.value_counts).fillna(0)
        print("\nClasificación de los errores:")
        print(fallas.astype(int).to_string())
    print(f"\nResultados en {out}/")


if __name__ == "__main__":
    main()
