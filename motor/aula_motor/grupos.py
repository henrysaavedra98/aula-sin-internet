"""Grupos y sus listas de estudiantes (M1)."""

from __future__ import annotations

import re
import sqlite3

from .db import ahora, nuevo_id

MAX_NOMBRE = 120


class ErrorGrupo(ValueError):
    """Un error que el docente debe leer (se responde con 422 y el mensaje en español)."""


def _limpio(texto: str | None) -> str:
    return re.sub(r"\s+", " ", str(texto or "")).strip()


def crear_grupo(conn: sqlite3.Connection, nombre: str, asignatura: str = "", institucion: str = "") -> dict:
    nombre = _limpio(nombre)
    if not nombre:
        raise ErrorGrupo("Escriba el nombre del grupo.")
    if len(nombre) > MAX_NOMBRE:
        raise ErrorGrupo(f"El nombre del grupo es demasiado largo: hasta {MAX_NOMBRE} letras.")
    gid, t = nuevo_id(), ahora()
    conn.execute(
        "INSERT INTO grupo(id, nombre, asignatura, institucion, creado_en, actualizado_en) VALUES (?,?,?,?,?,?)",
        (gid, nombre, _limpio(asignatura), _limpio(institucion), t, t),
    )
    return obtener_grupo(conn, gid)


def obtener_grupo(conn: sqlite3.Connection, grupo_id: str) -> dict:
    fila = conn.execute(
        "SELECT g.id, g.nombre, g.asignatura, g.institucion, g.archivado,"
        " (SELECT count(*) FROM estudiante e WHERE e.grupo_id = g.id AND e.borrado_en IS NULL AND e.retirado = 0)"
        " AS estudiantes FROM grupo g WHERE g.id = ? AND g.borrado_en IS NULL",
        (grupo_id,),
    ).fetchone()
    if not fila:
        raise ErrorGrupo("Ese grupo no existe o fue borrado.")
    return dict(fila)


def listar_grupos(conn: sqlite3.Connection) -> list[dict]:
    ids = [r[0] for r in conn.execute(
        "SELECT id FROM grupo WHERE borrado_en IS NULL AND archivado = 0 ORDER BY nombre COLLATE NOCASE")]
    return [obtener_grupo(conn, i) for i in ids]


def agregar_estudiantes(conn: sqlite3.Connection, grupo_id: str, estudiantes: list) -> list[dict]:
    """Agrega estudiantes al final de la lista. Acepta nombres o `{"nombre", "carne"}`.

    Los nombres vacíos se saltan, y también los que ya están en el grupo (mismo carné o mismo nombre sin tildes)."""
    from .importar import clave_carne, plano

    obtener_grupo(conn, grupo_id)
    filas = []
    for e in estudiantes:
        if isinstance(e, str):
            e = {"nombre": e}
        nombre, carne = _limpio(e.get("nombre")), _limpio(e.get("carne")) or None
        if nombre:
            filas.append((nombre, carne))
    largos = [n for n, _ in filas if len(n) > MAX_NOMBRE]
    if largos:
        raise ErrorGrupo(f"Hay un nombre demasiado largo (hasta {MAX_NOMBRE} letras): «{largos[0][:40]}…».")
    ya = listar_estudiantes(conn, grupo_id)
    nombres = {plano(e["nombre"]) for e in ya}
    carnes = {clave_carne(e["carne"]) for e in ya} - {None}
    orden = conn.execute("SELECT coalesce(max(orden), 0) FROM estudiante WHERE grupo_id = ?", (grupo_id,)).fetchone()[0]
    t = ahora()
    for nombre, carne in filas:
        c = clave_carne(carne)
        if plano(nombre) in nombres or (c and c in carnes):
            continue
        orden += 1
        conn.execute(
            "INSERT INTO estudiante(id, grupo_id, carne, nombre, orden, creado_en, actualizado_en) VALUES (?,?,?,?,?,?,?)",
            (nuevo_id(), grupo_id, carne, nombre, orden, t, t),
        )
        nombres.add(plano(nombre))
        if c:
            carnes.add(c)
    return listar_estudiantes(conn, grupo_id)


def editar_grupo(conn: sqlite3.Connection, grupo_id: str, nombre: str, asignatura: str = "",
                 institucion: str = "") -> dict:
    obtener_grupo(conn, grupo_id)
    nombre = _limpio(nombre)
    if not nombre:
        raise ErrorGrupo("Escriba el nombre del grupo.")
    if len(nombre) > MAX_NOMBRE:
        raise ErrorGrupo(f"El nombre del grupo es demasiado largo: hasta {MAX_NOMBRE} letras.")
    conn.execute("UPDATE grupo SET nombre = ?, asignatura = ?, institucion = ?, actualizado_en = ? WHERE id = ?",
                 (nombre, _limpio(asignatura), _limpio(institucion), ahora(), grupo_id))
    return obtener_grupo(conn, grupo_id)


def archivar_grupo(conn: sqlite3.Connection, grupo_id: str, archivado: bool = True) -> dict:
    """Un grupo archivado no aparece en la lista, pero no se borra nada (se puede recuperar)."""
    obtener_grupo(conn, grupo_id)
    conn.execute("UPDATE grupo SET archivado = ?, actualizado_en = ? WHERE id = ?", (int(archivado), ahora(), grupo_id))
    return obtener_grupo(conn, grupo_id)


def listar_archivados(conn: sqlite3.Connection) -> list[dict]:
    ids = [r[0] for r in conn.execute(
        "SELECT id FROM grupo WHERE borrado_en IS NULL AND archivado = 1 ORDER BY nombre COLLATE NOCASE")]
    return [obtener_grupo(conn, i) for i in ids]


def _estudiante(conn: sqlite3.Connection, estudiante_id: str) -> dict:
    fila = conn.execute("SELECT id, grupo_id, carne, nombre, orden, retirado FROM estudiante"
                        " WHERE id = ? AND borrado_en IS NULL", (estudiante_id,)).fetchone()
    if not fila:
        raise ErrorGrupo("Ese estudiante no existe o fue quitado de la lista.")
    return dict(fila)


def editar_estudiante(conn: sqlite3.Connection, estudiante_id: str, nombre: str | None = None,
                      carne: str | None = None, retirado: bool | None = None) -> dict:
    """Corrige el nombre o el carné, o retira al estudiante (no aparece en la lista del teléfono)."""
    from .importar import clave_carne, plano

    e = _estudiante(conn, estudiante_id)
    nuevo_nombre = _limpio(nombre) if nombre is not None else e["nombre"]
    nuevo_carne = (_limpio(carne) or None) if carne is not None else e["carne"]
    if not nuevo_nombre:
        raise ErrorGrupo("El nombre no puede quedar vacío.")
    if len(nuevo_nombre) > MAX_NOMBRE:
        raise ErrorGrupo(f"El nombre es demasiado largo: hasta {MAX_NOMBRE} letras.")
    for otro in listar_estudiantes(conn, e["grupo_id"]):
        if otro["id"] == estudiante_id:
            continue
        if plano(otro["nombre"]) == plano(nuevo_nombre):
            raise ErrorGrupo(f"Ya hay otro estudiante con el nombre «{otro['nombre']}» en este grupo.")
        if nuevo_carne and clave_carne(otro["carne"]) == clave_carne(nuevo_carne):
            raise ErrorGrupo(f"El carné {nuevo_carne} ya es de {otro['nombre']}.")
    nuevo_retirado = int(retirado) if retirado is not None else e["retirado"]
    conn.execute("UPDATE estudiante SET nombre = ?, carne = ?, retirado = ?, actualizado_en = ? WHERE id = ?",
                 (nuevo_nombre, nuevo_carne, nuevo_retirado, ahora(), estudiante_id))
    if nuevo_retirado:  # un estudiante retirado ya no tiene teléfono en el grupo
        conn.execute("UPDATE dispositivo SET estado = 'liberado', estudiante_id = NULL"
                     " WHERE estudiante_id = ? AND estado IN ('activo','pendiente')", (estudiante_id,))
    return _estudiante(conn, estudiante_id)


def quitar_estudiante(conn: sqlite3.Connection, estudiante_id: str) -> None:
    """Para corregir errores de la lista (un nombre que no era de este grupo). Para quien deja el curso: retirar."""
    e = _estudiante(conn, estudiante_id)
    conn.execute("UPDATE dispositivo SET estado = 'liberado', estudiante_id = NULL WHERE estudiante_id = ?",
                 (estudiante_id,))
    conn.execute("UPDATE estudiante SET borrado_en = ?, actualizado_en = ? WHERE id = ?", (ahora(), ahora(), e["id"]))


def ordenar_estudiantes(conn: sqlite3.Connection, grupo_id: str, ids: list[str]) -> list[dict]:
    """Pone la lista en el orden dado (los que falten quedan al final, en su orden de antes)."""
    actuales = [e["id"] for e in listar_estudiantes(conn, grupo_id)]
    if set(ids) - set(actuales):
        raise ErrorGrupo("La lista cambió mientras la ordenaba. Vuelva a intentarlo.")
    nuevo = [i for i in ids if i in actuales] + [i for i in actuales if i not in ids]
    for n, i in enumerate(nuevo, 1):
        conn.execute("UPDATE estudiante SET orden = ? WHERE id = ?", (n, i))
    return listar_estudiantes(conn, grupo_id)


def listar_estudiantes(conn: sqlite3.Connection, grupo_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, carne, nombre, orden, retirado FROM estudiante"
        " WHERE grupo_id = ? AND borrado_en IS NULL ORDER BY orden", (grupo_id,))]


# Datos inventados para desarrollo y pruebas. Ningún nombre corresponde a una persona real.
NOMBRES_DE_EJEMPLO = [
    "Ana Ejemplo Pérez", "Bruno Prueba Castillo", "Carla Muestra Rivas", "Diego Inventado Solís",
    "Elena Ficticia Mora", "Fabio Demo Ruiz", "Gabriela Ensayo López", "Héctor Modelo Díaz",
    "Irene Supuesta Vega", "Julio Simulado Rojas", "Karen Ejemplar Núñez", "Luis Ilustrativo Pineda",
]


def sembrar_ejemplo(conn: sqlite3.Connection) -> dict:
    """Un grupo de ejemplo para desarrollo, si todavía no hay ninguno."""
    existentes = listar_grupos(conn)
    if existentes:
        return existentes[0]
    grupo = crear_grupo(conn, "Taller de Algoritmos · G1", "Taller de Algoritmos", "Inst. A")
    agregar_estudiantes(conn, grupo["id"], NOMBRES_DE_EJEMPLO)
    return obtener_grupo(conn, grupo["id"])


def nombres_simulados(cantidad: int) -> list[str]:
    """Nombres inventados para el simulador de estudiantes (Estudiante 01, 02…)."""
    return [f"Estudiante Simulado {i:02d}" for i in range(1, cantidad + 1)]
