import pytest

from aula_motor import grupos, respaldo
from aula_motor.db import conectar


def test_respaldar_y_restaurar(tmp_path):
    conn = conectar(tmp_path / "aula.db")
    g = grupos.sembrar_ejemplo(conn)
    r = respaldo.crear(conn, tmp_path)
    assert r["nombre"].startswith("aula-respaldo-") and r["bytes"] > 0
    # después del respaldo se borra un grupo por error…
    grupos.archivar_grupo(conn, g["id"])
    grupos.crear_grupo(conn, "Grupo nuevo")
    resultado = respaldo.restaurar(conn, tmp_path, r["nombre"])
    assert [x["nombre"] for x in grupos.listar_grupos(conn)] == ["Taller de Algoritmos · G1"]
    # …y queda una copia de lo que había antes de restaurar
    nombres = [x["nombre"] for x in respaldo.listar(tmp_path)]
    assert resultado["copia_de_lo_anterior"] in nombres
    conn.close()


def test_no_restaura_lo_que_no_es_un_respaldo(tmp_path):
    conn = conectar(tmp_path / "aula.db")
    with pytest.raises(respaldo.ErrorRespaldo, match="no es un respaldo"):
        respaldo.restaurar(conn, tmp_path, "../aula.db")
    danado = respaldo.carpeta(tmp_path) / "aula-respaldo-20270101-120000.zip"
    danado.write_bytes(b"no es un zip")
    with pytest.raises(respaldo.ErrorRespaldo, match="dañado"):
        respaldo.restaurar(conn, tmp_path, danado.name)
    conn.close()
