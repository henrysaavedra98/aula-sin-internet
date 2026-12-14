from aula_motor.db import conectar


def test_migraciones_al_dia(conn):
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
    tablas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"grupo", "estudiante", "dispositivo", "clase", "conexion", "ajuste"} <= tablas


def test_migrar_dos_veces_no_cambia_nada(tmp_path):
    ruta = tmp_path / "aula.db"
    conectar(ruta).close()
    c = conectar(ruta)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 3
    c.close()
