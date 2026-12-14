"""Asistencia (M2): el código que cambia, las marcas, el historial y la exportación. Solo datos inventados."""

from __future__ import annotations

import asyncio
import csv
import io
import json

import httpx
import pytest
from openpyxl import load_workbook

from aula_motor import asistencia, grupos, identidad
from aula_motor.api_docente import crear_app, nombre_de_archivo
from aula_motor.clase import Aula
from aula_motor.punto_de_acceso import LETRAS

from .conftest import puerto_libre

TOKEN = "token-de-prueba-0123456789"
CLAVE = b"k" * 32


# ------------------------------------------------------------------ el código

def test_codigo_de_cuatro_letras_sin_confusas():
    for v in range(500):
        c = asistencia.codigo(CLAVE, v)
        assert len(c) == 4 and all(x in LETRAS for x in c)
    assert not set("0O1IL") & set(LETRAS)
    # cambia de una ventana a la otra y depende de la clave
    assert len({asistencia.codigo(CLAVE, v) for v in range(50)}) > 45
    assert asistencia.codigo(CLAVE, 7) != asistencia.codigo(b"x" * 32, 7)


def test_vale_la_ventana_actual_y_la_anterior():
    t = 1_000_000 * asistencia.VENTANA + 3
    v = asistencia.ventana(t)
    assert asistencia.es_valido(CLAVE, asistencia.codigo(CLAVE, v), t)
    assert asistencia.es_valido(CLAVE, asistencia.codigo(CLAVE, v - 1), t)
    assert not asistencia.es_valido(CLAVE, asistencia.codigo(CLAVE, v - 2), t)
    assert not asistencia.es_valido(CLAVE, asistencia.codigo(CLAVE, v + 1), t)
    # minúsculas, espacios y guion se aceptan
    c = asistencia.codigo(CLAVE, v)
    assert asistencia.es_valido(CLAVE, f" {c[:2].lower()}-{c[2:]} ", t)
    assert not asistencia.es_valido(CLAVE, "", t)
    assert not asistencia.es_valido(CLAVE, c + "A", t)


# ------------------------------------------------------------------ marcas

def _clase(conn, grupo_id, fecha="2027-02-03", hora="14:00"):
    cid = f"c-{fecha}-{hora}"
    conn.execute("INSERT INTO clase(id, grupo_id, fecha, abierta_en, ip, puerto) VALUES (?,?,?,?, '127.0.0.1', 8800)",
                 (cid, grupo_id, fecha, f"{fecha}T{hora}:00.000Z"))
    return cid


def _telefono(conn, grupo_id, estudiante_id):
    d, _ = identidad.elegir_nombre(conn, grupo_id, estudiante_id, None, "Mozilla/5.0 (Linux; Android 11) Chrome/120")
    return d


def test_marcar_desde_el_telefono(conn, grupo):
    ana, bruno = grupos.listar_estudiantes(conn, grupo["id"])[:2]
    cid = _clase(conn, grupo["id"])
    d = _telefono(conn, grupo["id"], ana["id"])
    with pytest.raises(asistencia.ErrorAsistencia, match="no se está pasando lista"):
        asistencia.marcar_desde_telefono(conn, cid, d, "codigo")
    asistencia.empezar(conn, cid)
    m = asistencia.marcar_desde_telefono(conn, cid, d, "codigo")
    assert m["estado"] == "presente"
    # marcar otra vez no cambia nada
    assert asistencia.marcar_desde_telefono(conn, cid, d, "qr") == m
    # el docente corrige el teléfono: ahora es de Bruno, pero ya marcó a Ana en esta clase
    identidad.corregir(conn, d["id"], bruno["id"])
    corregido = dict(conn.execute("SELECT * FROM dispositivo WHERE id = ?", (d["id"],)).fetchone())
    assert corregido["estudiante_id"] == bruno["id"]
    with pytest.raises(asistencia.ErrorAsistencia, match="otro estudiante"):
        asistencia.marcar_desde_telefono(conn, cid, corregido, "codigo")


def test_tarde_despues_de_la_hora_limite(conn, grupo):
    ana = grupos.listar_estudiantes(conn, grupo["id"])[0]
    cid = _clase(conn, grupo["id"])
    asistencia.empezar(conn, cid, minutos_tarde=0)
    d = _telefono(conn, grupo["id"], ana["id"])
    assert asistencia.marcar_desde_telefono(conn, cid, d, "codigo")["estado"] == "tarde"
    with pytest.raises(asistencia.ErrorAsistencia, match="entre 0 y 600"):
        asistencia.empezar(conn, cid, minutos_tarde=-1)


def test_lo_del_docente_manda(conn, grupo):
    ana, bruno = grupos.listar_estudiantes(conn, grupo["id"])[:2]
    cid = _clase(conn, grupo["id"])
    with pytest.raises(asistencia.ErrorAsistencia, match="no se pasó lista"):
        asistencia.marcar_a_mano(conn, cid, ana["id"], "presente")
    asistencia.empezar(conn, cid)
    asistencia.marcar_a_mano(conn, cid, ana["id"], "justificado")
    d = _telefono(conn, grupo["id"], ana["id"])
    assert asistencia.marcar_desde_telefono(conn, cid, d, "codigo")["estado"] == "justificado"
    asistencia.marcar_a_mano(conn, cid, bruno["id"], "presente")
    asistencia.marcar_a_mano(conn, cid, bruno["id"], None)
    assert asistencia.marca_de(conn, cid, bruno["id"]) is None
    with pytest.raises(asistencia.ErrorAsistencia, match="Estado"):
        asistencia.marcar_a_mano(conn, cid, bruno["id"], "quizas")
    otro = grupos.crear_grupo(conn, "Otro grupo")
    grupos.agregar_estudiantes(conn, otro["id"], ["Persona Ajena"])
    ajena = grupos.listar_estudiantes(conn, otro["id"])[0]
    with pytest.raises(asistencia.ErrorAsistencia, match="no es de este grupo"):
        asistencia.marcar_a_mano(conn, cid, ajena["id"], "presente")
    r = asistencia.resumen(asistencia.lista_de_clase(conn, cid))
    assert r["justificado"] == 1 and r["sin_marca"] == len(grupos.listar_estudiantes(conn, grupo["id"])) - 1


# ------------------------------------------------------------------ historial y exportar

def _dos_clases(conn, grupo):
    est = grupos.listar_estudiantes(conn, grupo["id"])
    c1 = _clase(conn, grupo["id"], "2027-02-03", "14:00")
    c2 = _clase(conn, grupo["id"], "2027-02-03", "18:00")  # dos clases el mismo día
    _clase(conn, grupo["id"], "2027-02-04", "14:00")          # en esta no se pasó lista: no aparece
    for c in (c1, c2):
        asistencia.empezar(conn, c)
    asistencia.marcar_a_mano(conn, c1, est[0]["id"], "presente")
    asistencia.marcar_a_mano(conn, c2, est[0]["id"], "tarde")
    asistencia.marcar_a_mano(conn, c1, est[1]["id"], "justificado")
    return est


def test_historial(conn, grupo):
    est = _dos_clases(conn, grupo)
    h = asistencia.historial(conn, grupo["id"])
    assert [c["titulo"] for c in h["clases"]] == ["2027-02-03", "2027-02-03 (2)"]
    ana = h["estudiantes"][0]
    assert ana["marcas"] == ["presente", "tarde"]
    assert ana["totales"] == {"presente": 1, "tarde": 1, "ausente": 0, "justificado": 0}
    assert h["estudiantes"][2]["totales"]["ausente"] == 2  # sin marca cuenta como ausente
    # un retirado sin marcas no aparece; con marcas, sí
    grupos.editar_estudiante(conn, est[2]["id"], retirado=True)
    grupos.editar_estudiante(conn, est[0]["id"], retirado=True)
    ids = [e["id"] for e in asistencia.historial(conn, grupo["id"])["estudiantes"]]
    assert est[2]["id"] not in ids and est[0]["id"] in ids


def test_exportar_csv_y_excel(conn, grupo):
    _dos_clases(conn, grupo)
    texto = asistencia.exportar_csv(conn, grupo["id"]).decode("utf-8")
    assert texto.startswith("﻿")
    filas = list(csv.reader(io.StringIO(texto[1:]), delimiter=";"))
    assert filas[0][:5] == ["N.º", "Carné", "Nombre", "2027-02-03", "2027-02-03 (2)"]
    assert filas[1][2:5] == ["Ana Ejemplo Pérez", "Presente", "Tarde"]
    assert filas[2][3:5] == ["Justificado", "Ausente"]

    libro = load_workbook(io.BytesIO(asistencia.exportar_xlsx(conn, grupo["id"])))
    hoja = libro["Asistencia"]
    assert hoja["C2"].value == "Ana Ejemplo Pérez" and hoja["D2"].value == "Presente"
    assert hoja["E3"].value == "Ausente" and hoja.freeze_panes == "D2"


def test_exportar_para_asistente_docente(conn, grupo):
    _dos_clases(conn, grupo)
    datos = json.loads(asistencia.exportar_intercambio(conn, grupo["id"]))
    assert datos["formato"] == "aula-sin-internet/intercambio" and datos["version"] == 1
    assert datos["notas"] == []
    ana = [a for a in datos["asistencia"] if a["nombre"] == "Ana Ejemplo Pérez"]
    assert [a["estado"] for a in ana] == ["presente", "tarde"]
    assert all(a["fecha"] == "2027-02-03" for a in ana)
    assert len(datos["asistencia"]) == 2 * len(datos["estudiantes"])


def test_nombre_de_archivo_sin_caracteres_prohibidos():
    assert nombre_de_archivo('Taller: A/B "1"?') == "Asistencia - Taller- A-B -1--"
    assert nombre_de_archivo("...") == "Asistencia - grupo"


# ------------------------------------------------------------------ por la red

def test_pasar_lista_con_muchos_telefonos(conn, tmp_path):
    """40 teléfonos marcan a la vez; los códigos equivocados se cuentan; al terminar ya no se puede marcar."""
    n = 40
    g = grupos.crear_grupo(conn, "Grupo de prueba")
    grupos.agregar_estudiantes(conn, g["id"], grupos.nombres_simulados(n))
    puerto = puerto_libre()

    async def prueba():
        aula = Aula(conn, puertos=[puerto])
        app = crear_app(aula, TOKEN)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
                                     headers={"X-Aula-Token": TOKEN}) as d:
            await d.post("/clase/abrir", json={"grupo_id": g["id"], "ip": "127.0.0.1"})
            base = f"http://127.0.0.1:{puerto}"
            telefonos = [httpx.AsyncClient(base_url=base) for _ in range(n)]
            lista = (await telefonos[0].get("/e/estado")).json()["lista"]
            try:
                await asyncio.gather(*(t.post("/e/elegir", json={"estudiante_id": e["id"]})
                                       for t, e in zip(telefonos, lista)))
                # todavía no se pasa lista
                r = await telefonos[0].post("/e/asistencia", json={"codigo": "ABCD"})
                assert r.status_code == 422 and "no se está pasando lista" in r.json()["detail"]

                clase = (await d.post("/clase/asistencia/empezar", json={})).json()
                codigo = clase["asistencia"]["codigo"]
                assert clase["asistencia"]["qr"].startswith("data:image/svg+xml")
                assert (await telefonos[0].get("/e/estado")).json()["asistencia"] == {"abierta": True, "marca": None}

                # un código equivocado, varias veces: al séptimo intento dentro del minuto, se frena
                malo = "".join(next(x for x in LETRAS if x != c) for c in codigo)
                for _ in range(6):
                    r = await telefonos[0].post("/e/asistencia", json={"codigo": malo})
                    assert "no es el código" in r.json()["detail"]
                r = await telefonos[0].post("/e/asistencia", json={"codigo": codigo})
                assert r.status_code == 422 and "Demasiados intentos" in r.json()["detail"]
                aula.clase.intentos.clear()

                codigo = (await d.get("/clase")).json()["asistencia"]["codigo"]
                respuestas = await asyncio.gather(*(t.post("/e/asistencia", json={"codigo": codigo.lower(), "qr": i % 2})
                                                    for i, t in enumerate(telefonos)))
                assert all(r.status_code == 200 for r in respuestas), [r.text for r in respuestas if r.status_code != 200]
                assert respuestas[0].json()["asistencia"]["marca"]["estado"] == "presente"
                estado = (await d.get("/clase")).json()["asistencia"]
                assert estado["resumen"]["presente"] == n and estado["resumen"]["sin_marca"] == 0
                vias = {f["via"] for f in estado["lista"]}
                assert vias == {"codigo", "qr"}

                # el docente marca a mano en la clase abierta
                await d.post("/asistencia/marcar", json={"clase_id": clase["id"],
                                                         "estudiante_id": lista[0]["id"], "estado": "justificado"})
                assert (await d.get("/clase")).json()["asistencia"]["resumen"]["justificado"] == 1

                cerrada = (await d.post("/clase/asistencia/terminar")).json()["asistencia"]
                assert cerrada["abierta"] is False and "codigo" not in cerrada
                nuevo = await telefonos[1].post("/e/asistencia", json={"codigo": codigo})
                assert "no se está pasando lista" in nuevo.json()["detail"]
                # el servidor de estudiantes no tiene las rutas de asistencia del docente
                assert (await telefonos[0].post("/clase/asistencia/empezar")).status_code in (404, 405)
            finally:
                for t in telefonos:
                    await t.aclose()

            # exportar: con ruta (Tauri) o devolviendo el archivo (navegador)
            destino = tmp_path / "lista.xlsx"
            r = await d.post(f"/grupos/{g['id']}/asistencia/exportar", json={"formato": "xlsx", "ruta": str(destino)})
            assert r.json() == {"ruta": str(destino)} and destino.stat().st_size > 1000
            r = await d.post(f"/grupos/{g['id']}/asistencia/exportar", json={"formato": "xlsx", "ruta": str(tmp_path / "x.csv")})
            assert r.status_code == 422 and ".xlsx" in r.json()["detail"]
            r = await d.post(f"/grupos/{g['id']}/asistencia/exportar", json={"formato": "csv"})
            assert "attachment" in r.headers["content-disposition"] and r.content.startswith("﻿".encode())
            await d.post("/clase/cerrar")
        # al cerrar la clase, la toma de asistencia queda terminada
        assert conn.execute("SELECT asistencia_hasta FROM clase").fetchone()[0]

    asyncio.run(prueba())
