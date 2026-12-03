"""Afina una nota grabada (un archivo WAV).

Uso:
    python afinar.py nota.wav
    python afinar.py nota.wav --ventana 1.0 --graficar
    python afinar.py nota.wav --referencia 110.2      # f0 que mostró el celular
"""

import argparse
from pathlib import Path

from afinador import analizar_archivo, analizar_armonicos, error_cents, clasificar_error
from afinador.graficas import graficar_espectro, graficar_preproceso


def aguja(cents, ancho=41):
    """Indicador de texto tipo afinador: centro = afinado, extremos = ±50 cents."""
    pos = int(round((max(-50, min(50, cents)) + 50) / 100 * (ancho - 1)))
    barra = ["-"] * ancho
    barra[ancho // 2] = "|"
    barra[pos] = "▲"
    estado = "AFINADO" if abs(cents) <= 5 else ("ALTO (bajar)" if cents > 0 else "BAJO (subir)")
    return f"♭ {''.join(barra)} ♯   {estado}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("wav")
    p.add_argument("--ventana", type=float, default=0.5, help="duración del tramo en s (def. 0.5)")
    p.add_argument("--fmin", type=float, default=60.0)
    p.add_argument("--fmax", type=float, default=1500.0)
    p.add_argument("--referencia", type=float, help="f0 del afinador del celular, en Hz")
    p.add_argument("--graficar", action="store_true", help="guarda figuras en resultados/")
    a = p.parse_args()

    r = analizar_archivo(a.wav, a.ventana, a.fmin, a.fmax)
    print(f"\nArchivo: {a.wav}   fs = {r['fs']} Hz   tramo = {r['duracion']:.2f} s "
          f"desde {r['inicio'] / r['fs']:.2f} s   Δf = {r['fs'] / len(r['segmento']):.2f} Hz\n")
    print(f"{'Método':<8}{'f0 (Hz)':>10}  {'Nota':<6}{'f nota':>9}{'cents':>8}", end="")
    print(f"{'error ref':>11}  clase" if a.referencia else "")
    for m, f0 in r["f0"].items():
        n = r["notas"][m]
        linea = f"{m.upper():<8}{f0:>10.2f}  {n['nota']:<6}{n['f_nota']:>9.2f}{n['cents']:>+8.1f}"
        if a.referencia:
            e = error_cents(f0, a.referencia)
            linea += f"{e:>+11.1f}  {clasificar_error(e)}"
        print(linea)

    # La lectura del afinador usa YIN (robusto a armónicos); el pico FFT se reporta para comparar.
    n = r["notas"]["yin"]
    print(f"\nNota: {n['nota']} ({n['nota_en']})  {n['cents']:+.1f} cents")
    print(aguja(n["cents"]))
    if abs(r["f0"]["fft"] / r["f0"]["yin"] - 1) > 0.03:
        k = r["f0"]["fft"] / r["f0"]["yin"]
        print(f"\n⚠ El pico de la FFT está en {k:.2f}·f0: un armónico supera a la fundamental.")

    if a.graficar:
        out = Path("resultados")
        out.mkdir(exist_ok=True)
        base = Path(a.wav).stem
        f_ref = a.referencia or r["f0"]["yin"]
        arm = analizar_armonicos(r["segmento"], r["fs"], f_ref)
        graficar_preproceso(r["x"], r["fs"], r["inicio"], len(r["segmento"]), base,
                            out / f"{base}_onda.png")
        graficar_espectro(r["segmento"], r["fs"], r["f0"], arm, a.referencia, titulo=base,
                          ruta=out / f"{base}_espectro.png")
        print(f"\nFiguras guardadas en {out}/")


if __name__ == "__main__":
    main()
