"""Asistencia con un código que cambia cada 15 segundos (M2, RF-2.x del SRS).

El código es `HMAC-SHA256(clave de la clase, número de ventana)` llevado a 4 letras de un alfabeto sin letras que se
confunden. La clave se crea al abrir la clase y vive solo en memoria. Se acepta la ventana actual y la anterior, para
quien lo escribe justo en el cambio.

En una clase en la que se pasó lista, un estudiante sin marca cuenta como ausente.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from . import en_vivo, grupos
from .db import ahora, nuevo_id
from .punto_de_acceso import LETRAS

VENTANA = 15          # segundos que dura cada código
LARGO = 4
ESTADOS = ("presente", "tarde", "ausente", "justificado")
NOMBRE_ESTADO = {"presente": "Presente", "tarde": "Tarde", "ausente": "Ausente", "justificado": "Justificado"}


class ErrorAsistencia(ValueError):
    pass


# ------------------------------------------------------------------ el código

def ventana(t: float | None = None) -> int:
    return int((time.time() if t is None else t) // VENTANA)


def codigo(clave: bytes, numero: int) -> str:
    resumen = hmac.new(clave, str(numero).encode(), hashlib.sha256).digest()
    n = int.from_bytes(resumen[:8], "big")
    letras = []
    for _ in range(LARGO):
        n, r = divmod(n, len(LETRAS))
        letras.append(LETRAS[r])
    return "".join(letras)


def limpiar(escrito: str) -> str:
    """Lo que escribió el estudiante, sin espacios ni guiones y en mayúsculas."""
    return "".join(c for c in escrito.upper() if c.isalnum())[:12]


def es_valido(clave: bytes, escrito: str, t: float | None = None) -> bool:
    e = limpiar(escrito)
    if len(e) != LARGO:
        return False
    actual = ventana(t)
    # compare_digest en las dos, sin cortar antes: no se filtra por el tiempo cuál de las dos coincidió
    return bool(hmac.compare_digest(e, codigo(clave, actual)) | hmac.compare_digest(e, codigo(clave, actual - 1)))


def cambia_en(t: float | None = None) -> float:
    """Momento (segundos desde 1970) en que cambia el código actual."""
    return (ventana(t) + 1) * VENTANA


# ------------------------------------------------------------------ pasar lista

def _clase(conn: sqlite3.Connection, clase_id: str) -> sqlite3.Row:
    fila = conn.execute("SELECT * FROM clase WHERE id = ?", (clase_id,)).fetchone()
    if not fila:
        raise ErrorAsistencia("Esa clase no existe.")
    return fila


def empezar(conn: sqlite3.Connection, clase_id: str, minutos_tarde: int | None = None) -> None:
    """Empieza (o vuelve a abrir) la toma de asistencia. Las marcas que ya había se conservan."""
    clase = _clase(conn, clase_id)
    if minutos_tarde is not None and not 0 <= minutos_tarde <= 600:
        raise ErrorAsistencia("Los minutos para «tarde» tienen que estar entre 0 y 600.")
    t = ahora()
    tarde = clase["tarde_desde"]
    if minutos_tarde is not None:
        tarde = _sumar_minutos(t, minutos_tarde)
    conn.execute("UPDATE clase SET asistencia_desde = coalesce(asistencia_desde, ?), asistencia_hasta = NULL,"
                 " tarde_desde = ? WHERE id = ?", (t, tarde, clase_id))


def terminar(conn: sqlite3.Connection, clase_id: str) -> None:
    conn.execute("UPDATE clase SET asistencia_hasta = ? WHERE id = ? AND asistencia_desde IS NOT NULL"
                 " AND asistencia_hasta IS NULL", (ahora(), clase_id))


def abierta(conn: sqlite3.Connection, clase_id: str) -> bool:
    c = _clase(conn, clase_id)
    return c["asistencia_desde"] is not None and c["asistencia_hasta"] is None


def _sumar_minutos(iso: str, minutos: int) -> str:
    t = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc) + timedelta(minutes=minutos)
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def marca_de(conn: sqlite3.Connection, clase_id: str, estudiante_id: str) -> dict | None:
    fila = conn.execute("SELECT estado, via, marcada_en FROM asistencia WHERE clase_id = ? AND estudiante_id = ?",
                        (clase_id, estudiante_id)).fetchone()
    return dict(fila) if fila else None


def marcar_desde_telefono(conn: sqlite3.Connection, clase_id: str, dispositivo: dict, via: str) -> dict:
    """El estudiante escribió bien el código (o vino por el QR). Devuelve su marca.

    - Si ya tenía marca, se deja como está (también si se la puso el docente).
    - Un teléfono marca a un solo estudiante por clase (RF-2.4).
    """
    if via not in ("codigo", "qr"):
        raise ErrorAsistencia("Vía desconocida.")
    clase = _clase(conn, clase_id)
    if clase["asistencia_desde"] is None or clase["asistencia_hasta"] is not None:
        raise ErrorAsistencia("Ahora no se está pasando lista.")
    if dispositivo.get("estado") != "activo" or not dispositivo.get("estudiante_id"):
        raise ErrorAsistencia("Primero elija su nombre en la lista.")
    estudiante_id = dispositivo["estudiante_id"]
    ya = marca_de(conn, clase_id, estudiante_id)
    if ya:
        return ya
    otro = conn.execute("SELECT 1 FROM asistencia WHERE clase_id = ? AND dispositivo_id = ? AND estudiante_id <> ?",
                        (clase_id, dispositivo["id"], estudiante_id)).fetchone()
    if otro:
        raise ErrorAsistencia("Este teléfono ya marcó la asistencia de otro estudiante en esta clase. Avísele a su docente.")
    t = ahora()
    estado = "tarde" if clase["tarde_desde"] and t >= clase["tarde_desde"] else "presente"
    conn.execute("INSERT INTO asistencia(id, clase_id, estudiante_id, estado, via, dispositivo_id, marcada_en)"
                 " VALUES (?,?,?,?,?,?,?)", (nuevo_id(), clase_id, estudiante_id, estado, via, dispositivo["id"], t))
    return {"estado": estado, "via": via, "marcada_en": t}


def marcar_a_mano(conn: sqlite3.Connection, clase_id: str, estudiante_id: str, estado: str | None) -> None:
    """El docente pone o cambia una marca (RF-2.6). `None` la quita: vuelve a «sin marcar»."""
    clase = _clase(conn, clase_id)
    if clase["asistencia_desde"] is None:
        raise ErrorAsistencia("En esa clase no se pasó lista.")
    est = conn.execute("SELECT grupo_id FROM estudiante WHERE id = ? AND borrado_en IS NULL",
                       (estudiante_id,)).fetchone()
    if not est or est["grupo_id"] != clase["grupo_id"]:
        raise ErrorAsistencia("Ese estudiante no es de este grupo.")
    if estado is None:
        conn.execute("DELETE FROM asistencia WHERE clase_id = ? AND estudiante_id = ?", (clase_id, estudiante_id))
        return
    if estado not in ESTADOS:
        raise ErrorAsistencia("Estado de asistencia desconocido.")
    conn.execute(
        "INSERT INTO asistencia(id, clase_id, estudiante_id, estado, via, marcada_en) VALUES (?,?,?,?, 'docente', ?)"
        " ON CONFLICT(clase_id, estudiante_id) DO UPDATE SET estado = excluded.estado, via = 'docente',"
        " marcada_en = excluded.marcada_en", (nuevo_id(), clase_id, estudiante_id, estado, ahora()))


def lista_de_clase(conn: sqlite3.Connection, clase_id: str) -> list[dict]:
    """Cada estudiante del grupo (sin retirados) con su marca en esta clase, o `None`."""
    clase = _clase(conn, clase_id)
    marcas = {f["estudiante_id"]: dict(f) for f in conn.execute(
        "SELECT estudiante_id, estado, via, marcada_en FROM asistencia WHERE clase_id = ?", (clase_id,))}
    salida = []
    for e in grupos.listar_estudiantes(conn, clase["grupo_id"]):
        m = marcas.get(e["id"])
        if e["retirado"] and not m:
            continue
        salida.append({"estudiante_id": e["id"], "nombre": e["nombre"], "carne": e["carne"],
                       "estado": m["estado"] if m else None, "via": m["via"] if m else None,
                       "marcada_en": m["marcada_en"] if m else None})
    return salida


def resumen(lista: list[dict]) -> dict:
    cuenta = {e: 0 for e in ESTADOS}
    sin_marca = 0
    for f in lista:
        if f["estado"]:
            cuenta[f["estado"]] += 1
        else:
            sin_marca += 1
    return {**cuenta, "sin_marca": sin_marca, "en_clase": cuenta["presente"] + cuenta["tarde"]}


# ------------------------------------------------------------------ historial y exportar

def historial(conn: sqlite3.Connection, grupo_id: str) -> dict:
    """Todas las clases del grupo en que se pasó lista, y la marca de cada estudiante en cada una."""
    grupo = grupos.obtener_grupo(conn, grupo_id)
    clases = [dict(f) for f in conn.execute(
        "SELECT id, fecha, abierta_en, asistencia_desde, asistencia_hasta FROM clase"
        " WHERE grupo_id = ? AND asistencia_desde IS NOT NULL ORDER BY abierta_en", (grupo_id,))]
    por_fecha: dict[str, int] = {}
    for c in clases:
        por_fecha[c["fecha"]] = por_fecha.get(c["fecha"], 0) + 1
        c["titulo"] = c["fecha"] if por_fecha[c["fecha"]] == 1 else f"{c['fecha']} ({por_fecha[c['fecha']]})"
    marcas: dict[tuple[str, str], str] = {}
    for f in conn.execute("SELECT a.clase_id, a.estudiante_id, a.estado FROM asistencia a JOIN clase c"
                          " ON c.id = a.clase_id WHERE c.grupo_id = ?", (grupo_id,)):
        marcas[(f["clase_id"], f["estudiante_id"])] = f["estado"]
    estudiantes = []
    for e in grupos.listar_estudiantes(conn, grupo_id):
        fila = [marcas.get((c["id"], e["id"])) for c in clases]
        if e["retirado"] and not any(fila):
            continue
        efectivas = [m or "ausente" for m in fila]
        estudiantes.append({"id": e["id"], "nombre": e["nombre"], "carne": e["carne"], "retirado": e["retirado"],
                            "marcas": fila,
                            "totales": {s: efectivas.count(s) for s in ESTADOS}})
    return {"grupo": grupo, "clases": clases, "estudiantes": estudiantes}


def _tabla(h: dict) -> tuple[list[str], list[list]]:
    hay_retirados = any(e["retirado"] for e in h["estudiantes"])
    cabeza = ["N.º", "Carné", "Nombre"] + [c["titulo"] for c in h["clases"]] + [
        "Presentes", "Tardes", "Ausencias", "Justificadas"] + (["Situación"] if hay_retirados else [])
    filas = []
    for i, e in enumerate(h["estudiantes"], 1):
        t = e["totales"]
        filas.append([i, e["carne"] or "", e["nombre"]]
                     + [NOMBRE_ESTADO[m or "ausente"] for m in e["marcas"]]
                     + [t["presente"], t["tarde"], t["ausente"], t["justificado"]]
                     + (["Retirado" if e["retirado"] else ""] if hay_retirados else []))
    return cabeza, filas


def exportar_csv(conn: sqlite3.Connection, grupo_id: str) -> bytes:
    """CSV con punto y coma y BOM: así lo abre bien Excel en español."""
    cabeza, filas = _tabla(historial(conn, grupo_id))
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    w.writerow(cabeza)
    w.writerows(filas)
    return ("﻿" + salida.getvalue()).encode("utf-8")


def exportar_xlsx(conn: sqlite3.Connection, grupo_id: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    h = historial(conn, grupo_id)
    cabeza, filas = _tabla(h)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Asistencia"
    hoja.append(cabeza)
    for f in filas:
        hoja.append(f)
    negrita = Font(bold=True)
    for celda in hoja[1]:
        celda.font = negrita
        celda.alignment = Alignment(horizontal="center", wrap_text=True)
    colores = {"Ausente": "F8D7D3", "Tarde": "FCEBC2", "Justificado": "DCE8F5"}
    primera, ultima = 4, 3 + len(h["clases"])
    for fila in hoja.iter_rows(min_row=2, min_col=primera, max_col=ultima):
        for celda in fila:
            if celda.value in colores:
                celda.fill = PatternFill("solid", fgColor=colores[celda.value])
            celda.alignment = Alignment(horizontal="center")
    hoja.freeze_panes = "D2"
    hoja.column_dimensions["A"].width = 5
    hoja.column_dimensions["B"].width = 12
    hoja.column_dimensions["C"].width = max(18, min(45, max((len(f[2]) for f in filas), default=10) + 2))
    for i in range(primera, len(cabeza) + 1):
        hoja.column_dimensions[get_column_letter(i)].width = 13
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def exportar_intercambio(conn: sqlite3.Connection, grupo_id: str) -> bytes:
    """El archivo `.aula.json` (sección 7 del SRS) que leerá Asistente Docente: lista, asistencia y, como notas, los
    aciertos de cada juego."""
    h = historial(conn, grupo_id)
    asistencia = []
    for e in h["estudiantes"]:
        for c, m in zip(h["clases"], e["marcas"]):
            asistencia.append({"carne": e["carne"], "nombre": e["nombre"], "fecha": c["fecha"],
                               "hora": _hora_local(c["abierta_en"]), "estado": m or "ausente"})
    datos = {
        "formato": "aula-sin-internet/intercambio",
        "version": 1,
        "grupo": {"nombre": h["grupo"]["nombre"], "asignatura": h["grupo"]["asignatura"],
                  "institucion": h["grupo"]["institucion"]},
        "estudiantes": [{"carne": e["carne"], "nombre": e["nombre"], "retirado": bool(e["retirado"])}
                        for e in h["estudiantes"]],
        "asistencia": asistencia,
        "notas": en_vivo.notas_para_intercambio(conn, grupo_id),
    }
    return json.dumps(datos, ensure_ascii=False, indent=2).encode("utf-8")


def _hora_local(iso: str) -> str:
    t = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).astimezone()
    return t.strftime("%H:%M")


FORMATOS = {
    "xlsx": (exportar_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "csv": (exportar_csv, "text/csv; charset=utf-8", ".csv"),
    "aula": (exportar_intercambio, "application/json", ".aula.json"),
}
