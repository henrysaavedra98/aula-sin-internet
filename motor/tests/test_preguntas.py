"""Preguntas en vivo (M3): bancos, validación, puntaje, juego, reintentos y lo anónimo. Solo datos inventados."""

from __future__ import annotations

import asyncio
import base64
import json
import uuid

import httpx
import pytest

from aula_motor import asistencia, en_vivo, grupos, preguntas
from aula_motor.api_docente import crear_app
from aula_motor.clase import Aula
from aula_motor.preguntas import ErrorPregunta

from .conftest import puerto_libre

TOKEN = "token-de-prueba-0123456789"
CAPITAL = {"tipo": "opcion", "enunciado": "¿Cuánto es 2 + 3?", "opciones": ["4", "5", "6"], "correctas": [1]}
PRIMOS = {"tipo": "opcion", "enunciado": "¿Cuáles son primos?", "opciones": ["2", "4", "7", "9"], "correctas": [0, 2]}
VF = {"tipo": "verdadero_falso", "enunciado": "Un byte tiene 8 bits.", "correctas": [0], "segundos": 10}
CORTA = {"tipo": "corta", "enunciado": "¿Qué estructura usa LIFO?", "correctas": ["Pila", "una pila"]}


# ------------------------------------------------------------------ bancos y validación

def test_validar_preguntas():
    assert preguntas.validar(VF)["opciones"] == ["Verdadero", "Falso"]
    assert preguntas.validar(CAPITAL)["segundos"] == 20
    for malo, motivo in [
        ({**CAPITAL, "opciones": ["sola"]}, "de 2 a 6"),
        ({**CAPITAL, "opciones": ["a", "b", "c", "d", "e", "f", "g"]}, "de 2 a 6"),
        ({**CAPITAL, "opciones": ["4", " "]}, "vacía"),
        ({**CAPITAL, "opciones": ["Sí", "si"]}, "iguales"),
        ({**CAPITAL, "correctas": []}, "Marque"),
        ({**CAPITAL, "correctas": [7]}, "no existe"),
        ({**CAPITAL, "enunciado": "  "}, "enunciado"),
        ({**CAPITAL, "segundos": 2}, "entre 5 y 300"),
        ({**VF, "correctas": [0, 1]}, "verdadero o falso"),
        ({**CORTA, "correctas": [" "]}, "respuesta aceptada"),
        ({**CAPITAL, "imagen": "data:image/gif;base64,AAAA"}, "JPEG"),
        ({**CAPITAL, "imagen": "data:image/png;base64," + "A" * 500_000}, "pesada"),
        ({"tipo": "dibujo", "enunciado": "x"}, "desconocido"),
    ]:
        with pytest.raises(ErrorPregunta, match=motivo):
            preguntas.validar(malo)
    # un sondeo rápido puede no tener respuesta correcta
    assert preguntas.validar({**CAPITAL, "correctas": []}, sin_correcta=True)["correctas"] == []


def test_comparar_respuesta_corta():
    assert preguntas.plano("  Árbol   BINARIO. ") == "arbol binario"
    lanz = {"tipo": "corta", "correctas": ["Pila"]}
    assert en_vivo.es_correcta(lanz, "pila") and en_vivo.es_correcta(lanz, " PÍLA ")
    assert not en_vivo.es_correcta(lanz, "cola")


def test_bancos_por_grupo_y_generales(conn, grupo):
    general = preguntas.crear_banco(conn, "Lógica general")
    propio = preguntas.crear_banco(conn, "Unidad 1", grupo["id"])
    otro = grupos.crear_grupo(conn, "Otro grupo")
    preguntas.crear_banco(conn, "Del otro", otro["id"])
    assert {b["titulo"] for b in preguntas.listar_bancos(conn, grupo["id"])} == {"Lógica general", "Unidad 1"}
    assert len(preguntas.listar_bancos(conn)) == 3
    a = preguntas.crear_pregunta(conn, propio["id"], CAPITAL)
    b = preguntas.crear_pregunta(conn, propio["id"], VF)
    preguntas.ordenar_preguntas(conn, propio["id"], [b["id"], a["id"]])
    assert [p["id"] for p in preguntas.listar_preguntas(conn, propio["id"])] == [b["id"], a["id"]]
    preguntas.borrar_pregunta(conn, a["id"])
    assert len(preguntas.obtener_banco(conn, propio["id"])["preguntas"]) == 1
    preguntas.borrar_banco(conn, general["id"])
    assert len(preguntas.listar_bancos(conn)) == 2


def test_compartir_banco(conn):
    b = preguntas.crear_banco(conn, "Para colegas")
    for p in (CAPITAL, VF, CORTA):
        preguntas.crear_pregunta(conn, b["id"], p)
    archivo = preguntas.exportar_banco(conn, b["id"])
    copia = preguntas.importar_banco(conn, archivo)
    assert copia["id"] != b["id"] and [p["enunciado"] for p in copia["preguntas"]] == [
        CAPITAL["enunciado"], VF["enunciado"], CORTA["enunciado"]]
    datos = json.loads(archivo)
    datos["preguntas"][1]["correctas"] = [5]
    with pytest.raises(ErrorPregunta, match="Pregunta 2"):
        preguntas.importar_banco(conn, json.dumps(datos).encode())
    assert len(preguntas.listar_bancos(conn)) == 2  # si una está mal, no se importa nada
    with pytest.raises(ErrorPregunta, match="no es un banco"):
        preguntas.importar_banco(conn, b'{"formato": "otro"}')
    with pytest.raises(ErrorPregunta, match="no es un banco"):
        preguntas.importar_banco(conn, b"\xff\xfe")


# ------------------------------------------------------------------ responder y puntaje

def _clase(conn, grupo_id):
    conn.execute("INSERT INTO clase(id, grupo_id, fecha, abierta_en, ip, puerto) VALUES"
                 " ('c1', ?, '2027-02-03', '2027-02-03T14:00:00.000Z', '127.0.0.1', 8800)", (grupo_id,))
    return "c1"


def test_puntaje_por_rapidez():
    lanz = {"modo": "juego", "segundos": 20, "puntos": 1000}
    assert en_vivo.puntaje(lanz, True, 0) == 1000
    assert en_vivo.puntaje(lanz, True, 10_000) == 750
    assert en_vivo.puntaje(lanz, True, 30_000) == 500
    assert en_vivo.puntaje(lanz, False, 0) == 0
    assert en_vivo.puntaje({**lanz, "modo": "sondeo"}, True, 0) == 0


def test_responder_una_vez_y_reintentos(conn, grupo):
    ana, bruno = grupos.listar_estudiantes(conn, grupo["id"])[:2]
    cid = _clase(conn, grupo["id"])
    lanz = en_vivo.lanzar(conn, cid, preguntas.validar(PRIMOS), "juego")
    with pytest.raises(ErrorPregunta, match="Elija una opción"):
        en_vivo.responder(conn, lanz["id"], ana["id"], "r-ana-000001", [9])
    r = en_vivo.responder(conn, lanz["id"], ana["id"], "r-ana-000001", [2, 0])
    assert r["correcta"] is True and r["puntos"] > 900 and r["valor"] == [0, 2]
    # el teléfono reintenta con la misma id, o manda otra cosa: queda la primera
    assert en_vivo.responder(conn, lanz["id"], ana["id"], "r-ana-000001", [2, 0]) == r
    assert en_vivo.responder(conn, lanz["id"], ana["id"], "r-ana-000002", [1]) == r
    assert en_vivo.responder(conn, lanz["id"], bruno["id"], "r-bru-000001", [0])["correcta"] is False
    assert en_vivo.distribucion(conn, lanz) == {"total": 2, "opciones": [2, 0, 1, 0]}
    en_vivo.cerrar(conn, lanz["id"])
    carla = grupos.listar_estudiantes(conn, grupo["id"])[2]
    with pytest.raises(ErrorPregunta, match="ya se cerró"):
        en_vivo.responder(conn, lanz["id"], carla["id"], "r-car-000001", [0])


def test_respuesta_corta_agrupada(conn, grupo):
    est = grupos.listar_estudiantes(conn, grupo["id"])
    cid = _clase(conn, grupo["id"])
    lanz = en_vivo.lanzar(conn, cid, preguntas.validar(CORTA), "sondeo")
    for i, texto in enumerate(["Pila", "pila ", "PÍLA", "cola"]):
        en_vivo.responder(conn, lanz["id"], est[i]["id"], f"respuesta-{i:04d}", texto)
    d = en_vivo.distribucion(conn, lanz)
    assert d["textos"][0] == {"texto": "Pila", "cuantos": 3, "correcta": True}
    assert d["textos"][1]["correcta"] is False
    # sondeo: sin puntos ni tiempo
    assert lanz["segundos"] is None and en_vivo.respuesta_de(conn, lanz["id"], est[0]["id"])["puntos"] == 0


def test_juego_resultados_y_notas(conn, grupo):
    est = grupos.listar_estudiantes(conn, grupo["id"])
    cid = _clase(conn, grupo["id"])
    b = preguntas.crear_banco(conn, "Repaso", grupo["id"])
    for p in (CAPITAL, VF):
        preguntas.crear_pregunta(conn, b["id"], p)
    partida = en_vivo.empezar_partida(conn, cid, b["id"])
    assert partida["total"] == 2 and partida["siguiente"]["enunciado"] == CAPITAL["enunciado"]
    l1 = en_vivo.lanzar(conn, cid, partida["siguiente"], "juego", partida["siguiente"]["id"], partida["id"])
    en_vivo.responder(conn, l1["id"], est[0]["id"], "uno-000001", [1])
    en_vivo.responder(conn, l1["id"], est[1]["id"], "dos-000001", [0])
    partida = en_vivo.obtener_partida(conn, partida["id"])
    assert partida["hechas"] == 1 and partida["siguiente"]["enunciado"] == VF["enunciado"]
    l2 = en_vivo.lanzar(conn, cid, partida["siguiente"], "juego", partida["siguiente"]["id"], partida["id"])
    en_vivo.responder(conn, l2["id"], est[0]["id"], "uno-000002", [0])
    en_vivo.responder(conn, l2["id"], est[1]["id"], "dos-000002", [0])
    assert en_vivo.obtener_partida(conn, partida["id"])["siguiente"] is None
    top = en_vivo.tabla(conn, partida["id"])
    assert [t["nombre"] for t in top] == [est[0]["nombre"], est[1]["nombre"]] and top[0]["aciertos"] == 2

    r = en_vivo.resultados_partida(conn, partida["id"])
    assert r["preguntas"][0]["aciertos"] == 1 and r["estudiantes"][0]["aciertos"] == 2
    assert r["estudiantes"][2]["respuestas"] == [None, None]
    csv = en_vivo.exportar_partida_csv(conn, partida["id"]).decode("utf-8")
    assert "P1;P2;Aciertos;De 2;Puntos" in csv and "Bien;Bien;2;2" in csv
    assert len(en_vivo.exportar_partida_xlsx(conn, partida["id"])) > 1000
    acts = en_vivo.actividades(conn, grupo["id"])
    assert acts[0]["tipo"] == "juego" and acts[0]["participantes"] == 2

    notas = json.loads(asistencia.exportar_intercambio(conn, grupo["id"]))["notas"]
    ana = [n for n in notas if n["nombre"] == est[0]["nombre"]][0]
    assert ana == {"carne": est[0]["carne"], "nombre": est[0]["nombre"], "actividad": "Repaso (2027-02-03)",
                   "puntos": 2, "de": 2}


def test_anonimo_sin_quien(conn, grupo):
    cid = _clase(conn, grupo["id"])
    en_vivo.no_entendi(conn, cid)
    en_vivo.no_entendi(conn, cid)
    assert en_vivo.contar_no_entendi(conn, cid) == 2
    en_vivo.pregunta_anonima(conn, cid, "  ¿Se puede   repetir el ejemplo? ")
    with pytest.raises(ErrorPregunta, match="muy larga"):
        en_vivo.pregunta_anonima(conn, cid, "x" * 281)
    a = en_vivo.anonimas(conn, cid)
    assert a[0]["texto"] == "¿Se puede repetir el ejemplo?"
    # las tablas no tienen columna de estudiante ni de teléfono
    for tabla in ("no_entendi", "pregunta_anonima"):
        columnas = {f[1] for f in conn.execute(f"PRAGMA table_info({tabla})")}
        assert not columnas & {"estudiante_id", "dispositivo_id"}
    en_vivo.marcar_anonima(conn, a[0]["id"], "oculta")
    assert en_vivo.anonimas(conn, cid) == []


# ------------------------------------------------------------------ por la red

def test_juego_con_muchos_telefonos(conn):
    """40 teléfonos responden a la vez; la pregunta se cierra sola cuando respondieron todos; reintentos sin
    duplicar; «no entendí» limitado; imagen servida solo mientras la pregunta está en pantalla."""
    n = 40
    g = grupos.crear_grupo(conn, "Grupo de juego")
    grupos.agregar_estudiantes(conn, g["id"], grupos.nombres_simulados(n))
    puerto = puerto_libre()
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()

    async def prueba():
        aula = Aula(conn, puertos=[puerto])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=crear_app(aula, TOKEN)),
                                     base_url="http://127.0.0.1", headers={"X-Aula-Token": TOKEN}) as d:
            b = (await d.post("/bancos", json={"titulo": "Repaso", "grupo_id": g["id"]})).json()
            await d.post(f"/bancos/{b['id']}/preguntas", json={**CAPITAL, "imagen": png})
            r = await d.post(f"/bancos/{b['id']}/preguntas", json=CORTA)
            assert r.status_code == 201, r.text
            await d.post("/clase/abrir", json={"grupo_id": g["id"], "ip": "127.0.0.1"})
            base = f"http://127.0.0.1:{puerto}"
            tels = [httpx.AsyncClient(base_url=base) for _ in range(n)]
            try:
                lista = (await tels[0].get("/e/estado")).json()["lista"]
                await asyncio.gather(*(t.post("/e/elegir", json={"estudiante_id": e["id"]}) for t, e in zip(tels, lista)))
                for t in tels:  # cuentan como conectados (consulta reciente)
                    await t.get("/e/estado")

                clase = (await d.post("/clase/juego/empezar", json={"banco_id": b["id"]})).json()
                lanz = clase["en_vivo"]["lanzamiento"]
                assert clase["en_vivo"]["pantalla"] == "pregunta" and lanz["esperados"] == n
                p = (await tels[0].get("/e/estado")).json()["pregunta"]
                assert p["abierta"] and "correctas" not in p and p["restan_ms"] > 15_000
                assert (await tels[0].get(p["imagen"])).content.startswith(b"\x89PNG")

                ids = [uuid.uuid4().hex for _ in range(n)]
                rs = await asyncio.gather(*(t.post("/e/responder", json={"lanzamiento_id": lanz["id"], "id": i,
                                                                         "valor": [1] if k % 4 else [0]})
                                            for k, (t, i) in enumerate(zip(tels, ids))))
                assert all(r.status_code == 200 for r in rs), [r.text for r in rs if r.status_code != 200]
                # todos respondieron: se cerró sola y ahora cada uno ve si acertó
                await asyncio.sleep(0.4)
                fin = (await d.get("/clase")).json()["en_vivo"]["lanzamiento"]
                assert fin["abierta"] is False and fin["distribucion"]["opciones"] == [10, 30, 0]
                p = (await tels[1].get("/e/estado")).json()["pregunta"]
                assert p["mia"]["correcta"] is True and p["correctas"] == [1] and p["juego"]["posicion"]
                # un reintento después del cierre (se cortó la red justo al mandar) no duplica ni falla
                r = await tels[1].post("/e/responder", json={"lanzamiento_id": lanz["id"], "id": ids[1], "valor": [1]})
                assert r.status_code == 200 and r.json()["id"] == ids[1]

                clase = (await d.post("/clase/juego/siguiente")).json()
                assert clase["en_vivo"]["partida"]["hechas"] == 2
                assert (await tels[0].get(p["imagen"])).status_code == 404  # ya no es la pregunta en pantalla
                lanz2 = clase["en_vivo"]["lanzamiento"]
                r = await tels[0].post("/e/responder", json={"lanzamiento_id": lanz2["id"], "id": uuid.uuid4().hex,
                                                             "valor": "  PILA "})
                assert r.json()["pregunta"]["mia"] == {"valor": "PILA"}  # sin decir si acertó mientras está abierta
                await d.post("/clase/juego/terminar")
                estado = (await d.get("/clase")).json()["en_vivo"]
                assert estado["pantalla"] == "tabla" and len(estado["tabla"]) == 5

                # «no entendí»: uno por teléfono cada 2 minutos
                assert (await tels[0].post("/e/no-entendi")).json()["espera"] == 120
                assert (await tels[0].post("/e/no-entendi")).json()["espera"] <= 120
                await tels[1].post("/e/no-entendi")
                assert (await d.get("/clase")).json()["en_vivo"]["no_entendi"] == 2
                # preguntas anónimas: 3 cada 2 minutos por teléfono
                for i in range(3):
                    assert (await tels[2].post("/e/preguntar", json={"texto": f"Duda {i}"})).status_code == 200
                r = await tels[2].post("/e/preguntar", json={"texto": "Otra"})
                assert r.status_code == 422 and "Espere" in r.json()["detail"]
                anon = (await d.get("/clase")).json()["en_vivo"]["anonimas"]
                assert len(anon) == 3 and set(anon[0]) == {"id", "texto", "recibida_en", "estado"}
                await d.post("/clase/anonimas/proyectar", json={"anonima_id": anon[0]["id"]})
                assert (await d.get("/clase")).json()["en_vivo"]["pantalla"] == "anonima"
                # alguien sin nombre elegido no puede mandar nada
                async with httpx.AsyncClient(base_url=base) as extrano:
                    assert (await extrano.post("/e/no-entendi")).status_code == 422
                    assert (await extrano.post("/e/preguntar", json={"texto": "hola"})).status_code == 422
                await d.post("/clase/pantalla", json={"pantalla": "entrada"})
                assert (await tels[0].get("/e/estado")).json()["pregunta"] is None
            finally:
                for t in tels:
                    await t.aclose()

            # sondeo rápido sin respuesta correcta, y resultados del grupo
            r = await d.post("/clase/sondeo", json={"pregunta": {"tipo": "opcion", "enunciado": "¿Qué tema repasamos?",
                                                                 "opciones": ["Pilas", "Colas"]}})
            assert r.status_code == 200, r.text
            assert r.json()["en_vivo"]["lanzamiento"]["segundos"] is None
            acts = (await d.get(f"/grupos/{g['id']}/actividades")).json()
            assert [a["tipo"] for a in acts] == ["sondeo", "juego"]
            res = (await d.get(f"/partidas/{acts[1]['id']}")).json()
            assert res["preguntas"][0]["respuestas"] == n
            await d.post("/clase/cerrar")

    asyncio.run(prueba())
