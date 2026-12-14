"""Conexión a SQLite y migraciones.

Las migraciones son archivos `migraciones/NNNN_descripcion.sql`. Se aplican solas al arrancar, en orden, cada una en
su transacción, y la versión queda en `PRAGMA user_version`. Una migración ya publicada no se edita: se agrega otra.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

MIGRACIONES = Path(__file__).parent / "migraciones"


def nuevo_id() -> str:
    return secrets.token_hex(12)


def ahora() -> str:
    """Fecha y hora en UTC, ISO 8601 con milisegundos."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def conectar(ruta: str | Path) -> sqlite3.Connection:
    """Abre la base (o `:memory:` para las pruebas) y la pone al día."""
    conn = sqlite3.connect(str(ruta), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(ruta) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    migrar(conn)
    return conn


def migrar(conn: sqlite3.Connection) -> int:
    actual = conn.execute("PRAGMA user_version").fetchone()[0]
    for archivo in sorted(MIGRACIONES.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        numero = int(archivo.name[:4])
        if numero <= actual:
            continue
        conn.execute("BEGIN")
        try:
            for orden in _ordenes(archivo.read_text(encoding="utf-8")):
                conn.execute(orden)
            conn.execute(f"PRAGMA user_version = {numero}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        actual = numero
    return actual


def _ordenes(sql: str) -> list[str]:
    """Parte un archivo SQL en órdenes sueltas (sin comentarios de línea)."""
    lineas = [l for l in sql.splitlines() if not l.strip().startswith("--")]
    ordenes, actual = [], []
    for linea in lineas:
        actual.append(linea)
        if sqlite3.complete_statement("\n".join(actual)):
            orden = "\n".join(actual).strip()
            if orden.rstrip(";").strip():
                ordenes.append(orden)
            actual = []
    resto = "\n".join(actual).strip()
    if resto:
        ordenes.append(resto)
    return ordenes
