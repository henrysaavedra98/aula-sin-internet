"""Arranque del motor como proceso aparte (sidecar) de la app de escritorio.

Imprime una línea `{"event":"ready","port":…,"token":…}` y atiende solo en 127.0.0.1. Con `--exit-with-parent`, se
apaga cuando se cierra su entrada estándar (la app se cerró o se cayó), cerrando antes la clase abierta.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import socket
import sys
import threading

import uvicorn

from . import VERSION, grupos
from .api_docente import crear_app
from .clase import Aula
from .config import carpeta_de_datos
from .db import conectar


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="aula-motor", description="Motor de Aula sin internet")
    p.add_argument("--data-dir", help="carpeta de datos (por omisión, la del sistema)")
    p.add_argument("--port", type=int, default=0, help="puerto del servidor del docente (0: uno libre)")
    p.add_argument("--ejemplo", action="store_true", help="crear un grupo de ejemplo con nombres inventados")
    p.add_argument("--exit-with-parent", action="store_true", help="apagarse cuando se cierre la entrada estándar")
    args = p.parse_args(argv)

    datos = carpeta_de_datos(args.data_dir)
    conn = conectar(datos / "aula.db")
    if args.ejemplo:
        grupos.sembrar_ejemplo(conn)
    token = os.environ.get("AULA_TOKEN") or secrets.token_urlsafe(32)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", args.port))
    puerto = sock.getsockname()[1]

    punto = None
    if os.environ.get("AULA_RED_DE_PRUEBA"):  # desarrollo: la Wi-Fi del aula es de mentira, en 127.0.0.1
        from .punto_de_acceso import PuntoDeAccesoDePrueba
        punto = PuntoDeAccesoDePrueba()
    aula = Aula(conn, punto=punto)
    app = crear_app(aula, token, {"datos": str(datos)}, datos)
    servidor = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))

    print(json.dumps({"event": "ready", "port": puerto, "token": token, "version": VERSION, "data_dir": str(datos)}),
          flush=True)

    async def correr() -> None:
        if args.exit_with_parent:
            bucle = asyncio.get_running_loop()

            def vigilar() -> None:
                sys.stdin.read()  # vuelve cuando la app se cierra
                bucle.call_soon_threadsafe(setattr, servidor, "should_exit", True)

            threading.Thread(target=vigilar, daemon=True).start()
        await servidor.serve(sockets=[sock])

    asyncio.run(correr())
    conn.close()


if __name__ == "__main__":
    main()
