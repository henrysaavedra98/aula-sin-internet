import pytest

from aula_motor import grupos, identidad


def test_agregar_no_repite_por_nombre_ni_por_carne(conn, grupo):
    antes = grupo["estudiantes"]
    lista = grupos.agregar_estudiantes(conn, grupo["id"], [
        "ana ejemplo perez",                                     # ya está (sin tildes ni mayúsculas)
        {"nombre": "Nueva Inventada Paz", "carne": "2026-0099"},
        {"nombre": "Otra Persona", "carne": "20260099"},          # mismo carné escrito distinto
    ])
    assert len(lista) == antes + 1
    assert lista[-1]["carne"] == "2026-0099"


def test_editar_retirar_y_quitar(conn, grupo):
    ana, bruno = grupos.listar_estudiantes(conn, grupo["id"])[:2]
    e = grupos.editar_estudiante(conn, ana["id"], nombre="Ana  Ejemplo Pérez de Prueba", carne="2026-0001")
    assert e["nombre"] == "Ana Ejemplo Pérez de Prueba"
    with pytest.raises(grupos.ErrorGrupo, match="ya es de"):
        grupos.editar_estudiante(conn, bruno["id"], carne="2026 0001")
    with pytest.raises(grupos.ErrorGrupo, match="Ya hay otro estudiante"):
        grupos.editar_estudiante(conn, bruno["id"], nombre="ana ejemplo perez de prueba")
    # al retirar, su teléfono queda libre
    d, _ = identidad.elegir_nombre(conn, grupo["id"], bruno["id"], None)
    grupos.editar_estudiante(conn, bruno["id"], retirado=True)
    assert identidad.obtener(conn, d["id"])["estado"] == "liberado"
    assert grupos.obtener_grupo(conn, grupo["id"])["estudiantes"] == grupo["estudiantes"] - 1
    grupos.quitar_estudiante(conn, ana["id"])
    assert ana["id"] not in [x["id"] for x in grupos.listar_estudiantes(conn, grupo["id"])]


def test_ordenar(conn, grupo):
    ids = [e["id"] for e in grupos.listar_estudiantes(conn, grupo["id"])]
    nuevo = grupos.ordenar_estudiantes(conn, grupo["id"], [ids[2], ids[0]])
    assert [e["id"] for e in nuevo][:3] == [ids[2], ids[0], ids[1]]
    with pytest.raises(grupos.ErrorGrupo):
        grupos.ordenar_estudiantes(conn, grupo["id"], ["no-existe"])


def test_renombrar_y_archivar(conn, grupo):
    g = grupos.editar_grupo(conn, grupo["id"], "Taller de Algoritmos · G1 (noche)", "Taller de Algoritmos", "Inst. B")
    assert g["institucion"] == "Inst. B"
    grupos.archivar_grupo(conn, grupo["id"])
    assert grupos.listar_grupos(conn) == [] and len(grupos.listar_archivados(conn)) == 1
    grupos.archivar_grupo(conn, grupo["id"], False)
    assert len(grupos.listar_grupos(conn)) == 1
