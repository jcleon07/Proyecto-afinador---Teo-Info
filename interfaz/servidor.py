"""Servidor local de la interfaz del afinador.

Solo usa la biblioteca estándar: entrega la página (interfaz/web) y responde con las
lecturas que arma `interfaz.lectura` a partir del paquete `afinador`. Escucha únicamente
en 127.0.0.1, así que nada sale del equipo.

    GET  /api/estado           cuerdas de la guitarra (Tabla I) y grabaciones disponibles
    POST /api/tramo?fs=48000   muestras float32 del micrófono -> lectura
    POST /api/archivo          bytes de un WAV -> lectura + forma de onda
    GET  /api/ejemplos/<id>    lectura de una grabación del banco
    GET  /audio/<id>           el WAV de esa grabación, para escucharlo
"""

import json
import os
import re
import sys
import tempfile
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import numpy as np

from afinador.notas import (GUITARRA_ESTANDAR, LA4, frecuencia_de_nota, midi_desde_nombre,
                            nombre_nota)

from .lectura import leer_archivo, leer_tramo

RAIZ = Path(__file__).resolve().parent.parent
WEB = Path(__file__).resolve().parent / "web"

CARPETAS_DE_GRABACIONES = ("grabaciones", "datos/sinteticos")
INSTRUMENTOS = ("guitarra", "piano", "voz")
MAX_TRAMO = 4 * 2 ** 20            # bytes: sobra para un segundo de audio a 192 kHz
MAX_ARCHIVO = 60 * 2 ** 20
FS_VALIDA = (8000, 192000)

TIPOS = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
    ".woff2": "font/woff2", ".wav": "audio/wav",
}

_NOTA_EN_NOMBRE = re.compile(r"(?:(?i:do|re|mi|fa|sol|la|si)|[A-G])#?-?\d")


# ---------------------------------------------------------------------------
# Grabaciones disponibles
# ---------------------------------------------------------------------------

def describir_grabacion(ruta):
    """Instrumento, nota y detalle a partir del nombre: 'guitarra_c6_Mi2' -> guitarra, Mi2, 'c6'."""
    partes = ruta.stem.split("_")
    instrumento = next((p.lower() for p in partes if p.lower() in INSTRUMENTOS), None)
    midi, parte_nota = None, None
    for parte in reversed(partes):
        if _NOTA_EN_NOMBRE.fullmatch(parte):
            midi, parte_nota = midi_desde_nombre(parte), parte
            break
    resto = [p for p in partes if p is not parte_nota and p.lower() != instrumento]
    return {"nombre": ruta.stem, "instrumento": instrumento, "midi": midi,
            "nota": nombre_nota(midi) if midi is not None else None,
            "detalle": " ".join(resto), "ruta": ruta}


def buscar_grabaciones(raiz):
    """WAV de las carpetas del banco, ordenados por instrumento y luego por altura."""
    encontradas = [describir_grabacion(ruta)
                   for carpeta in CARPETAS_DE_GRABACIONES
                   for ruta in sorted((raiz / carpeta).glob("*.wav"))]

    def orden(g):
        puesto = INSTRUMENTOS.index(g["instrumento"]) if g["instrumento"] else len(INSTRUMENTOS)
        return puesto, g["midi"] if g["midi"] is not None else 999, g["nombre"]

    return sorted(encontradas, key=orden)


# ---------------------------------------------------------------------------
# Servidor
# ---------------------------------------------------------------------------

class ErrorHTTP(Exception):
    def __init__(self, estado, mensaje):
        super().__init__(mensaje)
        self.estado, self.mensaje = estado, mensaje


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la dirección permitiría abrir dos servidores en el mismo puerto.
    allow_reuse_address = os.name != "nt"

    def __init__(self, direccion, raiz, web):
        self.raiz = Path(raiz).resolve()
        self.web = Path(web).resolve()
        self.grabaciones = []
        super().__init__(direccion, Manejador)

    def handle_error(self, request, client_address):
        # El navegador corta las conexiones en reposo al cerrar o recargar la ventana: no es un fallo.
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)

    def estado(self):
        self.grabaciones = buscar_grabaciones(self.raiz)
        cuerdas = []
        for cuerda, nota in GUITARRA_ESTANDAR:
            midi = midi_desde_nombre(nota)
            cuerdas.append({"cuerda": cuerda, "nota": nota, "nota_en": nombre_nota(midi, "en"),
                            "midi": midi, "hz": frecuencia_de_nota(midi)})
        return {
            "la4": LA4,
            "guitarra": cuerdas,
            "ejemplos": [{"id": i, "nombre": g["nombre"], "instrumento": g["instrumento"],
                          "nota": g["nota"], "detalle": g["detalle"]}
                         for i, g in enumerate(self.grabaciones)],
        }

    def grabacion(self, indice):
        if not self.grabaciones:
            self.grabaciones = buscar_grabaciones(self.raiz)
        if not 0 <= indice < len(self.grabaciones):
            raise ErrorHTTP(404, "Esa grabación no existe.")
        return self.grabaciones[indice]["ruta"]


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, formato, *args):       # sin registro por petición
        pass

    # -- entrada ------------------------------------------------------------

    def do_GET(self):
        self._atender(self._get)

    def do_POST(self):
        self._atender(self._post)

    def _atender(self, accion):
        try:
            accion(urlsplit(self.path))
        except ErrorHTTP as e:
            self._json(e.estado, {"error": e.mensaje})
        except (BrokenPipeError, ConnectionError):
            self.close_connection = True
        except Exception:                        # un fallo no debe tumbar la interfaz
            traceback.print_exc(file=sys.stderr)
            self._json(500, {"error": "Algo falló al calcular la lectura."})

    def _get(self, url):
        if url.path == "/api/estado":
            return self._json(200, self.server.estado())
        if m := re.fullmatch(r"/api/ejemplos/(\d+)", url.path):
            return self._json(200, leer_archivo(self.server.grabacion(int(m[1]))))
        if m := re.fullmatch(r"/audio/(\d+)", url.path):
            return self._enviar(200, TIPOS[".wav"], self.server.grabacion(int(m[1])).read_bytes())
        if url.path.startswith(("/api/", "/audio/")):
            raise ErrorHTTP(404, "Ruta desconocida.")
        self._estatico(url.path)

    def _post(self, url):
        if url.path == "/api/tramo":
            return self._json(200, self._leer_tramo(url))
        if url.path == "/api/archivo":
            return self._json(200, self._leer_archivo())
        self.close_connection = True             # el cuerpo queda sin leer
        raise ErrorHTTP(404, "Ruta desconocida.")

    # -- lecturas -----------------------------------------------------------

    def _leer_tramo(self, url):
        cuerpo = self._cuerpo(MAX_TRAMO)
        try:
            fs = int(float(parse_qs(url.query)["fs"][0]))
        except (KeyError, ValueError):
            raise ErrorHTTP(400, "Falta la frecuencia de muestreo (fs).") from None
        if not FS_VALIDA[0] <= fs <= FS_VALIDA[1]:
            raise ErrorHTTP(400, "Frecuencia de muestreo fuera de rango.")
        if not cuerpo or len(cuerpo) % 4:
            raise ErrorHTTP(400, "El tramo debe llegar como muestras float32.")
        x = np.frombuffer(cuerpo, dtype="<f4")
        if not np.isfinite(x).all():
            raise ErrorHTTP(400, "El tramo trae muestras que no son números.")
        return leer_tramo(x, fs)

    def _leer_archivo(self):
        cuerpo = self._cuerpo(MAX_ARCHIVO)
        temporal = tempfile.NamedTemporaryFile(prefix="afinador_", suffix=".wav", delete=False)
        try:
            temporal.write(cuerpo)
            temporal.close()
            return leer_archivo(temporal.name)
        except (RuntimeError, ValueError, OSError, EOFError, IndexError):
            raise ErrorHTTP(400, "No se pudo leer ese archivo. Prueba con un WAV.") from None
        finally:
            temporal.close()
            Path(temporal.name).unlink(missing_ok=True)

    def _cuerpo(self, limite):
        try:
            largo = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.close_connection = True
            raise ErrorHTTP(411, "Falta el tamaño del cuerpo.") from None
        if largo > limite:
            self.close_connection = True
            raise ErrorHTTP(413, "El archivo es demasiado grande.")
        return self.rfile.read(largo)

    # -- salida -------------------------------------------------------------

    def _estatico(self, ruta):
        relativa = unquote(ruta).lstrip("/\\") or "index.html"
        try:
            destino = (self.server.web / relativa).resolve()
        except (OSError, ValueError):
            destino = None
        if destino is None or self.server.web not in destino.parents or not destino.is_file():
            return self._enviar(404, "text/plain; charset=utf-8", b"No existe.")
        tipo = TIPOS.get(destino.suffix.lower(), "application/octet-stream")
        self._enviar(200, tipo, destino.read_bytes())

    def _json(self, estado, objeto):
        datos = json.dumps(objeto, allow_nan=False, ensure_ascii=False).encode("utf-8")
        self._enviar(estado, TIPOS[".json"], datos)

    def _enviar(self, estado, tipo, datos):
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(datos)


def crear_servidor(puerto=8765, raiz=RAIZ, web=WEB):
    """Abre el servidor en 127.0.0.1. Si el puerto está ocupado, prueba los siguientes."""
    candidatos = [0] if puerto == 0 else [*range(puerto, puerto + 20), 0]
    for candidato in candidatos:
        try:
            return Servidor(("127.0.0.1", candidato), raiz, web)
        except OSError:
            continue
    raise OSError("No hay un puerto libre para la interfaz.")
