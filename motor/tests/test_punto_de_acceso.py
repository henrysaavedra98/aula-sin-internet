"""La Wi-Fi del aula, con un NetworkManager falso: las pruebas nunca tocan la red de la computadora."""

from __future__ import annotations

import asyncio
import subprocess

import httpx

from aula_motor import ajustes, clase as modulo_clase, punto_de_acceso
from aula_motor.clase import Aula
from aula_motor.punto_de_acceso import CONEXION, PuntoDeAcceso

from .conftest import puerto_libre, puerto_responde


class NetworkManagerFalso:
    def __init__(self, conectada_a: str | None = "Casa", falla: bool = False):
        self.ordenes: list[list[str]] = []
        self.activa = False
        self.conectada_a = conectada_a
        self.falla = falla

    def __call__(self, orden: list[str]) -> subprocess.CompletedProcess:
        self.ordenes.append(orden)
        salida, codigo = "", 0
        if orden[:4] == ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE"]:
            salida = "wlan0:wifi:connected\nlo:loopback:connected\n"
        elif "GENERAL.CONNECTION" in orden:
            salida = f"GENERAL.CONNECTION:{CONEXION if self.activa else (self.conectada_a or '--')}\n"
        elif orden[:3] == ["nmcli", "device", "wifi"]:
            if self.falla:
                return subprocess.CompletedProcess(orden, 1, "", "Error: Device does not support AP mode.")
            self.activa = True
        elif "IP4.ADDRESS" in orden:
            salida = "127.0.0.1/24\n" if self.activa else ""
        elif orden[:3] == ["nmcli", "connection", "down"]:
            self.activa = False
        elif "--active" in orden:
            salida = f"{CONEXION}\n" if self.activa else "Casa\n"
        return subprocess.CompletedProcess(orden, codigo, salida, "")


def test_datos_de_la_red_se_crean_una_vez(conn):
    a = punto_de_acceso.datos_de_la_red(conn)
    assert a["ssid"].startswith("Aula-") and len(a["clave"]) == 10
    assert punto_de_acceso.datos_de_la_red(conn) == a
    assert not set(a["clave"]) & set("0O1IL")


def test_disponible_avisa_que_desconecta_la_wifi_de_casa():
    p = PuntoDeAcceso(NetworkManagerFalso(), plataforma="linux")
    assert p.disponible() == {"puede": True, "interfaz": "wlan0", "desconecta": "Casa"}
    assert not PuntoDeAcceso(NetworkManagerFalso(), plataforma="win32").disponible()["puede"]


def test_abrir_con_red_propia_y_cerrar_la_apaga(conn, grupo, monkeypatch):
    nm = NetworkManagerFalso()
    puerto = puerto_libre()

    async def prueba():
        aula = Aula(conn, puertos=[puerto], punto=PuntoDeAcceso(nm, plataforma="linux"))
        estado = await aula.abrir(grupo["id"], crear_red=True)
        assert estado["ip"] == "127.0.0.1"
        wifi = estado["wifi"]
        assert wifi["ssid"] == ajustes.leer(conn, "punto_de_acceso")["ssid"]
        assert wifi["qr"].startswith("data:image/svg+xml")
        hotspot = next(o for o in nm.ordenes if o[:3] == ["nmcli", "device", "wifi"])
        assert hotspot[hotspot.index("ssid") + 1] == wifi["ssid"]
        await aula.cerrar()
        assert not nm.activa and ["nmcli", "connection", "delete", CONEXION] in nm.ordenes
        assert not puerto_responde(puerto)

    asyncio.run(prueba())


def test_si_la_red_se_apaga_sola_se_vuelve_a_encender(conn, grupo, monkeypatch):
    monkeypatch.setattr(modulo_clase, "VIGILAR_RED_CADA", 0.05)
    nm = NetworkManagerFalso()

    async def prueba():
        aula = Aula(conn, puertos=[puerto_libre()], punto=PuntoDeAcceso(nm, plataforma="linux"))
        await aula.abrir(grupo["id"], crear_red=True)
        nm.activa = False  # la tarjeta se reinició
        for _ in range(40):
            await asyncio.sleep(0.05)
            if aula.clase.aviso_red:
                break
        assert nm.activa and "se volvió a encender" in aula.clase.aviso_red
        await aula.cerrar()

    asyncio.run(prueba())


def test_si_la_tarjeta_no_puede_lo_dice(conn, grupo):
    nm = NetworkManagerFalso(falla=True)

    async def prueba():
        aula = Aula(conn, puertos=[puerto_libre()], punto=PuntoDeAcceso(nm, plataforma="linux"))
        try:
            await aula.abrir(grupo["id"], crear_red=True)
        except modulo_clase.ErrorClase as e:
            assert "No se pudo crear la Wi-Fi del aula" in str(e) and "AP mode" in str(e)
        else:
            raise AssertionError("debió fallar")
        assert aula.clase is None

    asyncio.run(prueba())


def test_al_arrancar_apaga_la_red_que_quedo_de_una_caida(conn, grupo):
    conn.execute("INSERT INTO clase(id, grupo_id, fecha, abierta_en, ip, puerto, punto_de_acceso_propio) VALUES"
                 " ('c1', ?, '2027-02-03', '2027-02-03T14:00:00.000Z', '10.42.0.1', 8800, 1)", (grupo["id"],))
    nm = NetworkManagerFalso()
    nm.activa = True
    Aula(conn, punto=PuntoDeAcceso(nm, plataforma="linux"))
    assert not nm.activa


def test_api_del_punto_de_acceso(conn):
    from aula_motor.api_docente import crear_app

    async def prueba():
        aula = Aula(conn, punto=PuntoDeAcceso(NetworkManagerFalso(), plataforma="linux"))
        app = crear_app(aula, "t" * 20)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
                                     headers={"X-Aula-Token": "t" * 20}) as c:
            r = (await c.get("/punto-de-acceso")).json()
            assert r["puede"] and r["desconecta"] == "Casa" and r["ssid"].startswith("Aula-")
            r = await c.put("/punto-de-acceso", json={"ssid": "Aula-Prueba", "clave": "corta"})
            assert r.status_code == 422 and "entre 8 y 63" in r.json()["detail"]
            r = await c.put("/punto-de-acceso", json={"ssid": "Aula-Prueba", "clave": "clave-larga-1"})
            assert r.json()["ssid"] == "Aula-Prueba"

    asyncio.run(prueba())
