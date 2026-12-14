"""La Wi-Fi del aula creada por la computadora del docente (R-3 del SRS): el camino principal, porque muchas
escuelas no tienen Wi-Fi.

* **Linux:** NetworkManager (`nmcli device wifi hotspot`). Funciona sin internet y reparte direcciones (DHCP).
  La red se llama «AulaSinInternet» en NetworkManager, no se conecta sola al arrancar y se borra al apagarla.
* **Windows:** todavía no. La «Zona con cobertura inalámbrica móvil» no enciende sin internet; se probará Wi-Fi
  Direct en modo «legacy» con `tools/prueba-red` antes de traerlo aquí. Mientras tanto, la app explica cómo usar
  un router o la Wi-Fi de la escuela.

El nombre de la red y la clave se generan una vez y se recuerdan (ajuste `punto_de_acceso`), para que los
teléfonos se conecten solos las clases siguientes.
"""

from __future__ import annotations

import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
from typing import Callable

import segno
from segno import helpers

from . import ajustes

LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin letras que se confunden (0/O, 1/I/L)
CONEXION = "AulaSinInternet"

# Para las pruebas: se reemplaza por un falso que no toca la red de la computadora.
Ejecutar = Callable[[list[str]], subprocess.CompletedProcess]


def _ejecutar(orden: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(orden, capture_output=True, text=True, timeout=30)


class ErrorPuntoDeAcceso(ValueError):
    pass


def datos_de_la_red(conn: sqlite3.Connection) -> dict:
    """Nombre y clave de la Wi-Fi del aula; se crean la primera vez."""
    datos = ajustes.leer(conn, "punto_de_acceso")
    if not datos:
        datos = {"ssid": "Aula-" + "".join(secrets.choice(LETRAS) for _ in range(4)),
                 "clave": "".join(secrets.choice(LETRAS) for _ in range(10))}
        ajustes.guardar(conn, "punto_de_acceso", datos)
    return datos


def cambiar_datos(conn: sqlite3.Connection, ssid: str, clave: str) -> dict:
    ssid, clave = ssid.strip(), clave.strip()
    if not 1 <= len(ssid.encode()) <= 32:
        raise ErrorPuntoDeAcceso("El nombre de la red debe tener entre 1 y 32 letras.")
    if not 8 <= len(clave) <= 63:
        raise ErrorPuntoDeAcceso("La clave debe tener entre 8 y 63 letras o números.")
    ajustes.guardar(conn, "punto_de_acceso", {"ssid": ssid, "clave": clave})
    return datos_de_la_red(conn)


def qr_wifi(ssid: str, clave: str) -> str:
    """QR que Android e iPhone leen con la cámara para conectarse a la Wi-Fi."""
    return helpers.make_wifi(ssid=ssid, password=clave, security="WPA").svg_data_uri(
        scale=10, border=2, dark="#000", light="#fff")


class PuntoDeAcceso:
    def __init__(self, ejecutar: Ejecutar = _ejecutar, plataforma: str = sys.platform):
        self.ejecutar = ejecutar
        self.plataforma = plataforma
        self.interfaz: str | None = None

    # ------------------------------------------------------------------ qué se puede

    def disponible(self) -> dict:
        """Si esta computadora puede crear la Wi-Fi del aula y, si no, por qué (en palabras del docente)."""
        if self.plataforma.startswith("linux"):
            if not shutil.which("nmcli") and self.ejecutar is _ejecutar:
                return {"puede": False, "motivo": "Esta computadora no tiene NetworkManager, que la app necesita para"
                                                  " crear la Wi-Fi del aula."}
            interfaz = self._interfaz_wifi()
            if not interfaz:
                return {"puede": False, "motivo": "No se encontró ninguna tarjeta Wi-Fi encendida en esta computadora."}
            conectada = self._conectada_a(interfaz)
            return {"puede": True, "interfaz": interfaz, "desconecta": conectada}
        if self.plataforma == "win32":
            return {"puede": False, "motivo": "En Windows la app todavía no crea la Wi-Fi del aula. Por ahora use"
                                              " la Wi-Fi de la escuela o un router de viaje."}
        return {"puede": False, "motivo": "La app funciona en Linux y Windows."}

    def _interfaz_wifi(self) -> str | None:
        r = self.ejecutar(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device"])
        for linea in r.stdout.splitlines():
            partes = linea.split(":")
            if len(partes) >= 3 and partes[1] == "wifi" and partes[2] not in ("unavailable", "unmanaged"):
                return partes[0]
        return None

    def _conectada_a(self, interfaz: str) -> str | None:
        """La red Wi-Fi a la que está conectada ahora (se desconectará al crear la del aula)."""
        r = self.ejecutar(["nmcli", "-t", "-f", "GENERAL.CONNECTION", "device", "show", interfaz])
        nombre = r.stdout.strip().split(":", 1)[-1].strip() if r.stdout else ""
        return nombre if nombre and nombre not in ("--", CONEXION) else None

    # ------------------------------------------------------------------ encender y apagar

    def encender(self, ssid: str, clave: str) -> str:
        """Crea la red y devuelve la IP de la computadora en ella."""
        estado = self.disponible()
        if not estado["puede"]:
            raise ErrorPuntoDeAcceso(estado["motivo"])
        self.interfaz = estado["interfaz"]
        self.ejecutar(["nmcli", "connection", "delete", CONEXION])  # por si quedó de una vez anterior
        r = self.ejecutar(["nmcli", "device", "wifi", "hotspot", "ifname", self.interfaz, "con-name", CONEXION,
                           "ssid", ssid, "password", clave])
        if r.returncode != 0:
            detalle = (r.stderr or r.stdout or "").strip()
            raise ErrorPuntoDeAcceso("No se pudo crear la Wi-Fi del aula. Puede que la tarjeta Wi-Fi no lo permita."
                                     + (f" (NetworkManager dijo: {detalle[:200]})" if detalle else ""))
        self.ejecutar(["nmcli", "connection", "modify", CONEXION, "connection.autoconnect", "no"])
        for _ in range(30):
            ip = self.ip()
            if ip:
                return ip
            time.sleep(0.3)
        return "10.42.0.1"

    def ip(self) -> str | None:
        if not self.interfaz:
            return None
        r = self.ejecutar(["nmcli", "-g", "IP4.ADDRESS", "device", "show", self.interfaz])
        linea = (r.stdout or "").strip().split("\n")[0]
        return linea.split("/")[0] or None if linea else None

    def encendido(self) -> bool:
        r = self.ejecutar(["nmcli", "-t", "-f", "NAME", "connection", "show", "--active"])
        return CONEXION in (r.stdout or "").splitlines()

    def apagar(self) -> None:
        """Apaga y borra la red; NetworkManager vuelve solo a la Wi-Fi de siempre."""
        self.ejecutar(["nmcli", "connection", "down", CONEXION])
        self.ejecutar(["nmcli", "connection", "delete", CONEXION])
        self.interfaz = None


def qr_svg(texto: str) -> str:
    return segno.make(texto, error="m").svg_data_uri(scale=10, border=2, dark="#000", light="#fff")


class PuntoDeAccesoDePrueba(PuntoDeAcceso):
    """Solo para desarrollo (`AULA_RED_DE_PRUEBA=1`): finge crear la Wi-Fi del aula y usa 127.0.0.1, para probar
    las pantallas sin tocar la red de la computadora."""

    def __init__(self):
        super().__init__()
        self._encendido = False

    def disponible(self) -> dict:
        return {"puede": True, "interfaz": "prueba", "desconecta": None}

    def encender(self, ssid: str, clave: str) -> str:
        self._encendido = True
        return "127.0.0.1"

    def encendido(self) -> bool:
        return self._encendido

    def apagar(self) -> None:
        self._encendido = False
