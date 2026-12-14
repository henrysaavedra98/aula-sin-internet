"""Ajustes guardados en la base (tabla `ajuste`, valores JSON)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any


def leer(conn: sqlite3.Connection, clave: str, omision: Any = None) -> Any:
    fila = conn.execute("SELECT valor FROM ajuste WHERE clave = ?", (clave,)).fetchone()
    return json.loads(fila[0]) if fila else omision


def guardar(conn: sqlite3.Connection, clave: str, valor: Any) -> None:
    conn.execute("INSERT INTO ajuste(clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
                 (clave, json.dumps(valor, ensure_ascii=False)))
