"""Leer la lista de un grupo desde Excel (.xlsx) o CSV (RF-1.2).

Busca la fila de encabezados (carné, nombre, o apellidos y nombres por separado) entre las 30 primeras. Si no hay
encabezados, toma la primera columna con texto como lista de nombres. Antes de guardar, el docente ve la vista
previa con los avisos: filas sin nombre, nombres o carnés repetidos y estudiantes que ya estaban en el grupo.

Los nombres quedan como los escribe la lista oficial (con apellidos y nombres en columnas aparte: «Apellidos
Nombres»), para que coincidan con Asistente Docente.
"""

from __future__ import annotations

import base64
import binascii
import csv
import io
import re
import unicodedata
import zipfile

MAX_ARCHIVO = 5 * 1024 * 1024
MAX_FILAS = 500

CARNE = re.compile(r"^(no\.?\s*)?carn[e]t?\b|^carnet$|^codigo( del)? (estudiante|alumno)$|^matricula$|^cedula$|^id$")
NOMBRE = re.compile(r"^(estud\w*|nombres? (y|completo).*|apellidos? y nombres?|nombre del (estudiante|alumno)"
                    r"|nombre completo|alumnos?|nombre)$")
APELLIDOS = re.compile(r"^(primer )?apellidos?$")
NOMBRES = re.compile(r"^nombres?$")
PIE = re.compile(r"^(total|firma|docente|observaciones?|masculino|femenino|varones|mujeres|hombres)\b")


class ErrorImportar(ValueError):
    pass


def plano(texto) -> str:
    """Sin tildes, sin mayúsculas y con un solo espacio: para comparar nombres."""
    t = unicodedata.normalize("NFD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def clave_carne(valor) -> str | None:
    """El carné para comparar: «2025-0001u» = «20250001U»."""
    texto = _carne(valor)
    return re.sub(r"[^0-9A-Z]", "", texto.upper()) or None if texto else None


def _carne(valor) -> str | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = str(valor).strip()
    return texto or None


def _limpio(valor) -> str:
    return re.sub(r"\s+", " ", str(valor or "")).strip()


# ------------------------------------------------------------------ lectura del archivo

def leer_filas(nombre_archivo: str, contenido: bytes) -> list[list]:
    if len(contenido) > MAX_ARCHIVO:
        raise ErrorImportar("El archivo es demasiado grande: hasta 5 MB.")
    nombre = nombre_archivo.lower()
    if nombre.endswith(".xlsx") or contenido[:2] == b"PK":
        return _filas_xlsx(contenido)
    if nombre.endswith(".xls"):
        raise ErrorImportar("Ese es el formato viejo de Excel (.xls). Ábralo en Excel y guárdelo como «Libro de Excel"
                            " (.xlsx)» o como CSV.")
    if nombre.endswith((".csv", ".txt", ".tsv")):
        return _filas_csv(contenido)
    raise ErrorImportar("La app lee listas en Excel (.xlsx) o CSV.")


def _filas_xlsx(contenido: bytes) -> list[list]:
    from openpyxl import load_workbook

    try:
        libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise ErrorImportar("No se pudo leer ese archivo de Excel. ¿Está dañado o protegido con contraseña?") from e
    # La hoja con la lista: la primera que tenga encabezados reconocibles; si ninguna, la primera con datos.
    candidata = None
    for hoja in libro.worksheets:
        filas = [list(f) for _, f in zip(range(MAX_FILAS + 40), hoja.iter_rows(values_only=True))]
        filas = [f for f in filas if any(c not in (None, "") for c in f)]
        if not filas:
            continue
        if _encabezados(filas):
            libro.close()
            return filas
        candidata = candidata or filas
    libro.close()
    if candidata is None:
        raise ErrorImportar("El archivo de Excel está vacío.")
    return candidata


def _filas_csv(contenido: bytes) -> list[list]:
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            texto = contenido.decode(codificacion)
            break
        except UnicodeDecodeError:
            continue
    else:
        texto = contenido.decode("latin-1")
    muestra = texto[:4096]
    try:
        dialecto = csv.Sniffer().sniff(muestra, delimiters=";,\t|")
        separador = dialecto.delimiter
    except csv.Error:
        separador = ";" if muestra.count(";") > muestra.count(",") else ","
    filas = [f for f in csv.reader(io.StringIO(texto), delimiter=separador) if any(c.strip() for c in f)]
    if not filas:
        raise ErrorImportar("El archivo CSV está vacío.")
    return filas[: MAX_FILAS + 40]


# ------------------------------------------------------------------ interpretación

def _encabezados(filas: list[list]) -> tuple[int, dict[str, int]] | None:
    for i, fila in enumerate(filas[:30]):
        cols: dict[str, int] = {}
        for j, celda in enumerate(fila):
            f = plano(celda).rstrip(":").strip()
            if "carne" not in cols and CARNE.match(f):
                cols["carne"] = j
            elif "nombre" not in cols and NOMBRE.match(f):
                cols["nombre"] = j
            elif "apellidos" not in cols and APELLIDOS.match(f):
                cols["apellidos"] = j
            elif "nombres" not in cols and NOMBRES.match(f):
                cols["nombres"] = j
        if "nombres" in cols and "apellidos" not in cols and "nombre" not in cols:
            cols["nombre"] = cols.pop("nombres")  # una sola columna «Nombres»: es el nombre completo
        if "nombre" in cols or ("apellidos" in cols and "nombres" in cols):
            return i, cols
    return None


def interpretar(filas: list[list]) -> dict:
    """Las filas del archivo → estudiantes, con lo que se reconoció y los avisos."""
    enc = _encabezados(filas)
    avisos: list[str] = []
    if enc:
        inicio, cols = enc
        cuerpo = filas[inicio + 1:]
        columnas = {k: _limpio(filas[inicio][j]) for k, j in cols.items()}
    else:
        # Sin encabezados: la primera columna con texto que no sea número.
        j = next((j for j in range(max(len(f) for f in filas))
                  if sum(1 for f in filas[:20] if j < len(f) and _limpio(f[j]) and not _limpio(f[j]).isdigit()) >= 2),
                 None)
        if j is None:
            raise ErrorImportar("No se encontró ninguna columna con nombres. Revise que el archivo tenga la lista.")
        cols, cuerpo = {"nombre": j}, filas
        columnas = {"nombre": f"columna {j + 1}"}
        avisos.append("El archivo no tiene encabezados: se tomó la columna con nombres. Revise la vista previa.")

    def celda(fila, clave):
        j = cols.get(clave)
        return fila[j] if j is not None and j < len(fila) else None

    estudiantes, vacias, seguidas = [], 0, 0
    for fila in cuerpo:
        if "nombre" in cols:
            nombre = _limpio(celda(fila, "nombre"))
        else:
            nombre = _limpio(f"{celda(fila, 'apellidos') or ''} {celda(fila, 'nombres') or ''}")
        if not nombre:
            vacias += 1
            seguidas += 1
            if seguidas >= 3 and estudiantes:
                break  # fin de la lista: lo que sigue suelen ser firmas o totales
            continue
        seguidas = 0
        if PIE.match(plano(nombre)):
            break
        if nombre.replace(" ", "").isdigit():
            continue
        if len(nombre) > 120:
            nombre = nombre[:120]
            avisos.append(f"Un nombre muy largo se recortó: «{nombre[:40]}…».")
        estudiantes.append({"carne": _carne(celda(fila, "carne")), "nombre": nombre})
        if len(estudiantes) >= MAX_FILAS:
            avisos.append(f"La lista tiene más de {MAX_FILAS} estudiantes: solo se leen los primeros {MAX_FILAS}.")
            break
    if not estudiantes:
        raise ErrorImportar("No se encontró ningún estudiante en el archivo.")
    if vacias:
        avisos.append(f"Se saltaron {vacias} {'fila vacía' if vacias == 1 else 'filas vacías'}.")
    return {"columnas": columnas, "estudiantes": estudiantes, "avisos": avisos}


def vista_previa(nombre_archivo: str, contenido_base64: str, existentes: list[dict] | None = None) -> dict:
    """Lo que el docente revisa antes de guardar. Marca repetidos y los que ya están en el grupo."""
    try:
        contenido = base64.b64decode(contenido_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ErrorImportar("El archivo no llegó completo. Vuelva a elegirlo.") from e
    datos = interpretar(leer_filas(nombre_archivo, contenido))
    ya_nombres = {plano(e["nombre"]) for e in existentes or []}
    ya_carnes = {clave_carne(e.get("carne")) for e in existentes or []} - {None}
    vistos_n: set[str] = set()
    vistos_c: set[str] = set()
    repetidos = ya_estan = 0
    for e in datos["estudiantes"]:
        n, c = plano(e["nombre"]), clave_carne(e["carne"])
        if (c and c in ya_carnes) or n in ya_nombres:
            e["estado"] = "ya_esta"
            ya_estan += 1
        elif n in vistos_n or (c and c in vistos_c):
            e["estado"] = "repetido"
            repetidos += 1
        else:
            e["estado"] = "nuevo"
        vistos_n.add(n)
        if c:
            vistos_c.add(c)
    if repetidos:
        datos["avisos"].append(f"{repetidos} {'estudiante aparece' if repetidos == 1 else 'estudiantes aparecen'}"
                               " dos veces en el archivo: se agrega una sola vez.")
    if ya_estan:
        datos["avisos"].append(f"{ya_estan} {'ya estaba' if ya_estan == 1 else 'ya estaban'} en el grupo: no se"
                               " repite.")
    datos["nuevos"] = sum(1 for e in datos["estudiantes"] if e["estado"] == "nuevo")
    return datos
