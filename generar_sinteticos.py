"""Genera un banco de notas sintéticas para probar todo el flujo antes de grabar.

Las señales imitan los fenómenos que la propuesta quiere estudiar:
  - guitarra: cuerda pulsada, armónicos ~ sin(πkp)/k, decaimiento más rápido en los agudos
  - piano: inarmonicidad f_k = k f0 sqrt(1 + B k²), decaimiento lento
  - voz: vibrato y envolvente de formantes (vocal "a")
  - respuesta de micrófono de celular (pasa altas ~150 Hz), que debilita la fundamental grave
  - ruido, transitorio de ataque, cuerdas desafinadas y "fundamental ausente"

Escribe datos/sinteticos/*.wav y datos/registro_sintetico.csv. Como no hay un celular,
la columna celular_hz contiene la f0 verdadera de la síntesis.

Uso:  python generar_sinteticos.py
"""

from pathlib import Path
import csv

import numpy as np

from afinador import guardar_wav
from afinador.notas import frecuencia_de_nota, midi_desde_nombre, frecuencia_a_nota

FS = 44100
DUR = 2.5
RNG = np.random.default_rng(16)
SALIDA = Path("datos/sinteticos")


# ---------------------------------------------------------------------------
# Modelos de instrumento
# ---------------------------------------------------------------------------

def respuesta_microfono(f, fc=150.0):
    """Pasa altas de 2.º orden: los micrófonos de celular captan poco por debajo de fc."""
    r = (f / fc) ** 2
    return np.sqrt(r ** 2 / (1 + r ** 2))


def transitorio(n, fs):
    """Ráfaga de ruido de ~15 ms al inicio (ataque no armónico)."""
    m = int(0.015 * fs)
    ruido = RNG.normal(0, 1, m) * np.exp(-np.arange(m) / (0.004 * fs))
    out = np.zeros(n)
    out[:m] = ruido
    return out


def sintetizar(f0, amplitudes, taus, B=0.0, vibrato=None, mic=True, snr_db=40.0,
               ataque=True, fs=FS, dur=DUR):
    t = np.arange(int(dur * fs)) / fs
    x = np.zeros_like(t)
    if vibrato:
        tasa, prof_cents = vibrato
        fase0 = 2 * np.pi * f0 * np.cumsum(2 ** (prof_cents / 1200 * np.sin(2 * np.pi * tasa * t))) / fs
    for k, (a, tau) in enumerate(zip(amplitudes, taus), start=1):
        fk = k * f0 * np.sqrt(1 + B * k ** 2)
        if fk >= fs / 2 or a == 0:
            continue
        g = respuesta_microfono(fk) if mic else 1.0
        env = np.exp(-t / tau) if tau else np.ones_like(t)
        fase = k * fase0 * np.sqrt(1 + B * k ** 2) if vibrato else 2 * np.pi * fk * t
        x += a * g * env * np.sin(fase + RNG.uniform(0, 2 * np.pi))
    # rampa de entrada de 5 ms para que no haya un escalón
    x *= np.minimum(1, t / 0.005)
    if ataque:
        x += 0.3 * np.max(np.abs(x)) * transitorio(len(x), fs)
    p = np.mean(x[: int(0.5 * fs)] ** 2)
    x += RNG.normal(0, np.sqrt(p / 10 ** (snr_db / 10)), len(x))
    return 0.9 * x / np.max(np.abs(x))


def guitarra(f0, **kw):
    k = np.arange(1, 16)
    p = 0.13  # punto de pulsación (fracción de la cuerda)
    amp = np.abs(np.sin(np.pi * k * p)) / k
    taus = 1.6 / (1 + 0.35 * (k - 1))
    return sintetizar(f0, amp, taus, B=1e-5, **kw)


def piano(f0, **kw):
    k = np.arange(1, 21)
    amp = 1 / k ** 0.9 * np.exp(-0.05 * k)
    taus = 3.0 / (1 + 0.25 * (k - 1))
    B = 3e-4 if f0 < 300 else 6e-4  # cuerdas más cortas, más rígidas
    return sintetizar(f0, amp, taus, B=B, **kw)


def voz(f0, formantes=((800, 80), (1150, 90), (2900, 120)), **kw):
    k = np.arange(1, 30)
    fk = k * f0
    env = sum(np.exp(-0.5 * ((fk - F) / bw) ** 2) for F, bw in formantes) + 0.08 / k
    return sintetizar(f0, env, [None] * len(k), vibrato=(5.5, 25), **kw)


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------

def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    filas = []

    def agregar(nombre, instrumento, nota, x, f_real, comentario=""):
        ruta = SALIDA / f"{nombre}.wav"
        guardar_wav(ruta, x, FS)
        ref = frecuencia_a_nota(f_real)
        filas.append({
            "archivo": str(ruta), "instrumento": instrumento, "nota_esperada": nota,
            "celular_hz": round(f_real, 3), "celular_nota": ref["nota"],
            "celular_cents": round(ref["cents"], 1), "audacity_hz": "",
            "comentario": comentario,
        })

    # Guitarra afinada: las seis cuerdas (Tabla I)
    for cuerda, nota in [("6", "Mi2"), ("5", "La2"), ("4", "Re3"), ("3", "Sol3"), ("2", "Si3"), ("1", "Mi4")]:
        f = frecuencia_de_nota(midi_desde_nombre(nota))
        agregar(f"guitarra_c{cuerda}_{nota}", "guitarra", nota, guitarra(f), f)

    # Guitarra desafinada a propósito
    for nota, c in [("Mi2", -35), ("Re3", +18), ("Si3", -12)]:
        f = frecuencia_de_nota(midi_desde_nombre(nota)) * 2 ** (c / 1200)
        agregar(f"guitarra_desafinada_{nota}_{c:+d}c", "guitarra", nota, guitarra(f), f, f"{c:+d} cents")

    # Piano entre La2 y La5
    for nota in ["La2", "Do3", "La3", "Mi4", "La4", "Do5", "La5"]:
        f = frecuencia_de_nota(midi_desde_nombre(nota))
        agregar(f"piano_{nota}", "piano", nota, piano(f), f)

    # Voz cantada (vocal "a")
    for nota in ["La2", "La3", "Mi4"]:
        f = frecuencia_de_nota(midi_desde_nombre(nota))
        agregar(f"voz_{nota}", "voz", nota, voz(f), f)

    # Casos difíciles
    f = frecuencia_de_nota(midi_desde_nombre("La3"))
    k = np.arange(1, 11)
    amp = 1 / k
    amp[0] = 0
    agregar("caso_fundamental_ausente_La3", "caso especial", "La3",
            sintetizar(f, amp, [1.5] * 10), f, "sin componente en f0")
    agregar("caso_ruido_10dB_Sol3", "caso especial", "Sol3",
            guitarra(196.0, snr_db=10), 196.0, "SNR 10 dB")

    # Misma nota en dos instrumentos (análisis de timbre)
    f = frecuencia_de_nota(midi_desde_nombre("La3"))
    agregar("timbre_guitarra_La3", "timbre", "La3", guitarra(f, mic=False), f, "timbre")
    agregar("timbre_piano_La3", "timbre", "La3", piano(f, mic=False), f, "timbre")

    with open("datos/registro_sintetico.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    print(f"{len(filas)} archivos en {SALIDA}/ y datos/registro_sintetico.csv")


if __name__ == "__main__":
    main()
