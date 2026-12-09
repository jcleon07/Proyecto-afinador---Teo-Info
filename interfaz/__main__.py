"""Abre la interfaz del afinador en su propia ventana.

Uso:
    python -m interfaz
    python -m interfaz --puerto 9000
    python -m interfaz --sin-ventana      # solo el servidor; abrir la dirección a mano
"""

import argparse
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from .servidor import crear_servidor


def buscar_navegador():
    """Ruta de Edge, Chrome o Chromium (permiten abrir la página como aplicación), o None."""
    if os.name == "nt":
        bases = [os.environ.get(v) for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        relativas = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
        candidatos = [Path(b) / r for b in bases if b for r in relativas]
    elif sys.platform == "darwin":
        candidatos = [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                      Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    else:
        nombres = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")
        candidatos = [Path(p) for p in map(shutil.which, nombres) if p]
    return next((c for c in candidatos if c.exists()), None)


def abrir_ventana(url):
    """Abre la interfaz sin barras de navegador; si no hay Edge ni Chrome, en una pestaña."""
    navegador = buscar_navegador()
    if navegador is None:
        webbrowser.open(url)
        return
    # El tamaño de la ventana lo decide el navegador (Edge abre 1050 x 700 e ignora --window-size).
    subprocess.Popen([str(navegador), f"--app={url}"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--puerto", type=int, default=8765)
    p.add_argument("--sin-ventana", action="store_true", help="no abrir la ventana automáticamente")
    a = p.parse_args()

    servidor = crear_servidor(a.puerto)
    url = f"http://127.0.0.1:{servidor.server_address[1]}"
    print(f"Afinador abierto en {url}   (Ctrl+C para cerrar)")
    if not a.sin_ventana:
        abrir_ventana(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
