"""Afinador digital basado en análisis espectral de señales de audio.

Proyecto final - Teoría de la Información y Sistemas de Comunicación (UNAL, 2026-2).
"""

from .audio import cargar_wav, guardar_wav, preprocesar
from .segmentacion import envolvente_rms, extraer_segmento
from .notas import frecuencia_a_nota, frecuencia_de_nota, cents_entre, nombre_nota
from .estimadores import espectro, f0_pico_fft, f0_hps, f0_yin, f0_espectro_promediado
from .ruido import agregar_ruido, barrido_snr
from .armonicos import analizar_armonicos, decaimiento_armonicos
from .analisis import analizar_archivo, estudio_ventanas
from .evaluacion import error_cents, clasificar_error, resumen_errores

__all__ = [
    "cargar_wav", "guardar_wav", "preprocesar",
    "envolvente_rms", "extraer_segmento",
    "frecuencia_a_nota", "frecuencia_de_nota", "cents_entre", "nombre_nota",
    "espectro", "f0_pico_fft", "f0_hps", "f0_yin", "f0_espectro_promediado",
    "agregar_ruido", "barrido_snr",
    "analizar_armonicos", "decaimiento_armonicos",
    "analizar_archivo", "estudio_ventanas",
    "error_cents", "clasificar_error", "resumen_errores",
]
