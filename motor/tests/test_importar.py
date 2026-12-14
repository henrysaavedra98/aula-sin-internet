"""Leer listas de Excel y CSV. Todos los nombres son inventados."""

import base64
import io

import pytest
from openpyxl import Workbook

from aula_motor import importar


def b64(datos: bytes) -> str:
    return base64.b64encode(datos).decode()


def xlsx(filas: list[list], hojas_antes: int = 0) -> bytes:
    libro = Workbook()
    hoja = libro.active
    for i in range(hojas_antes):
        libro.create_sheet(f"Portada {i}", 0)["A1"] = "Universidad de Ejemplo"
    for f in filas:
        hoja.append(f)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def test_excel_con_apellidos_y_nombres_aparte_y_pie():
    archivo = xlsx([
        ["Inst. A · Lista oficial"],
        [],
        ["No.", "Carné", "Apellidos", "Nombres"],
        [1, "2026-0001", "Ejemplo Pérez", "Ana"],
        [2, 20260002.0, "Prueba Castillo", "Bruno"],
        [3, "", "", ""],
        ["Total", "", "2", ""],
    ], hojas_antes=1)
    r = importar.vista_previa("lista.xlsx", b64(archivo))
    assert [e["nombre"] for e in r["estudiantes"]] == ["Ejemplo Pérez Ana", "Prueba Castillo Bruno"]
    assert [e["carne"] for e in r["estudiantes"]] == ["2026-0001", "20260002"]
    assert r["nuevos"] == 2


def test_csv_con_punto_y_coma_y_tildes_de_windows():
    texto = "Carnet;Nombre completo\n2026-0001;Ana Ejemplo Pérez\n2026-0002;Íñigo Muestra Núñez\n"
    r = importar.vista_previa("lista.csv", b64(texto.encode("cp1252")))
    assert [e["nombre"] for e in r["estudiantes"]] == ["Ana Ejemplo Pérez", "Íñigo Muestra Núñez"]


def test_sin_encabezados_toma_la_columna_de_nombres():
    texto = "1,Ana Ejemplo Pérez\n2,Bruno Prueba Castillo\n3,Carla Muestra Rivas\n"
    r = importar.vista_previa("lista.csv", b64(texto.encode()))
    assert len(r["estudiantes"]) == 3
    assert any("no tiene encabezados" in a for a in r["avisos"])


def test_repetidos_y_los_que_ya_estan():
    texto = "Nombre,Carné\nAna Ejemplo Pérez,1\nana ejemplo perez,2\nBruno Prueba Castillo,3\nCarla Muestra Rivas,4\n"
    existentes = [{"nombre": "Bruno Prueba Castillo", "carne": None}]
    r = importar.vista_previa("lista.csv", b64(texto.encode()), existentes)
    assert [e["estado"] for e in r["estudiantes"]] == ["nuevo", "repetido", "ya_esta", "nuevo"]
    assert r["nuevos"] == 2


@pytest.mark.parametrize("nombre, contenido, mensaje", [
    ("viejo.xls", b"\xd0\xcf\x11\xe0", "formato viejo"),
    ("foto.jpg", b"\xff\xd8", r"lee listas en Excel \(\.xlsx\) o CSV"),
    ("vacia.csv", b"\n\n", "vacío"),
    ("danado.xlsx", b"PK\x03\x04basura", "No se pudo leer"),
])
def test_errores_en_espanol(nombre, contenido, mensaje):
    with pytest.raises(importar.ErrorImportar, match=mensaje):
        importar.vista_previa(nombre, b64(contenido))
