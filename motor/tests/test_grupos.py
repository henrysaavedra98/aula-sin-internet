import pytest

from aula_motor import grupos


def test_crear_grupo_y_lista(conn):
    g = grupos.crear_grupo(conn, "  Taller   de Algoritmos · G2 ", "Taller de Algoritmos", "Inst. B")
    assert g["nombre"] == "Taller de Algoritmos · G2"
    lista = grupos.agregar_estudiantes(conn, g["id"], ["Ana Ejemplo Pérez", "", "  Bruno Prueba  Castillo "])
    assert [e["nombre"] for e in lista] == ["Ana Ejemplo Pérez", "Bruno Prueba Castillo"]
    assert [e["orden"] for e in lista] == [1, 2]
    assert grupos.obtener_grupo(conn, g["id"])["estudiantes"] == 2


def test_errores_en_espanol(conn):
    with pytest.raises(grupos.ErrorGrupo, match="nombre del grupo"):
        grupos.crear_grupo(conn, "   ")
    with pytest.raises(grupos.ErrorGrupo, match="no existe"):
        grupos.obtener_grupo(conn, "nada")


def test_ejemplo_una_sola_vez(conn):
    a = grupos.sembrar_ejemplo(conn)
    b = grupos.sembrar_ejemplo(conn)
    assert a["id"] == b["id"] and a["estudiantes"] == len(grupos.NOMBRES_DE_EJEMPLO)
