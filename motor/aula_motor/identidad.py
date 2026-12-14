"""Identidad del estudiante sin cuentas ni contraseñas (RF-1.6 a RF-1.8).

El estudiante elige su nombre de la lista una vez por teléfono. El teléfono queda recordado con un token aleatorio;
en la base solo se guarda su hash. Reglas:

* Si el nombre no tiene ningún teléfono activo, el teléfono queda **activo** de una vez (R-9 del SRS: si la IP
  de la computadora cambió y el navegador olvidó al estudiante, volver a entrar cuesta un solo toque).
* Si el nombre ya tiene un teléfono activo, el nuevo queda **pendiente** hasta que el docente lo apruebe.
  Nadie le quita el nombre a otro sin el docente.
* Un teléfono **expulsado** no puede volver a elegir en ese grupo.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3

from .db import ahora, nuevo_id

ESTADOS = ("activo", "pendiente", "liberado", "expulsado")


class ErrorIdentidad(ValueError):
    pass


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def nuevo_token() -> str:
    return secrets.token_urlsafe(32)


def describir_navegador(agente: str | None) -> str:
    """«Android · Chrome», sin modelo exacto del teléfono."""
    a = (agente or "").lower()
    sistema = ("Android" if "android" in a else "iPhone" if "iphone" in a else "iPad" if "ipad" in a
               else "Windows" if "windows" in a else "Linux" if "linux" in a else "Mac" if "mac os" in a else "Otro")
    navegador = ("Samsung Internet" if "samsungbrowser" in a else "Firefox" if "firefox" in a or "fxios" in a
                 else "Edge" if "edg/" in a else "Opera" if "opr/" in a else "Chrome" if "chrome" in a or "crios" in a
                 else "Safari" if "safari" in a else "Navegador")
    return f"{sistema} · {navegador}"


def dispositivo_por_token(conn: sqlite3.Connection, grupo_id: str, token: str | None) -> dict | None:
    if not token:
        return None
    fila = conn.execute(
        "SELECT d.*, e.nombre AS estudiante_nombre FROM dispositivo d LEFT JOIN estudiante e ON e.id = d.estudiante_id"
        " WHERE d.token_hash = ? AND d.grupo_id = ?", (hash_token(token), grupo_id)).fetchone()
    return dict(fila) if fila else None


def tocar(conn: sqlite3.Connection, dispositivo_id: str) -> None:
    conn.execute("UPDATE dispositivo SET visto_en = ? WHERE id = ?", (ahora(), dispositivo_id))


def elegir_nombre(conn: sqlite3.Connection, grupo_id: str, estudiante_id: str, token: str | None,
                  agente: str | None = None) -> tuple[dict, str]:
    """El teléfono elige un nombre. Devuelve el dispositivo y el token (nuevo si no traía uno válido)."""
    est = conn.execute(
        "SELECT id FROM estudiante WHERE id = ? AND grupo_id = ? AND borrado_en IS NULL AND retirado = 0",
        (estudiante_id, grupo_id)).fetchone()
    if not est:
        raise ErrorIdentidad("Ese nombre no está en la lista del grupo.")
    actual = dispositivo_por_token(conn, grupo_id, token)
    if actual and actual["estado"] == "expulsado":
        raise ErrorIdentidad("El docente le quitó el acceso a este grupo. Hable con su docente.")
    if actual and actual["estado"] in ("activo", "pendiente"):
        raise ErrorIdentidad("Este teléfono ya eligió un nombre. Si se equivocó, pídale al docente que lo corrija.")

    ocupado = conn.execute(
        "SELECT 1 FROM dispositivo WHERE estudiante_id = ? AND estado = 'activo'", (estudiante_id,)).fetchone()
    estado = "pendiente" if ocupado else "activo"
    t = ahora()
    if actual:  # liberado: vuelve a elegir con el mismo token
        conn.execute("UPDATE dispositivo SET estudiante_id = ?, estado = ?, visto_en = ? WHERE id = ?",
                     (estudiante_id, estado, t, actual["id"]))
        did = actual["id"]
    else:
        token = nuevo_token()
        did = nuevo_id()
        conn.execute(
            "INSERT INTO dispositivo(id, grupo_id, estudiante_id, token_hash, estado, descripcion, creado_en, visto_en)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (did, grupo_id, estudiante_id, hash_token(token), estado, describir_navegador(agente), t, t))
    return obtener(conn, did), token


def obtener(conn: sqlite3.Connection, dispositivo_id: str) -> dict:
    fila = conn.execute(
        "SELECT d.id, d.grupo_id, d.estudiante_id, d.estado, d.descripcion, d.creado_en, d.visto_en,"
        " e.nombre AS estudiante_nombre FROM dispositivo d LEFT JOIN estudiante e ON e.id = d.estudiante_id"
        " WHERE d.id = ?", (dispositivo_id,)).fetchone()
    if not fila:
        raise ErrorIdentidad("Ese teléfono no existe.")
    return dict(fila)


def listar(conn: sqlite3.Connection, grupo_id: str) -> list[dict]:
    ids = [r[0] for r in conn.execute(
        "SELECT id FROM dispositivo WHERE grupo_id = ? AND estado IN ('activo','pendiente','expulsado')"
        " ORDER BY creado_en", (grupo_id,))]
    return [obtener(conn, i) for i in ids]


# ------------------------------------------------------------------ lo que hace el docente

def aprobar(conn: sqlite3.Connection, dispositivo_id: str) -> dict:
    """El estudiante cambió de teléfono: el pendiente queda activo y el anterior, liberado."""
    d = obtener(conn, dispositivo_id)
    if d["estado"] != "pendiente":
        raise ErrorIdentidad("Ese teléfono no está esperando aprobación.")
    conn.execute("UPDATE dispositivo SET estado = 'liberado', estudiante_id = NULL"
                 " WHERE estudiante_id = ? AND estado = 'activo'", (d["estudiante_id"],))
    conn.execute("UPDATE dispositivo SET estado = 'activo' WHERE id = ?", (dispositivo_id,))
    return obtener(conn, dispositivo_id)


def rechazar(conn: sqlite3.Connection, dispositivo_id: str) -> dict:
    """No es esa persona: el teléfono vuelve a la lista para elegir."""
    d = obtener(conn, dispositivo_id)
    if d["estado"] != "pendiente":
        raise ErrorIdentidad("Ese teléfono no está esperando aprobación.")
    return desvincular(conn, dispositivo_id)


def desvincular(conn: sqlite3.Connection, dispositivo_id: str) -> dict:
    obtener(conn, dispositivo_id)
    conn.execute("UPDATE dispositivo SET estado = 'liberado', estudiante_id = NULL WHERE id = ?", (dispositivo_id,))
    return obtener(conn, dispositivo_id)


def expulsar(conn: sqlite3.Connection, dispositivo_id: str) -> dict:
    obtener(conn, dispositivo_id)
    conn.execute("UPDATE dispositivo SET estado = 'expulsado' WHERE id = ?", (dispositivo_id,))
    return obtener(conn, dispositivo_id)


def readmitir(conn: sqlite3.Connection, dispositivo_id: str) -> dict:
    """Deshace una expulsión: el teléfono vuelve a elegir su nombre."""
    d = obtener(conn, dispositivo_id)
    if d["estado"] != "expulsado":
        raise ErrorIdentidad("Ese teléfono no está expulsado.")
    return desvincular(conn, dispositivo_id)


def corregir(conn: sqlite3.Connection, dispositivo_id: str, estudiante_id: str) -> dict:
    """Este teléfono es de otro estudiante: se le asigna; si ese estudiante tenía otro teléfono activo, se libera."""
    d = obtener(conn, dispositivo_id)
    est = conn.execute("SELECT 1 FROM estudiante WHERE id = ? AND grupo_id = ? AND borrado_en IS NULL",
                       (estudiante_id, d["grupo_id"])).fetchone()
    if not est:
        raise ErrorIdentidad("Ese estudiante no está en la lista del grupo.")
    conn.execute("UPDATE dispositivo SET estado = 'liberado', estudiante_id = NULL"
                 " WHERE estudiante_id = ? AND estado = 'activo' AND id <> ?", (estudiante_id, dispositivo_id))
    conn.execute("UPDATE dispositivo SET estudiante_id = ?, estado = 'activo' WHERE id = ?",
                 (estudiante_id, dispositivo_id))
    return obtener(conn, dispositivo_id)


def liberar_todos(conn: sqlite3.Connection, grupo_id: str) -> int:
    """«Que todos vuelvan a elegir» (los expulsados siguen expulsados)."""
    cur = conn.execute("UPDATE dispositivo SET estado = 'liberado', estudiante_id = NULL"
                       " WHERE grupo_id = ? AND estado IN ('activo','pendiente')", (grupo_id,))
    return cur.rowcount
