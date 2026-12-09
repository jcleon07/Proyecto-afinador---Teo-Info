"""Pruebas del servidor local de la interfaz (interfaz/servidor.py), con peticiones reales."""

import contextlib
import http.client
import io
import json
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from afinador import guardar_wav
from interfaz.servidor import crear_servidor


def nota(f0, fs, dur=1.0):
    """Nota con fundamental dominante y tres armónicos."""
    t = np.arange(int(dur * fs)) / fs
    return 0.5 * sum(np.sin(2 * np.pi * k * f0 * t) / k for k in (1, 2, 3, 4))


class ConServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.raiz = base / "repo"
        (cls.raiz / "datos" / "sinteticos").mkdir(parents=True)
        (cls.raiz / "grabaciones").mkdir()
        guardar_wav(cls.raiz / "datos" / "sinteticos" / "guitarra_c6_Mi2.wav", nota(82.407, 44100), 44100)
        guardar_wav(cls.raiz / "datos" / "sinteticos" / "caso_ruido_10dB_Sol3.wav", nota(196.0, 44100), 44100)
        guardar_wav(cls.raiz / "grabaciones" / "voz_La3.wav", nota(220.0, 44100), 44100)

        cls.web = base / "web"
        cls.web.mkdir()
        (cls.web / "index.html").write_text("<!doctype html><title>Afinador</title>", encoding="utf-8")
        (cls.web / "app.js").write_text("// app", encoding="utf-8")
        (base / "secreto.txt").write_text("no", encoding="utf-8")

        cls.servidor = crear_servidor(puerto=0, raiz=cls.raiz, web=cls.web)
        cls.puerto = cls.servidor.server_address[1]
        cls.hilo = threading.Thread(target=cls.servidor.serve_forever, daemon=True)
        cls.hilo.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.hilo.join()
        cls.tmp.cleanup()

    # -- utilidades ---------------------------------------------------------

    def pedir(self, ruta, cuerpo=None):
        """Devuelve (estado, tipo de contenido, bytes)."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.puerto}{ruta}", data=cuerpo,
                                     method="POST" if cuerpo is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()

    def json(self, ruta, cuerpo=None):
        estado, _, datos = self.pedir(ruta, cuerpo)
        return estado, json.loads(datos)

    def id_ejemplo(self, nombre):
        _, estado = self.json("/api/estado")
        return next(e["id"] for e in estado["ejemplos"] if e["nombre"] == nombre)


class Estaticos(ConServidor):
    def test_la_raiz_entrega_la_pagina(self):
        estado, tipo, datos = self.pedir("/")
        self.assertEqual(estado, 200)
        self.assertTrue(tipo.startswith("text/html"), tipo)
        self.assertIn(b"<title>Afinador</title>", datos)

    def test_los_scripts_salen_con_su_tipo(self):
        estado, tipo, _ = self.pedir("/app.js")
        self.assertEqual(estado, 200)
        self.assertTrue(tipo.startswith("text/javascript"), tipo)

    def test_no_entrega_archivos_fuera_de_la_carpeta_web(self):
        for ruta in ("/../secreto.txt", "/%2e%2e/secreto.txt", "/..%5csecreto.txt"):
            estado, _, datos = self.pedir(ruta)
            self.assertEqual(estado, 404, ruta)
            self.assertNotEqual(datos, b"no")

    def test_ruta_desconocida_es_404(self):
        self.assertEqual(self.pedir("/api/no-existe")[0], 404)
        self.assertEqual(self.pedir("/api/no-existe", b"x")[0], 404)


class Estado(ConServidor):
    def test_trae_las_seis_cuerdas_de_la_tabla_1(self):
        _, estado = self.json("/api/estado")
        cuerdas = estado["guitarra"]
        self.assertEqual([c["nota"] for c in cuerdas], ["Mi2", "La2", "Re3", "Sol3", "Si3", "Mi4"])
        self.assertEqual([round(c["hz"], 2) for c in cuerdas],
                         [82.41, 110.0, 146.83, 196.0, 246.94, 329.63])
        self.assertEqual([c["midi"] for c in cuerdas], [40, 45, 50, 55, 59, 64])

    def test_lista_las_grabaciones_por_instrumento_y_altura(self):
        _, estado = self.json("/api/estado")
        vistos = [(e["nombre"], e["instrumento"], e["nota"]) for e in estado["ejemplos"]]
        self.assertEqual(vistos, [("guitarra_c6_Mi2", "guitarra", "Mi2"),
                                  ("voz_La3", "voz", "La3"),
                                  ("caso_ruido_10dB_Sol3", None, "Sol3")])

    def test_el_detalle_es_lo_que_queda_del_nombre_sin_instrumento_ni_nota(self):
        _, estado = self.json("/api/estado")
        detalles = {e["nombre"]: e["detalle"] for e in estado["ejemplos"]}
        self.assertEqual(detalles, {"guitarra_c6_Mi2": "c6", "voz_La3": "",
                                    "caso_ruido_10dB_Sol3": "caso ruido 10dB"})


class Tramo(ConServidor):
    def test_devuelve_la_nota_de_un_tramo_del_microfono(self):
        x = nota(220.0, 48000, dur=0.35).astype("<f4")
        estado, r = self.json("/api/tramo?fs=48000", x.tobytes())
        self.assertEqual(estado, 200)
        self.assertEqual((r["activo"], r["nota"]), (True, "La3"))

    def test_usa_la_frecuencia_de_muestreo_que_llega(self):
        # las mismas muestras leídas a la mitad de fs suenan una octava abajo
        x = nota(220.0, 48000, dur=0.35).astype("<f4")
        _, r = self.json("/api/tramo?fs=24000", x.tobytes())
        self.assertEqual(r["nota"], "La2")

    def test_sin_fs_es_un_error_400(self):
        estado, r = self.json("/api/tramo", np.zeros(64, "<f4").tobytes())
        self.assertEqual(estado, 400)
        self.assertIn("error", r)

    def test_bytes_que_no_son_float32_es_un_error_400(self):
        estado, r = self.json("/api/tramo?fs=48000", b"\x00\x01\x02")
        self.assertEqual(estado, 400)
        self.assertIn("error", r)

    def test_un_cuerpo_enorme_se_rechaza_sin_leerlo(self):
        con = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=10)
        self.addCleanup(con.close)
        con.putrequest("POST", "/api/tramo?fs=48000")
        con.putheader("Content-Length", str(10 ** 9))
        con.endheaders()
        self.assertEqual(con.getresponse().status, 413)


class Archivo(ConServidor):
    def test_lee_un_wav_subido(self):
        datos = (self.raiz / "grabaciones" / "voz_La3.wav").read_bytes()
        estado, r = self.json("/api/archivo", datos)
        self.assertEqual(estado, 200)
        self.assertEqual(r["nota"], "La3")
        self.assertAlmostEqual(r["duracion_s"], 1.0, delta=0.01)
        self.assertEqual(len(r["onda"]["max"]), 480)

    def test_un_archivo_que_no_es_audio_es_un_error_400(self):
        estado, r = self.json("/api/archivo", b"esto no es un wav")
        self.assertEqual(estado, 400)
        self.assertIn("error", r)

    def test_no_deja_archivos_temporales(self):
        antes = set(Path(tempfile.gettempdir()).glob("afinador_*"))
        self.json("/api/archivo", (self.raiz / "grabaciones" / "voz_La3.wav").read_bytes())
        self.json("/api/archivo", b"esto no es un wav")
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("afinador_*")), antes)


class Ejemplos(ConServidor):
    def test_lee_una_grabacion_del_banco(self):
        estado, r = self.json(f"/api/ejemplos/{self.id_ejemplo('guitarra_c6_Mi2')}")
        self.assertEqual(estado, 200)
        self.assertEqual(r["nota"], "Mi2")

    def test_un_ejemplo_que_no_existe_es_404(self):
        self.assertEqual(self.pedir("/api/ejemplos/999")[0], 404)
        self.assertEqual(self.pedir("/api/ejemplos/abc")[0], 404)

    def test_entrega_el_audio_para_escucharlo(self):
        estado, tipo, datos = self.pedir(f"/audio/{self.id_ejemplo('voz_La3')}")
        self.assertEqual(estado, 200)
        self.assertTrue(tipo.startswith("audio/"), tipo)
        self.assertEqual(datos, (self.raiz / "grabaciones" / "voz_La3.wav").read_bytes())


class Terminal(ConServidor):
    """Lo que el servidor escribe en la terminal desde la que se lanzó."""

    def reportar(self, error):
        """Texto que queda en la terminal cuando atender una conexión termina con `error`."""
        salida = io.StringIO()
        with contextlib.redirect_stderr(salida):
            try:
                raise error
            except Exception:
                self.servidor.handle_error(None, ("127.0.0.1", 50000))
        return salida.getvalue()

    def test_una_conexion_que_el_navegador_corta_no_ensucia_la_terminal(self):
        self.assertEqual(self.reportar(ConnectionResetError(10054, "conexión cortada")), "")

    def test_un_error_inesperado_si_se_muestra(self):
        self.assertIn("ZeroDivisionError", self.reportar(ZeroDivisionError("fallo")))


class Puerto(unittest.TestCase):
    def test_si_el_puerto_esta_ocupado_usa_otro(self):
        ocupado = socket.socket()
        self.addCleanup(ocupado.close)
        ocupado.bind(("127.0.0.1", 0))
        ocupado.listen()
        puerto = ocupado.getsockname()[1]
        with tempfile.TemporaryDirectory() as tmp:
            servidor = crear_servidor(puerto=puerto, raiz=tmp, web=tmp)
            self.addCleanup(servidor.server_close)
            self.assertNotEqual(servidor.server_address[1], puerto)
            self.assertEqual(servidor.server_address[0], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
