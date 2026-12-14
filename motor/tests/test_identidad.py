import pytest

from aula_motor import grupos, identidad

ANDROID = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"


def ids(conn, grupo):
    return [e["id"] for e in grupos.listar_estudiantes(conn, grupo["id"])]


def test_primer_telefono_queda_activo(conn, grupo):
    ana = ids(conn, grupo)[0]
    d, token = identidad.elegir_nombre(conn, grupo["id"], ana, None, ANDROID)
    assert d["estado"] == "activo" and d["estudiante_nombre"] == "Ana Ejemplo Pérez"
    assert d["descripcion"] == "Android · Chrome"
    # en la base no queda el token, solo su hash
    assert conn.execute("SELECT count(*) FROM dispositivo WHERE token_hash = ?", (token,)).fetchone()[0] == 0
    assert identidad.dispositivo_por_token(conn, grupo["id"], token)["id"] == d["id"]


def test_segundo_telefono_para_el_mismo_nombre_queda_pendiente(conn, grupo):
    ana = ids(conn, grupo)[0]
    primero, _ = identidad.elegir_nombre(conn, grupo["id"], ana, None)
    segundo, _ = identidad.elegir_nombre(conn, grupo["id"], ana, None)
    assert segundo["estado"] == "pendiente"
    # el docente aprueba: el nuevo queda activo y el anterior, liberado
    identidad.aprobar(conn, segundo["id"])
    assert identidad.obtener(conn, segundo["id"])["estado"] == "activo"
    assert identidad.obtener(conn, primero["id"])["estado"] == "liberado"


def test_rechazar_devuelve_a_la_lista(conn, grupo):
    ana, bruno = ids(conn, grupo)[:2]
    identidad.elegir_nombre(conn, grupo["id"], ana, None)
    intruso, token = identidad.elegir_nombre(conn, grupo["id"], ana, None)
    identidad.rechazar(conn, intruso["id"])
    assert identidad.obtener(conn, intruso["id"])["estado"] == "liberado"
    # vuelve a elegir con el mismo token, ahora su propio nombre
    d, mismo = identidad.elegir_nombre(conn, grupo["id"], bruno, token)
    assert d["id"] == intruso["id"] and d["estado"] == "activo" and mismo == token


def test_no_se_elige_dos_veces_ni_expulsado(conn, grupo):
    ana, bruno = ids(conn, grupo)[:2]
    d, token = identidad.elegir_nombre(conn, grupo["id"], ana, None)
    with pytest.raises(identidad.ErrorIdentidad, match="ya eligió"):
        identidad.elegir_nombre(conn, grupo["id"], bruno, token)
    identidad.expulsar(conn, d["id"])
    with pytest.raises(identidad.ErrorIdentidad, match="quitó el acceso"):
        identidad.elegir_nombre(conn, grupo["id"], bruno, token)
    identidad.readmitir(conn, d["id"])
    assert identidad.elegir_nombre(conn, grupo["id"], bruno, token)[0]["estado"] == "activo"


def test_corregir_y_liberar_todos(conn, grupo):
    ana, bruno = ids(conn, grupo)[:2]
    d_ana, _ = identidad.elegir_nombre(conn, grupo["id"], ana, None)
    d_bruno, _ = identidad.elegir_nombre(conn, grupo["id"], bruno, None)
    # el teléfono de «Ana» era en realidad de Bruno
    identidad.corregir(conn, d_ana["id"], bruno)
    assert identidad.obtener(conn, d_ana["id"])["estudiante_nombre"] == "Bruno Prueba Castillo"
    assert identidad.obtener(conn, d_bruno["id"])["estado"] == "liberado"
    assert identidad.liberar_todos(conn, grupo["id"]) == 1


def test_nombre_de_otro_grupo(conn, grupo):
    otro = grupos.crear_grupo(conn, "Otro grupo")
    grupos.agregar_estudiantes(conn, otro["id"], ["Persona Inventada"])
    ajeno = grupos.listar_estudiantes(conn, otro["id"])[0]["id"]
    with pytest.raises(identidad.ErrorIdentidad, match="no está en la lista"):
        identidad.elegir_nombre(conn, grupo["id"], ajeno, None)
