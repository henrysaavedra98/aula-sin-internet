"""Los dos servidores de verdad, por la red: el de estudiantes solo tiene sus rutas y se apaga al cerrar la clase."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
import websockets

from aula_motor import grupos
from aula_motor.api_docente import crear_app
from aula_motor.clase import Aula, ErrorClase

from .conftest import puerto_libre, puerto_responde

TOKEN = "token-de-prueba-0123456789"


def docente(aula: Aula) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=crear_app(aula, TOKEN)),
                             base_url="http://127.0.0.1", headers={"X-Aula-Token": TOKEN})


def test_el_docente_necesita_el_token(conn):
    async def prueba():
        app = crear_app(Aula(conn), TOKEN)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
            assert (await c.get("/salud")).status_code == 200
            assert (await c.get("/grupos")).status_code == 401
            assert (await c.get("/grupos", headers={"X-Aula-Token": "otro"})).status_code == 401
    asyncio.run(prueba())


def test_abrir_entrar_y_cerrar(conn, grupo):
    puerto = puerto_libre()

    async def prueba():
        aula = Aula(conn, puertos=[puerto])
        async with docente(aula) as d:
            r = await d.post("/clase/abrir", json={"grupo_id": grupo["id"], "ip": "127.0.0.1"})
            assert r.status_code == 200, r.text
            clase = r.json()
            assert clase["url"] == f"http://127.0.0.1:{puerto}/"
            assert clase["qr"].startswith("data:image/svg+xml")

            base = f"http://127.0.0.1:{puerto}"
            async with httpx.AsyncClient(base_url=base) as tel:
                # el servidor de estudiantes no tiene ninguna ruta del docente
                for ruta in ("/grupos", "/clase", "/redes", "/info", "/docs", "/openapi.json"):
                    assert (await tel.get(ruta, headers={"X-Aula-Token": TOKEN})).status_code == 404, ruta
                assert (await tel.post("/clase/cerrar", headers={"X-Aula-Token": TOKEN})).status_code in (404, 405)

                r = await tel.get("/e/estado")
                assert r.headers["cache-control"] == "no-store"
                assert "default-src 'self'" in r.headers["content-security-policy"]
                datos = r.json()
                assert datos["yo"]["estado"] == "nuevo"
                ana = datos["lista"][0]
                r = await tel.post("/e/elegir", json={"estudiante_id": ana["id"]})
                assert r.status_code == 200, r.text
                assert r.json()["yo"] == {"estado": "activo", "nombre": "Ana Ejemplo Pérez"}
                assert "httponly" in r.headers["set-cookie"].lower()
                # con la cookie, el teléfono queda reconocido y ya no recibe la lista
                r = await tel.get("/e/estado")
                assert r.json()["yo"]["estado"] == "activo" and "lista" not in r.json()

            estado = (await d.get("/clase")).json()
            assert estado["conectados"] == 1 and estado["dispositivos"][0]["estudiante_nombre"] == "Ana Ejemplo Pérez"

            r = await d.post("/clase/abrir", json={"grupo_id": grupo["id"], "ip": "127.0.0.1"})
            assert r.status_code == 422 and "Ya hay una clase abierta" in r.json()["detail"]

            assert (await d.post("/clase/cerrar")).json() == {"abierta": False}
        # al cerrar, no queda nada escuchando
        assert not puerto_responde(puerto)
        fila = conn.execute("SELECT cerrada_en FROM clase").fetchone()
        assert fila["cerrada_en"]

    asyncio.run(prueba())


def test_token_de_respaldo_por_cabecera(conn, grupo):
    """Si el navegador perdió la cookie, la copia de localStorage (cabecera) lo reconoce y se le vuelve a poner."""
    puerto = puerto_libre()

    async def prueba():
        aula = Aula(conn, puertos=[puerto])
        await aula.abrir(grupo["id"], "127.0.0.1")
        try:
            base = f"http://127.0.0.1:{puerto}"
            async with httpx.AsyncClient(base_url=base) as tel:
                lista = (await tel.get("/e/estado")).json()["lista"]
                token = (await tel.post("/e/elegir", json={"estudiante_id": lista[1]["id"]})).json()["token"]
            async with httpx.AsyncClient(base_url=base) as sin_cookie:
                r = await sin_cookie.get("/e/estado", headers={"X-Aula-Token": token})
                assert r.json()["yo"]["nombre"] == "Bruno Prueba Castillo"
                assert "set-cookie" in r.headers
        finally:
            await aula.cerrar()

    asyncio.run(prueba())


def test_no_abre_sin_estudiantes_ni_con_ip_ajena(conn):
    vacio = grupos.crear_grupo(conn, "Grupo vacío")

    async def prueba():
        aula = Aula(conn, puertos=[puerto_libre()])
        with pytest.raises(ErrorClase, match="no tiene estudiantes"):
            await aula.abrir(vacio["id"], "127.0.0.1")
        grupos.agregar_estudiantes(conn, vacio["id"], ["Persona Inventada"])
        with pytest.raises(ErrorClase, match="ya no está disponible"):
            await aula.abrir(vacio["id"], "203.0.113.9")

    asyncio.run(prueba())


def test_clase_huerfana_se_cierra_al_arrancar(conn, grupo):
    conn.execute("INSERT INTO clase(id, grupo_id, fecha, abierta_en, ip, puerto) VALUES"
                 " ('c1', ?, '2027-02-03', '2027-02-03T14:00:00.000Z', '10.42.0.1', 8800)", (grupo["id"],))
    Aula(conn)
    assert conn.execute("SELECT cerrada_en FROM clase WHERE id = 'c1'").fetchone()[0] == "2027-02-03T14:00:00.000Z"


def test_muchos_telefonos_a_la_vez(conn):
    """60 teléfonos entran, eligen nombre y se quedan conectados; al cerrar la clase, todos reciben el aviso."""
    n = 60
    g = grupos.crear_grupo(conn, "Grupo grande")
    grupos.agregar_estudiantes(conn, g["id"], grupos.nombres_simulados(n))
    puerto = puerto_libre()

    async def prueba():
        aula = Aula(conn, puertos=[puerto])
        await aula.abrir(g["id"], "127.0.0.1")
        base = f"http://127.0.0.1:{puerto}"
        async with httpx.AsyncClient(base_url=base) as c:
            lista = (await c.get("/e/estado")).json()["lista"]

        async def telefono(est):
            async with httpx.AsyncClient(base_url=base) as c:
                token = (await c.post("/e/elegir", json={"estudiante_id": est["id"]})).json()["token"]
            ws = await websockets.connect(f"ws://127.0.0.1:{puerto}/e/ws?t={token}")
            primero = json.loads(await ws.recv())
            assert primero["estado"]["yo"]["estado"] == "activo"
            return ws

        sockets = await asyncio.gather(*(telefono(e) for e in lista))
        assert aula.estado_docente()["conectados"] == n

        async def esperar_cierre(ws):
            mensajes = []
            try:
                async for m in ws:
                    mensajes.append(json.loads(m))
            except websockets.ConnectionClosed:
                pass
            return mensajes

        esperas = [asyncio.create_task(esperar_cierre(ws)) for ws in sockets]
        await aula.cerrar()
        recibidos = await asyncio.wait_for(asyncio.gather(*esperas), timeout=10)
        assert all({"tipo": "cerrada"} in r for r in recibidos)
        assert not puerto_responde(puerto)
        abiertas = conn.execute("SELECT count(*) FROM conexion WHERE salio_en IS NULL").fetchone()[0]
        assert abiertas == 0

    asyncio.run(prueba())
