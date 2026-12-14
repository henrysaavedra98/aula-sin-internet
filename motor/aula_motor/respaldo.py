"""Respaldo de los datos del docente (RF-1.13): una copia de la base en un archivo .zip.

Los respaldos quedan en la carpeta `respaldos/` dentro de la carpeta de datos; el docente puede copiarlos a una
memoria USB. Restaurar reemplaza todos los datos por los del respaldo; antes, la app guarda una copia de lo que
había, por si se equivocó de archivo.
"""

from __future__ import annotations

import json
import re
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from . import VERSION

NOMBRE_BASE = "aula.db"
PATRON = re.compile(r"^aula-respaldo-\d{8}-\d{6}(-antes-de-restaurar)?\.zip$")


class ErrorRespaldo(ValueError):
    pass


def carpeta(datos: Path) -> Path:
    c = datos / "respaldos"
    c.mkdir(parents=True, exist_ok=True)
    return c


def crear(conn: sqlite3.Connection, datos: Path, sufijo: str = "") -> dict:
    """Copia consistente de la base (aunque esté en uso) dentro de un .zip."""
    destino = carpeta(datos) / f"aula-respaldo-{datetime.now():%Y%m%d-%H%M%S}{sufijo}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / NOMBRE_BASE
        destino_db = sqlite3.connect(copia)
        try:
            conn.backup(destino_db)
        finally:
            destino_db.close()
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(copia, NOMBRE_BASE)
            z.writestr("respaldo.json", json.dumps({"app": "aula-sin-internet", "version": VERSION,
                                                     "creado": datetime.now().isoformat(timespec="seconds")}))
    return _info(destino)


def listar(datos: Path) -> list[dict]:
    archivos = [p for p in carpeta(datos).iterdir() if p.is_file() and PATRON.match(p.name)]
    return [_info(p) for p in sorted(archivos, reverse=True)]


def _info(p: Path) -> dict:
    return {"nombre": p.name, "ruta": str(p), "bytes": p.stat().st_size,
            "creado": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
            "antes_de_restaurar": "antes-de-restaurar" in p.name}


def restaurar(conn: sqlite3.Connection, datos: Path, nombre: str) -> dict:
    """Reemplaza los datos por los del respaldo `nombre` (uno de la carpeta de respaldos)."""
    if not PATRON.match(nombre):
        raise ErrorRespaldo("Ese no es un respaldo de la app.")
    archivo = carpeta(datos) / nombre
    if not archivo.is_file():
        raise ErrorRespaldo("Ese respaldo ya no está en la carpeta.")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            with zipfile.ZipFile(archivo) as z:
                if NOMBRE_BASE not in z.namelist():
                    raise ErrorRespaldo("El respaldo está incompleto: no trae los datos.")
                z.extract(NOMBRE_BASE, tmp)
        except zipfile.BadZipFile as e:
            raise ErrorRespaldo("El respaldo está dañado y no se puede abrir.") from e
        origen = sqlite3.connect(Path(tmp) / NOMBRE_BASE)
        try:
            if origen.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ErrorRespaldo("El respaldo está dañado y no se puede abrir.")
            version = origen.execute("PRAGMA user_version").fetchone()[0]
            actual = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > actual:
                raise ErrorRespaldo("Ese respaldo es de una versión más nueva de la app. Actualice la app primero.")
            antes = crear(conn, datos, "-antes-de-restaurar")
            origen.backup(conn)
        finally:
            origen.close()
    from .db import migrar
    migrar(conn)  # un respaldo de una versión anterior se pone al día
    return {"restaurado": nombre, "copia_de_lo_anterior": antes["nombre"]}
