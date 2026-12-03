"""Temperamento igual: nota más cercana y desviación en cents (ecuaciones 4 y 5)."""

import math

LA4 = 440.0
MIDI_LA4 = 69

NOMBRES_ES = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
NOMBRES_EN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def nombre_nota(midi, idioma="es"):
    """Nombre con octava científica, p. ej. 69 -> 'La4' (o 'A4')."""
    nombres = NOMBRES_ES if idioma == "es" else NOMBRES_EN
    return f"{nombres[midi % 12]}{midi // 12 - 1}"


def frecuencia_de_nota(midi, la4=LA4):
    """f_n = 440 · 2^((n − 69)/12)."""
    return la4 * 2.0 ** ((midi - MIDI_LA4) / 12.0)


def cents_entre(f, f_ref):
    """c = 1200 · log2(f / f_ref)."""
    return 1200.0 * math.log2(f / f_ref)


def frecuencia_a_nota(f0, la4=LA4):
    """Devuelve un dict con la nota temperada más cercana a f0 y la desviación en cents."""
    if f0 is None or not math.isfinite(f0) or f0 <= 0:
        return {"midi": None, "nota": None, "nota_en": None, "f_nota": None, "cents": None}
    n = int(round(MIDI_LA4 + 12.0 * math.log2(f0 / la4)))
    fn = frecuencia_de_nota(n, la4)
    return {
        "midi": n,
        "nota": nombre_nota(n, "es"),
        "nota_en": nombre_nota(n, "en"),
        "f_nota": fn,
        "cents": cents_entre(f0, fn),
    }


def midi_desde_nombre(nombre):
    """Convierte 'La4', 'Mi2', 'A4', 'C#3', 'Sol#3' en número MIDI."""
    nombre = nombre.strip()
    i = len(nombre)
    while i > 0 and (nombre[i - 1].isdigit() or nombre[i - 1] == "-"):
        i -= 1
    base, octava = nombre[:i], int(nombre[i:])
    for tabla in (NOMBRES_ES, NOMBRES_EN):
        for k, nm in enumerate(tabla):
            if nm.lower() == base.lower():
                return 12 * (octava + 1) + k
    raise ValueError(f"Nota no reconocida: {nombre}")


# Tabla I de la propuesta: guitarra en afinación estándar
GUITARRA_ESTANDAR = [("6.ª", "Mi2"), ("5.ª", "La2"), ("4.ª", "Re3"),
                     ("3.ª", "Sol3"), ("2.ª", "Si3"), ("1.ª", "Mi4")]
