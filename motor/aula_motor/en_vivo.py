"""Preguntas en vivo dentro de la clase (M3): lanzar, responder, resultados, juego y lo anónimo.

Aquí solo está lo que se guarda en la base. Lo que vive en memoria (qué pregunta está en pantalla, los límites de
«no entendí» por teléfono) está en `clase.Aula`.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from datetime import datetime, timezone

from . import grupos
from .db import ahora, nuevo_id
from .preguntas import ErrorPregunta, listar_preguntas, obtener_banco, plano

GRACIA_MS = 1500           # una respuesta que sale justo al final llega un poco después: se acepta
LETRAS_OPCION = "ABCDEF"
VENTANA_NO_ENTENDI = 120   # segundos que el docente ve en el contador
MAX_TEXTO_ANONIMO = 280


def _ms(iso: str) -> int:
    t = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    return int(t.timestamp() * 1000)


def ahora_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


# ------------------------------------------------------------------ lanzar

def lanzar(conn: sqlite3.Connection, clase_id: str, p: dict, modo: str, pregunta_id: str | None = None,
           partida_id: str | None = None) -> dict:
    """`p` ya validada (preguntas.validar). En un sondeo no hay tiempo ni puntos."""
    if modo not in ("juego", "sondeo"):
        raise ErrorPregunta("Modo desconocido.")
    lid = nuevo_id()
    conn.execute(
        "INSERT INTO lanzamiento(id, clase_id, partida_id, pregunta_id, modo, tipo, enunciado, imagen, opciones,"
        " correctas, segundos, puntos, abierto_en) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (lid, clase_id, partida_id, pregunta_id, modo, p["tipo"], p["enunciado"], p.get("imagen"),
         json.dumps(p["opciones"], ensure_ascii=False), json.dumps(p["correctas"], ensure_ascii=False),
         p["segundos"] if modo == "juego" else None, p.get("puntos", 1000) if modo == "juego" else 0, ahora()))
    return obtener(conn, lid)


def obtener(conn: sqlite3.Connection, lanzamiento_id: str) -> dict:
    f = conn.execute("SELECT * FROM lanzamiento WHERE id = ?", (lanzamiento_id,)).fetchone()
    if not f:
        raise ErrorPregunta("Esa pregunta ya no está.")
    d = dict(f)
    d["opciones"] = json.loads(d["opciones"])
    d["correctas"] = json.loads(d["correctas"])
    return d


def cerrar(conn: sqlite3.Connection, lanzamiento_id: str) -> None:
    conn.execute("UPDATE lanzamiento SET cerrado_en = ? WHERE id = ? AND cerrado_en IS NULL", (ahora(), lanzamiento_id))


def vence_ms(lanz: dict) -> int | None:
    """Cuándo se cierra sola (milisegundos desde 1970), o None si no tiene tiempo."""
    return _ms(lanz["abierto_en"]) + lanz["segundos"] * 1000 if lanz["segundos"] else None


def abierta(lanz: dict) -> bool:
    if lanz["cerrado_en"]:
        return False
    v = vence_ms(lanz)
    return v is None or ahora_ms() <= v + GRACIA_MS


# ------------------------------------------------------------------ responder

def _valor_valido(lanz: dict, valor) -> list[int] | str:
    if lanz["tipo"] == "corta":
        if not isinstance(valor, str) or not valor.strip():
            raise ErrorPregunta("Escriba su respuesta.")
        return valor.strip()[:120]
    n = len(lanz["opciones"])
    if not isinstance(valor, list) or not valor or any(not isinstance(i, int) or not 0 <= i < n for i in valor):
        raise ErrorPregunta("Elija una opción.")
    valor = sorted(set(valor))
    if lanz["tipo"] == "verdadero_falso" and len(valor) != 1:
        raise ErrorPregunta("Elija verdadero o falso.")
    return valor


def es_correcta(lanz: dict, valor) -> bool | None:
    if not lanz["correctas"]:
        return None  # sondeo sin respuesta correcta
    if lanz["tipo"] == "corta":
        return plano(valor) in {plano(c) for c in lanz["correctas"]}
    return sorted(valor) == sorted(lanz["correctas"])


def puntaje(lanz: dict, correcta: bool | None, milisegundos: int) -> int:
    """Juego: un acierto vale entre la mitad y todos los puntos, según la rapidez. Sondeo: 0."""
    if lanz["modo"] != "juego" or not correcta or not lanz["segundos"]:
        return 0
    fraccion = min(1.0, max(0.0, milisegundos / (lanz["segundos"] * 1000)))
    return round(lanz["puntos"] * (1 - fraccion / 2))


def responder(conn: sqlite3.Connection, lanzamiento_id: str, estudiante_id: str, respuesta_id: str, valor) -> dict:
    """Guarda la respuesta. Si el teléfono reintenta (misma id) o ya había respondido, devuelve la que ya estaba."""
    if not isinstance(respuesta_id, str) or not 8 <= len(respuesta_id) <= 64:
        raise ErrorPregunta("Respuesta sin identificador.")
    ya = conn.execute("SELECT * FROM respuesta WHERE lanzamiento_id = ? AND estudiante_id = ?",
                      (lanzamiento_id, estudiante_id)).fetchone()
    if ya:
        return _respuesta(ya)
    lanz = obtener(conn, lanzamiento_id)
    if not abierta(lanz):
        raise ErrorPregunta("La pregunta ya se cerró.")
    valor = _valor_valido(lanz, valor)
    ms = max(0, ahora_ms() - _ms(lanz["abierto_en"]))
    correcta = es_correcta(lanz, valor)
    puntos = puntaje(lanz, correcta, ms)
    try:
        conn.execute("INSERT INTO respuesta(id, lanzamiento_id, estudiante_id, valor, correcta, milisegundos, puntos,"
                     " recibida_en) VALUES (?,?,?,?,?,?,?,?)",
                     (respuesta_id, lanzamiento_id, estudiante_id, json.dumps(valor, ensure_ascii=False),
                      None if correcta is None else int(correcta), ms, puntos, ahora()))
    except sqlite3.IntegrityError as e:  # la misma id usada para otra cosa
        raise ErrorPregunta("No se pudo guardar la respuesta. Intente otra vez.") from e
    return _respuesta(conn.execute("SELECT * FROM respuesta WHERE id = ?", (respuesta_id,)).fetchone())


def _respuesta(f: sqlite3.Row) -> dict:
    return {"id": f["id"], "valor": json.loads(f["valor"]),
            "correcta": None if f["correcta"] is None else bool(f["correcta"]),
            "puntos": f["puntos"], "milisegundos": f["milisegundos"]}


def respuesta_de(conn: sqlite3.Connection, lanzamiento_id: str, estudiante_id: str) -> dict | None:
    f = conn.execute("SELECT * FROM respuesta WHERE lanzamiento_id = ? AND estudiante_id = ?",
                     (lanzamiento_id, estudiante_id)).fetchone()
    return _respuesta(f) if f else None


def contar_respuestas(conn: sqlite3.Connection, lanzamiento_id: str) -> int:
    return conn.execute("SELECT count(*) FROM respuesta WHERE lanzamiento_id = ?", (lanzamiento_id,)).fetchone()[0]


def distribucion(conn: sqlite3.Connection, lanz: dict) -> dict:
    """Cuántos eligieron cada opción; en respuesta corta, las respuestas más repetidas (agrupadas sin tildes)."""
    filas = [json.loads(f[0]) for f in conn.execute(
        "SELECT valor FROM respuesta WHERE lanzamiento_id = ? ORDER BY recibida_en, rowid", (lanz["id"],))]
    if lanz["tipo"] == "corta":
        grupos_: dict[str, dict] = {}
        for v in filas:
            k = plano(v)
            g = grupos_.setdefault(k, {"texto": v, "cuantos": 0})
            g["cuantos"] += 1
        aceptadas = {plano(c) for c in lanz["correctas"]}
        textos = sorted(grupos_.items(), key=lambda kv: -kv[1]["cuantos"])
        return {"total": len(filas), "textos": [{**g, "correcta": (k in aceptadas) if aceptadas else None}
                                                for k, g in textos[:15]],
                "otras": max(0, len(textos) - 15)}
    cuenta = [0] * len(lanz["opciones"])
    for v in filas:
        for i in v:
            cuenta[i] += 1
    return {"total": len(filas), "opciones": cuenta}


# ------------------------------------------------------------------ juego

def empezar_partida(conn: sqlite3.Connection, clase_id: str, banco_id: str) -> dict:
    banco = obtener_banco(conn, banco_id)
    if not banco["preguntas"]:
        raise ErrorPregunta("Ese banco no tiene preguntas todavía.")
    pid = nuevo_id()
    conn.execute("INSERT INTO partida(id, clase_id, banco_id, titulo, empezada_en) VALUES (?,?,?,?,?)",
                 (pid, clase_id, banco_id, banco["titulo"], ahora()))
    return obtener_partida(conn, pid)


def obtener_partida(conn: sqlite3.Connection, partida_id: str) -> dict:
    f = conn.execute("SELECT * FROM partida WHERE id = ?", (partida_id,)).fetchone()
    if not f:
        raise ErrorPregunta("Ese juego no existe.")
    d = dict(f)
    hechas = [r[0] for r in conn.execute("SELECT pregunta_id FROM lanzamiento WHERE partida_id = ? ORDER BY abierto_en",
                                         (partida_id,))]
    d["hechas"] = len(hechas)
    pendientes = [p for p in listar_preguntas(conn, d["banco_id"]) if p["id"] not in hechas]
    d["total"] = len(hechas) + len(pendientes)
    d["siguiente"] = pendientes[0] if pendientes else None
    return d


def terminar_partida(conn: sqlite3.Connection, partida_id: str) -> None:
    conn.execute("UPDATE partida SET terminada_en = ? WHERE id = ? AND terminada_en IS NULL", (ahora(), partida_id))


def tabla(conn: sqlite3.Connection, partida_id: str, n: int | None = 5) -> list[dict]:
    """Los primeros del juego por puntos (empate: más aciertos, después menos tiempo total)."""
    filas = conn.execute(
        "SELECT e.id, e.nombre, sum(r.puntos) AS puntos, sum(coalesce(r.correcta, 0)) AS aciertos,"
        " sum(r.milisegundos) AS ms FROM respuesta r JOIN lanzamiento l ON l.id = r.lanzamiento_id"
        " JOIN estudiante e ON e.id = r.estudiante_id WHERE l.partida_id = ?"
        " GROUP BY e.id ORDER BY puntos DESC, aciertos DESC, ms ASC", (partida_id,)).fetchall()
    lista = [{"estudiante_id": f["id"], "nombre": f["nombre"], "puntos": f["puntos"], "aciertos": f["aciertos"],
              "posicion": i} for i, f in enumerate(filas, 1)]
    return lista if n is None else lista[:n]


# ------------------------------------------------------------------ resultados y exportar (RF-3.9)

def actividades(conn: sqlite3.Connection, grupo_id: str) -> list[dict]:
    """Juegos y sondeos del grupo, del más reciente al más viejo."""
    salida = []
    for f in conn.execute(
            "SELECT p.id, p.titulo, p.empezada_en AS momento, c.fecha,"
            " (SELECT count(*) FROM lanzamiento l WHERE l.partida_id = p.id) AS preguntas,"
            " (SELECT count(DISTINCT r.estudiante_id) FROM respuesta r JOIN lanzamiento l ON l.id = r.lanzamiento_id"
            "  WHERE l.partida_id = p.id) AS participantes"
            " FROM partida p JOIN clase c ON c.id = p.clase_id WHERE c.grupo_id = ?", (grupo_id,)):
        if f["preguntas"]:
            salida.append({"tipo": "juego", **dict(f)})
    for f in conn.execute(
            "SELECT l.id, l.enunciado AS titulo, l.abierto_en AS momento, c.fecha, 1 AS preguntas,"
            " (SELECT count(*) FROM respuesta r WHERE r.lanzamiento_id = l.id) AS participantes"
            " FROM lanzamiento l JOIN clase c ON c.id = l.clase_id WHERE c.grupo_id = ? AND l.partida_id IS NULL",
            (grupo_id,)):
        salida.append({"tipo": "sondeo", **dict(f)})
    return sorted(salida, key=lambda a: a["momento"], reverse=True)


def resultados_partida(conn: sqlite3.Connection, partida_id: str) -> dict:
    partida = obtener_partida(conn, partida_id)
    grupo_id = conn.execute("SELECT grupo_id FROM clase WHERE id = ?", (partida["clase_id"],)).fetchone()[0]
    lanzs = [obtener(conn, f[0]) for f in conn.execute(
        "SELECT id FROM lanzamiento WHERE partida_id = ? ORDER BY abierto_en", (partida_id,))]
    resp: dict[tuple[str, str], dict] = {}
    for f in conn.execute("SELECT r.* FROM respuesta r JOIN lanzamiento l ON l.id = r.lanzamiento_id"
                          " WHERE l.partida_id = ?", (partida_id,)):
        resp[(f["lanzamiento_id"], f["estudiante_id"])] = _respuesta(f)
    estudiantes = []
    for e in grupos.listar_estudiantes(conn, grupo_id):
        fila = [resp.get((l["id"], e["id"])) for l in lanzs]
        if e["retirado"] and not any(fila):
            continue
        estudiantes.append({
            "id": e["id"], "nombre": e["nombre"], "carne": e["carne"],
            "respuestas": [None if r is None else {"correcta": r["correcta"], "puntos": r["puntos"]} for r in fila],
            "aciertos": sum(1 for r in fila if r and r["correcta"]),
            "puntos": sum(r["puntos"] for r in fila if r),
        })
    preguntas = []
    for l in lanzs:
        d = distribucion(conn, l)
        aciertos = conn.execute("SELECT count(*) FROM respuesta WHERE lanzamiento_id = ? AND correcta = 1",
                                (l["id"],)).fetchone()[0]
        preguntas.append({"id": l["id"], "enunciado": l["enunciado"], "tipo": l["tipo"], "respuestas": d["total"],
                          "aciertos": aciertos})
    fecha = conn.execute("SELECT fecha FROM clase WHERE id = ?", (partida["clase_id"],)).fetchone()[0]
    return {"partida": {**{k: partida[k] for k in ("id", "titulo", "empezada_en", "terminada_en")}, "fecha": fecha},
            "preguntas": preguntas, "estudiantes": estudiantes}


def _tabla_partida(r: dict) -> tuple[list[str], list[list]]:
    n = len(r["preguntas"])
    cabeza = ["N.º", "Carné", "Nombre"] + [f"P{i}" for i in range(1, n + 1)] + ["Aciertos", f"De {n}", "Puntos"]
    filas = []
    for i, e in enumerate(r["estudiantes"], 1):
        marcas = ["—" if x is None else ("Bien" if x["correcta"] else "Mal") for x in e["respuestas"]]
        filas.append([i, e["carne"] or "", e["nombre"], *marcas, e["aciertos"], n, e["puntos"]])
    return cabeza, filas


def exportar_partida_csv(conn: sqlite3.Connection, partida_id: str) -> bytes:
    r = resultados_partida(conn, partida_id)
    cabeza, filas = _tabla_partida(r)
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    w.writerow(cabeza)
    w.writerows(filas)
    w.writerow([])
    for i, p in enumerate(r["preguntas"], 1):
        w.writerow([f"P{i}", p["enunciado"]])
    return ("﻿" + salida.getvalue()).encode("utf-8")


def exportar_partida_xlsx(conn: sqlite3.Connection, partida_id: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    r = resultados_partida(conn, partida_id)
    cabeza, filas = _tabla_partida(r)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Resultados"
    hoja.append(cabeza)
    for f in filas:
        hoja.append(f)
    for c in hoja[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="center")
    colores = {"Bien": "E7F3EC", "Mal": "F8D7D3"}
    for fila in hoja.iter_rows(min_row=2, min_col=4, max_col=3 + len(r["preguntas"])):
        for c in fila:
            if c.value in colores:
                c.fill = PatternFill("solid", fgColor=colores[c.value])
            c.alignment = Alignment(horizontal="center")
    hoja.freeze_panes = "D2"
    hoja.column_dimensions["C"].width = max(18, min(45, max((len(f[2]) for f in filas), default=10) + 2))
    preguntas = libro.create_sheet("Preguntas")
    preguntas.append(["N.º", "Enunciado", "Respondieron", "Aciertos"])
    for c in preguntas[1]:
        c.font = Font(bold=True)
    for i, p in enumerate(r["preguntas"], 1):
        preguntas.append([f"P{i}", p["enunciado"], p["respuestas"], p["aciertos"]])
    preguntas.column_dimensions["B"].width = 70
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def notas_para_intercambio(conn: sqlite3.Connection, grupo_id: str) -> list[dict]:
    """Cada juego terminado como una nota: aciertos de N preguntas (sección 7 del SRS)."""
    notas = []
    for a in sorted((a for a in actividades(conn, grupo_id) if a["tipo"] == "juego"), key=lambda a: a["momento"]):
        r = resultados_partida(conn, a["id"])
        n = len(r["preguntas"])
        actividad = f"{a['titulo']} ({a['fecha']})"
        for e in r["estudiantes"]:
            notas.append({"carne": e["carne"], "nombre": e["nombre"], "actividad": actividad,
                          "puntos": e["aciertos"], "de": n})
    return notas


# ------------------------------------------------------------------ anónimo (RF-3.7 y RF-3.8)

def no_entendi(conn: sqlite3.Connection, clase_id: str) -> None:
    conn.execute("INSERT INTO no_entendi(id, clase_id, momento) VALUES (?,?,?)", (nuevo_id(), clase_id, ahora()))


def contar_no_entendi(conn: sqlite3.Connection, clase_id: str) -> int:
    desde = datetime.fromtimestamp(ahora_ms() / 1000 - VENTANA_NO_ENTENDI, timezone.utc)
    corte = desde.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return conn.execute("SELECT count(*) FROM no_entendi WHERE clase_id = ? AND momento >= ?",
                        (clase_id, corte)).fetchone()[0]


def pregunta_anonima(conn: sqlite3.Connection, clase_id: str, texto: str) -> None:
    texto = " ".join(str(texto).split())
    if not texto:
        raise ErrorPregunta("Escriba su pregunta.")
    if len(texto) > MAX_TEXTO_ANONIMO:
        raise ErrorPregunta(f"La pregunta es muy larga (máximo {MAX_TEXTO_ANONIMO} caracteres).")
    conn.execute("INSERT INTO pregunta_anonima(id, clase_id, texto, recibida_en) VALUES (?,?,?,?)",
                 (nuevo_id(), clase_id, texto, ahora()))


def anonimas(conn: sqlite3.Connection, clase_id: str) -> list[dict]:
    return [dict(f) for f in conn.execute(
        "SELECT id, texto, recibida_en, estado FROM pregunta_anonima WHERE clase_id = ? AND estado <> 'oculta'"
        " ORDER BY estado = 'respondida', recibida_en DESC", (clase_id,))]


def marcar_anonima(conn: sqlite3.Connection, anonima_id: str, estado: str) -> str:
    if estado not in ("nueva", "respondida", "oculta"):
        raise ErrorPregunta("Estado desconocido.")
    f = conn.execute("SELECT clase_id FROM pregunta_anonima WHERE id = ?", (anonima_id,)).fetchone()
    if not f:
        raise ErrorPregunta("Esa pregunta ya no está.")
    conn.execute("UPDATE pregunta_anonima SET estado = ? WHERE id = ?", (estado, anonima_id))
    return f[0]
