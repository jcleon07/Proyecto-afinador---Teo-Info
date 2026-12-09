"""Pruebas de la lectura que la interfaz dibuja (interfaz/lectura.py).

    python -m unittest discover -s interfaz/pruebas -t .
"""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from afinador import guardar_wav
from interfaz.lectura import leer_archivo, leer_tramo

FS = 48000


def tono(parciales, dur=0.35, fs=FS):
    """parciales: [(hz, amplitud), ...] -> suma de senoides."""
    t = np.arange(int(dur * fs)) / fs
    return sum(a * np.sin(2 * np.pi * f * t) for f, a in parciales)


# Fundamental más débil que el 2.º armónico: el caso que la propuesta quiere mostrar.
LA2_CON_ARMONICO_FUERTE = [(110.0, 0.6), (220.0, 1.0), (330.0, 0.3)]


class SinNota(unittest.TestCase):
    def test_silencio_no_da_lectura(self):
        r = leer_tramo(np.zeros(int(0.35 * FS)), FS)
        self.assertIs(r["activo"], False)
        self.assertIsNone(r["nota"])

    def test_ruido_fuerte_no_da_lectura(self):
        ruido = np.random.default_rng(7).normal(0, 0.05, int(0.35 * FS))
        self.assertIs(leer_tramo(ruido, FS)["activo"], False)

    def test_nota_demasiado_debil_no_da_lectura(self):
        # amplitud 0,001 -> RMS de unos -63 dBFS, por debajo del piso de -50
        self.assertIs(leer_tramo(tono([(440.0, 0.001)]), FS)["activo"], False)

    def test_tramo_muy_corto_no_revienta(self):
        self.assertIs(leer_tramo(tono([(440.0, 0.3)], dur=0.004), FS)["activo"], False)


class NotaYCents(unittest.TestCase):
    def test_la4_afinado(self):
        r = leer_tramo(tono([(440.0, 0.3)]), FS)
        self.assertIs(r["activo"], True)
        self.assertEqual((r["nota"], r["nota_en"], r["midi"]), ("La4", "A4", 69))
        self.assertAlmostEqual(r["f0"], 440.0, delta=0.5)
        self.assertAlmostEqual(r["f_nota"], 440.0, places=6)
        self.assertAlmostEqual(r["cents"], 0.0, delta=2.0)

    def test_445_hz_queda_unos_20_cents_alto(self):
        # 1200·log2(445/440) = 19,56
        r = leer_tramo(tono([(445.0, 0.3)]), FS)
        self.assertEqual(r["nota"], "La4")
        self.assertAlmostEqual(r["cents"], 19.56, delta=2.0)

    def test_el_nivel_se_informa_en_dbfs(self):
        # senoide de amplitud 0,3 -> RMS 0,212 -> -13,5 dBFS
        r = leer_tramo(tono([(440.0, 0.3)]), FS)
        self.assertAlmostEqual(r["nivel_db"], -13.5, delta=0.5)


class Metodos(unittest.TestCase):
    def test_la_lectura_sigue_a_la_fundamental_aunque_gane_un_armonico(self):
        r = leer_tramo(tono(LA2_CON_ARMONICO_FUERTE), FS)
        self.assertEqual(r["nota"], "La2")
        self.assertAlmostEqual(r["f0"], 110.0, delta=0.5)

    def test_el_pico_fft_se_marca_como_segundo_armonico(self):
        m = leer_tramo(tono(LA2_CON_ARMONICO_FUERTE), FS)["metodos"]
        self.assertEqual(m["fft"]["factor"], 2)
        self.assertAlmostEqual(m["fft"]["f0"], 220.0, delta=1.0)
        self.assertEqual(m["yin"]["factor"], 1)

    def test_con_la_fundamental_dominante_los_tres_metodos_coinciden(self):
        # (con una senoide pura el HPS no sirve: no hay armónicos que alinear)
        nota = [(220.0, 1.0), (440.0, 0.5), (660.0, 0.33), (880.0, 0.25)]
        m = leer_tramo(tono(nota), FS)["metodos"]
        self.assertEqual([m[k]["factor"] for k in ("fft", "hps", "yin")], [1, 1, 1])

    def test_un_metodo_en_la_suboctava_se_marca_con_factor_un_medio(self):
        from interfaz.lectura import _metodo
        self.assertEqual(_metodo(110.0, 220.0)["factor"], 0.5)
        self.assertIsNone(_metodo(300.0, 220.0)["factor"])   # ni armónico ni subarmónico


class EspectroYArmonicos(unittest.TestCase):
    def test_el_maximo_del_espectro_cae_en_la_nota(self):
        e = leer_tramo(tono([(440.0, 0.3)]), FS)["espectro"]
        self.assertEqual(len(e["hz"]), len(e["db"]))
        i = int(np.argmax(e["db"]))
        self.assertAlmostEqual(e["hz"][i], 440.0, delta=15.0)
        self.assertAlmostEqual(e["db"][i], 0.0, delta=0.5)
        self.assertGreaterEqual(min(e["db"]), -70.0)

    def test_el_eje_del_espectro_es_creciente_y_cubre_los_armonicos(self):
        hz = leer_tramo(tono([(440.0, 0.3)]), FS)["espectro"]["hz"]
        self.assertTrue(all(b > a for a, b in zip(hz, hz[1:])))
        self.assertLessEqual(hz[0], 60.0)
        self.assertGreaterEqual(hz[-1], 4000.0)

    def test_fraccion_de_potencia_por_armonico(self):
        # Parseval: A² / ΣA² con A = 0,6; 1,0; 0,3 -> 0,248; 0,690; 0,062
        arm = leer_tramo(tono(LA2_CON_ARMONICO_FUERTE), FS)["armonicos"]
        por_k = {a["k"]: a for a in arm}
        self.assertAlmostEqual(por_k[1]["hz"], 110.0, delta=1.0)
        self.assertAlmostEqual(por_k[2]["hz"], 220.0, delta=1.0)
        self.assertAlmostEqual(por_k[1]["fraccion"], 0.248, delta=0.02)
        self.assertAlmostEqual(por_k[2]["fraccion"], 0.690, delta=0.02)
        self.assertAlmostEqual(por_k[3]["fraccion"], 0.062, delta=0.02)


class Serializable(unittest.TestCase):
    def test_la_lectura_es_json_estricto(self):
        for x in (tono(LA2_CON_ARMONICO_FUERTE), np.zeros(int(0.35 * FS))):
            json.dumps(leer_tramo(x, FS), allow_nan=False)


class Archivo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        fs = 44100
        t = np.arange(int(1.2 * fs)) / fs
        nota = 0.8 * np.exp(-t / 0.9) * np.sin(2 * np.pi * 220.0 * t)
        self.ruta = Path(self.tmp.name) / "nota.wav"
        guardar_wav(self.ruta, np.concatenate([np.zeros(int(0.4 * fs)), nota]), fs)

    def test_lee_la_nota_de_un_wav(self):
        r = leer_archivo(self.ruta)
        self.assertEqual(r["nota"], "La3")
        self.assertAlmostEqual(r["cents"], 0.0, delta=2.0)
        self.assertEqual(r["fs"], 44100)

    def test_el_tramo_analizado_empieza_despues_del_ataque(self):
        r = leer_archivo(self.ruta)
        self.assertAlmostEqual(r["duracion_s"], 1.6, delta=0.01)
        self.assertGreater(r["tramo"]["inicio_s"], 0.4)
        self.assertLess(r["tramo"]["inicio_s"], 0.7)
        self.assertAlmostEqual(r["tramo"]["fin_s"] - r["tramo"]["inicio_s"], 0.5, delta=0.01)

    def test_la_onda_viene_resumida_para_dibujarla(self):
        r = leer_archivo(self.ruta, puntos_onda=200)
        onda = r["onda"]
        self.assertEqual((len(onda["min"]), len(onda["max"])), (200, 200))
        # el primer cuarto es silencio y la nota llega al pico normalizado
        self.assertAlmostEqual(max(onda["max"][:40]), 0.0, delta=0.01)
        self.assertAlmostEqual(max(onda["max"]), 1.0, delta=0.02)
        self.assertAlmostEqual(min(onda["min"]), -1.0, delta=0.02)

    def test_la_envolvente_rms_tiene_su_maximo_en_el_ataque(self):
        # el ataque está en 0,4 s de 1,6 s: punto 50 de 200
        env = leer_archivo(self.ruta, puntos_onda=200)["envolvente"]
        self.assertEqual(len(env), 200)
        self.assertAlmostEqual(max(env), 1.0, delta=0.01)
        self.assertTrue(50 <= int(np.argmax(env)) <= 58, int(np.argmax(env)))

    def test_un_archivo_muy_debil_igual_se_lee(self):
        # amplitud 0,002 -> unos -57 dBFS: en vivo no pasaría el piso, en archivo sí se lee
        fs = 44100
        rng = np.random.default_rng(3)
        t = np.arange(int(1.0 * fs)) / fs
        x = 0.002 * np.sin(2 * np.pi * 196.0 * t) + rng.normal(0, 0.0004, len(t))
        ruta = Path(self.tmp.name) / "debil.wav"
        guardar_wav(ruta, x, fs)
        r = leer_archivo(ruta)
        self.assertIs(r["activo"], True)
        self.assertEqual(r["nota"], "Sol3")

    def test_la_lectura_de_archivo_es_json_estricto(self):
        json.dumps(leer_archivo(self.ruta), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
