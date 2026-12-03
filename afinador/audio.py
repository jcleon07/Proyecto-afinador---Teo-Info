"""Lectura, escritura y preprocesamiento de archivos WAV (Metodología IV-B)."""

import numpy as np

try:
    import soundfile as sf
except ImportError:  # respaldo si soundfile no está instalado
    sf = None
from scipy.io import wavfile


# ---------------------------------------------------------------------------
# Lectura y escritura
# ---------------------------------------------------------------------------

def cargar_wav(ruta):
    """Lee un WAV y devuelve (x, fs) con x en float64 (puede ser multicanal)."""
    if sf is not None:
        x, fs = sf.read(str(ruta), dtype="float64", always_2d=False)
        return x, int(fs)

    fs, x = wavfile.read(str(ruta))
    if np.issubdtype(x.dtype, np.integer):
        x = x.astype(np.float64) / np.iinfo(x.dtype).max
    else:
        x = x.astype(np.float64)
    return x, int(fs)


def guardar_wav(ruta, x, fs):
    """Guarda x (float en [-1, 1]) como WAV PCM de 16 bits."""
    x = np.clip(np.asarray(x, dtype=np.float64), -1.0, 1.0)
    if sf is not None:
        sf.write(str(ruta), x, int(fs), subtype="PCM_16")
    else:
        wavfile.write(str(ruta), int(fs), (x * 32767).astype(np.int16))


# ---------------------------------------------------------------------------
# Preprocesamiento: mono, sin DC, pico ±1
# ---------------------------------------------------------------------------

def preprocesar(x):
    """Convierte a mono, resta el nivel DC y normaliza el pico a ±1."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    x = x - x.mean()
    pico = np.max(np.abs(x))
    if pico > 0:
        x = x / pico
    return x
