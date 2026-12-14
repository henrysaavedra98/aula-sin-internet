"""Bancos de preguntas (M3, RF-3.1, RF-3.2 y RF-3.10 del SRS).

Tipos: opción múltiple (2 a 6 opciones, una o varias correctas), verdadero o falso, y respuesta corta (se compara sin
mayúsculas, tildes ni espacios sobrantes contra una o varias respuestas aceptadas).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata

from .db import ahora, nuevo_id

TIPOS = ("opcion", "verdadero_falso", "corta")
VERDADERO_FALSO = ["Verdadero", "Falso"]
MAX_IMAGEN = 300 * 1024          # la app la reduce antes de mandarla; esto es el tope
MAX_ENUNCIADO = 500
MAX_OPCION = 120
SEGUNDOS_POR_DEFECTO = 20
FORMATO_BANCO = "aula-sin-internet/banco"
_IMAGEN = re.compile(r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$")


class ErrorPregunta(ValueError):
    pass


def plano(texto: str) -> str:
    """Para comparar respuestas cortas: sin tildes, sin mayúsculas, sin espacios sobrantes ni puntuación final."""
    t = unicodedata.normalize("NFD", texto)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"\s+", " ", t.lower()).strip()
    return t.strip(" .,;:!¡?¿")


# ------------------------------------------------------------------ bancos

def _banco_fila(conn, banco_id: str) -> sqlite3.Row:
    f = conn.execute("SELECT * FROM banco WHERE id = ? AND borrado_en IS NULL", (banco_id,)).fetchone()
    if not f:
        raise ErrorPregunta("Ese banco de preguntas no existe.")
    return f


def _grupo_valido(conn, grupo_id: str | None) -> None:
    if grupo_id and not conn.execute("SELECT 1 FROM grupo WHERE id = ? AND borrado_en IS NULL", (grupo_id,)).fetchone():
        raise ErrorPregunta("Ese grupo no existe.")


def crear_banco(conn: sqlite3.Connection, titulo: str, grupo_id: str | None = None) -> dict:
    titulo = titulo.strip()
    if not titulo:
        raise ErrorPregunta("Escriba un título para el banco de preguntas.")
    _grupo_valido(conn, grupo_id)
    bid, t = nuevo_id(), ahora()
    conn.execute("INSERT INTO banco(id, grupo_id, titulo, creado_en, actualizado_en) VALUES (?,?,?,?,?)",
                 (bid, grupo_id, titulo[:120], t, t))
    return obtener_banco(conn, bid)


def editar_banco(conn: sqlite3.Connection, banco_id: str, titulo: str, grupo_id: str | None) -> dict:
    _banco_fila(conn, banco_id)
    titulo = titulo.strip()
    if not titulo:
        raise ErrorPregunta("Escriba un título para el banco de preguntas.")
    _grupo_valido(conn, grupo_id)
    conn.execute("UPDATE banco SET titulo = ?, grupo_id = ?, actualizado_en = ? WHERE id = ?",
                 (titulo[:120], grupo_id, ahora(), banco_id))
    return obtener_banco(conn, banco_id)


def borrar_banco(conn: sqlite3.Connection, banco_id: str) -> None:
    _banco_fila(conn, banco_id)
    conn.execute("UPDATE banco SET borrado_en = ? WHERE id = ?", (ahora(), banco_id))


def listar_bancos(conn: sqlite3.Connection, grupo_id: str | None = None) -> list[dict]:
    """Todos los bancos; con `grupo_id`, los de ese grupo y los generales."""
    sql = ("SELECT b.*, g.nombre AS grupo_nombre, (SELECT count(*) FROM pregunta p WHERE p.banco_id = b.id"
           " AND p.borrado_en IS NULL) AS preguntas FROM banco b LEFT JOIN grupo g ON g.id = b.grupo_id"
           " WHERE b.borrado_en IS NULL")
    args: tuple = ()
    if grupo_id:
        sql += " AND (b.grupo_id IS NULL OR b.grupo_id = ?)"
        args = (grupo_id,)
    return [dict(f) for f in conn.execute(sql + " ORDER BY b.actualizado_en DESC", args)]


def obtener_banco(conn: sqlite3.Connection, banco_id: str) -> dict:
    b = dict(_banco_fila(conn, banco_id))
    b["preguntas"] = listar_preguntas(conn, banco_id)
    return b


# ------------------------------------------------------------------ preguntas

def _desde_fila(f: sqlite3.Row) -> dict:
    d = dict(f)
    d["opciones"] = json.loads(d["opciones"])
    d["correctas"] = json.loads(d["correctas"])
    return d


def listar_preguntas(conn: sqlite3.Connection, banco_id: str) -> list[dict]:
    return [_desde_fila(f) for f in conn.execute(
        "SELECT * FROM pregunta WHERE banco_id = ? AND borrado_en IS NULL ORDER BY orden, creado_en", (banco_id,))]


def obtener_pregunta(conn: sqlite3.Connection, pregunta_id: str) -> dict:
    f = conn.execute("SELECT * FROM pregunta WHERE id = ? AND borrado_en IS NULL", (pregunta_id,)).fetchone()
    if not f:
        raise ErrorPregunta("Esa pregunta no existe.")
    return _desde_fila(f)


def validar(datos: dict, sin_correcta: bool = False) -> dict:
    """Revisa y limpia una pregunta. Devuelve tipo, enunciado, imagen, opciones, correctas, segundos y puntos.

    `sin_correcta`: un sondeo rápido puede no tener respuesta correcta (solo se quiere saber qué piensa el grupo)."""
    tipo = datos.get("tipo")
    if tipo not in TIPOS:
        raise ErrorPregunta("Tipo de pregunta desconocido.")
    enunciado = str(datos.get("enunciado") or "").strip()
    if not enunciado:
        raise ErrorPregunta("Escriba el enunciado de la pregunta.")
    if len(enunciado) > MAX_ENUNCIADO:
        raise ErrorPregunta(f"El enunciado es muy largo (máximo {MAX_ENUNCIADO} caracteres).")
    imagen = datos.get("imagen") or None
    if imagen is not None:
        if not isinstance(imagen, str) or not _IMAGEN.match(imagen):
            raise ErrorPregunta("La imagen tiene que ser JPEG, PNG o WebP.")
        if len(imagen) > MAX_IMAGEN * 4 // 3 + 40:
            raise ErrorPregunta("La imagen es muy pesada para la Wi-Fi del aula. Use una más pequeña.")
    segundos = datos.get("segundos")
    if segundos is None:
        segundos = SEGUNDOS_POR_DEFECTO
    if not isinstance(segundos, int) or not 5 <= segundos <= 300:
        raise ErrorPregunta("El tiempo tiene que estar entre 5 y 300 segundos.")
    puntos = datos.get("puntos", 1000)
    if not isinstance(puntos, int) or not 0 <= puntos <= 2000:
        raise ErrorPregunta("Los puntos tienen que estar entre 0 y 2000.")
    correctas = datos.get("correctas") or []

    if tipo == "opcion":
        opciones = [str(o).strip() for o in (datos.get("opciones") or [])]
        if not 2 <= len(opciones) <= 6:
            raise ErrorPregunta("Una pregunta de opción múltiple tiene de 2 a 6 opciones.")
        if any(not o for o in opciones):
            raise ErrorPregunta("Hay una opción vacía. Escríbala o quítela.")
        if any(len(o) > MAX_OPCION for o in opciones):
            raise ErrorPregunta(f"Una opción es muy larga (máximo {MAX_OPCION} caracteres).")
        if len({plano(o) for o in opciones}) != len(opciones):
            raise ErrorPregunta("Hay dos opciones iguales.")
        if any(not isinstance(i, int) or not 0 <= i < len(opciones) for i in correctas):
            raise ErrorPregunta("La opción correcta no existe.")
        if not correctas and not sin_correcta:
            raise ErrorPregunta("Marque cuál es la opción correcta.")
        correctas = sorted(set(correctas))
    elif tipo == "verdadero_falso":
        opciones = list(VERDADERO_FALSO)
        if correctas not in ([0], [1]) and not (sin_correcta and correctas == []):
            raise ErrorPregunta("Elija si es verdadero o falso.")
    else:
        opciones = []
        correctas = [str(c).strip()[:MAX_OPCION] for c in correctas if str(c).strip()]
        if not correctas and not sin_correcta:
            raise ErrorPregunta("Escriba al menos una respuesta aceptada.")
        vistas, unicas = set(), []
        for c in correctas:
            if plano(c) not in vistas:
                vistas.add(plano(c))
                unicas.append(c)
        correctas = unicas[:20]
    return {"tipo": tipo, "enunciado": enunciado, "imagen": imagen, "opciones": opciones, "correctas": correctas,
            "segundos": segundos, "puntos": puntos}


def crear_pregunta(conn: sqlite3.Connection, banco_id: str, datos: dict) -> dict:
    _banco_fila(conn, banco_id)
    p = validar(datos)
    orden = conn.execute("SELECT coalesce(max(orden), 0) + 1 FROM pregunta WHERE banco_id = ?", (banco_id,)).fetchone()[0]
    pid, t = nuevo_id(), ahora()
    conn.execute("INSERT INTO pregunta(id, banco_id, orden, tipo, enunciado, imagen, opciones, correctas, segundos,"
                 " puntos, creado_en, actualizado_en) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 (pid, banco_id, orden, p["tipo"], p["enunciado"], p["imagen"], json.dumps(p["opciones"], ensure_ascii=False),
                  json.dumps(p["correctas"], ensure_ascii=False), p["segundos"], p["puntos"], t, t))
    _tocar_banco(conn, banco_id)
    return obtener_pregunta(conn, pid)


def editar_pregunta(conn: sqlite3.Connection, pregunta_id: str, datos: dict) -> dict:
    actual = obtener_pregunta(conn, pregunta_id)
    p = validar(datos)
    conn.execute("UPDATE pregunta SET tipo = ?, enunciado = ?, imagen = ?, opciones = ?, correctas = ?, segundos = ?,"
                 " puntos = ?, actualizado_en = ? WHERE id = ?",
                 (p["tipo"], p["enunciado"], p["imagen"], json.dumps(p["opciones"], ensure_ascii=False),
                  json.dumps(p["correctas"], ensure_ascii=False), p["segundos"], p["puntos"], ahora(), pregunta_id))
    _tocar_banco(conn, actual["banco_id"])
    return obtener_pregunta(conn, pregunta_id)


def borrar_pregunta(conn: sqlite3.Connection, pregunta_id: str) -> None:
    p = obtener_pregunta(conn, pregunta_id)
    conn.execute("UPDATE pregunta SET borrado_en = ? WHERE id = ?", (ahora(), pregunta_id))
    _tocar_banco(conn, p["banco_id"])


def ordenar_preguntas(conn: sqlite3.Connection, banco_id: str, ids: list[str]) -> None:
    actuales = {p["id"] for p in listar_preguntas(conn, banco_id)}
    if set(ids) != actuales:
        raise ErrorPregunta("La lista de preguntas cambió. Vuelva a intentarlo.")
    for i, pid in enumerate(ids, 1):
        conn.execute("UPDATE pregunta SET orden = ? WHERE id = ?", (i, pid))
    _tocar_banco(conn, banco_id)


def _tocar_banco(conn, banco_id: str) -> None:
    conn.execute("UPDATE banco SET actualizado_en = ? WHERE id = ?", (ahora(), banco_id))


# ------------------------------------------------------------------ compartir (RF-3.10)

def exportar_banco(conn: sqlite3.Connection, banco_id: str) -> bytes:
    b = obtener_banco(conn, banco_id)
    datos = {"formato": FORMATO_BANCO, "version": 1, "titulo": b["titulo"],
             "preguntas": [{k: p[k] for k in ("tipo", "enunciado", "imagen", "opciones", "correctas", "segundos",
                                              "puntos")} for p in b["preguntas"]]}
    return json.dumps(datos, ensure_ascii=False, indent=2).encode("utf-8")


def importar_banco(conn: sqlite3.Connection, contenido: bytes, grupo_id: str | None = None) -> dict:
    """Crea un banco nuevo desde un archivo de banco. Si una pregunta está mal, no se importa nada."""
    try:
        datos = json.loads(contenido.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ErrorPregunta("Ese archivo no es un banco de preguntas.") from e
    if not isinstance(datos, dict) or datos.get("formato") != FORMATO_BANCO:
        raise ErrorPregunta("Ese archivo no es un banco de preguntas de Aula sin internet.")
    if datos.get("version") != 1:
        raise ErrorPregunta("El banco es de una versión más nueva de la app. Actualice la app para abrirlo.")
    lista = datos.get("preguntas")
    if not isinstance(lista, list) or not lista:
        raise ErrorPregunta("El banco no tiene preguntas.")
    if len(lista) > 300:
        raise ErrorPregunta("El banco tiene demasiadas preguntas (máximo 300).")
    limpias = []
    for i, p in enumerate(lista, 1):
        if not isinstance(p, dict):
            raise ErrorPregunta(f"La pregunta {i} está dañada.")
        try:
            limpias.append(validar(p))
        except ErrorPregunta as e:
            raise ErrorPregunta(f"Pregunta {i}: {e}") from e
    conn.execute("BEGIN")
    try:
        b = crear_banco(conn, str(datos.get("titulo") or "Banco importado"), grupo_id)
        for p in limpias:
            crear_pregunta(conn, b["id"], p)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return obtener_banco(conn, b["id"])
