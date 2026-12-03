"""Evaluación del error frente al afinador del celular (Metodología IV-E)."""

import math

import numpy as np
import pandas as pd


def error_cents(f_metodo, f_referencia):
    """e = 1200 · log2(f_método / f_celular)."""
    if f_metodo is None or f_referencia is None:
        return float("nan")
    if not (f_metodo > 0 and f_referencia > 0):
        return float("nan")
    return 1200.0 * math.log2(f_metodo / f_referencia)


def clasificar_error(e, tolerancia=50.0):
    """Clasifica el error en cents.

    - 'correcto'      : |e| < tolerancia
    - 'armónico k'    : e ≈ 1200·log2(k)  (k = 2 -> 1200, k = 3 -> ≈1902, k = 4 -> 2400 ...)
    - 'subarmónico k' : e ≈ −1200·log2(k) (el método eligió f0/k)
    - 'otro'          : cualquier otro error grande
    """
    if e is None or not np.isfinite(e):
        return "sin dato"
    if abs(e) < tolerancia:
        return "correcto"
    for k in range(2, 11):
        c = 1200 * math.log2(k)
        if abs(e - c) < tolerancia:
            return f"armónico {k}"
        if abs(e + c) < tolerancia:
            return f"subarmónico {k}"
    return "otro"


def registro(f):
    """Registro aproximado de la nota de referencia."""
    if f is None or not np.isfinite(f):
        return "sin dato"
    if f < 130:
        return "grave (<130 Hz)"
    if f < 520:
        return "medio (130-520 Hz)"
    return "agudo (>520 Hz)"


def resumen_errores(df, metodos, por=("instrumento",)):
    """Error absoluto medio y máximo por método y grupo.

    Se reportan dos versiones: con todas las notas y excluyendo los errores de
    armónico (que no son de afinación sino de identificación de f0).
    """
    filas = []
    for clave, g in df.groupby(list(por)):
        clave = clave if isinstance(clave, tuple) else (clave,)
        for m in metodos:
            e = g[f"error_{m}"].dropna()
            ok = g.loc[g[f"clase_{m}"] == "correcto", f"error_{m}"].dropna()
            fila = dict(zip(por, clave))
            fila.update({
                "metodo": m,
                "n": len(e),
                "aciertos": len(ok),
                "tasa_acierto_%": 100 * len(ok) / len(e) if len(e) else np.nan,
                "MAE_todas_cents": e.abs().mean(),
                "max_todas_cents": e.abs().max(),
                "MAE_correctas_cents": ok.abs().mean(),
                "max_correctas_cents": ok.abs().max(),
            })
            filas.append(fila)
    return pd.DataFrame(filas)
