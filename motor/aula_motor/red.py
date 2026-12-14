"""Las redes de la computadora y cuál es la del aula (R-2 del SRS).

El QR siempre lleva la IP, nunca un nombre `.local`. Se descartan las redes virtuales conocidas (máquinas
virtuales, Docker, VPN) y se prefiere el punto de acceso propio y luego la Wi-Fi. Si quedan varias, la app pregunta.
"""

from __future__ import annotations

import ipaddress
import re
import socket

import psutil

PUERTO_ESTUDIANTES = 8800
PUERTOS_DE_RESPALDO = range(8801, 8810)

# IP que ponen los puntos de acceso propios: Windows (zona móvil / Wi-Fi Direct) y NetworkManager en Linux.
IP_PUNTO_DE_ACCESO = ("192.168.137.1", "10.42.0.1")

VIRTUAL = re.compile(
    r"docker|veth|^br-|virbr|vboxnet|virtualbox|vmnet|vmware|hyper-v|vethernet|wsl|^tun|^tap|^wg|tailscale|^zt"
    r"|zerotier|loopback|^lo$|bluetooth|npcap|^utun|^awdl|^llw|^anpi|^bridge",
    re.IGNORECASE,
)
WIFI = re.compile(r"^wl|wi-?fi|wireless|wlan|inal[aá]mbrica", re.IGNORECASE)


def listar_redes() -> list[dict]:
    """Las redes con IPv4 privada que pueden ser la del aula, la más probable primero."""
    estados = psutil.net_if_stats()
    redes = []
    for nombre, direcciones in psutil.net_if_addrs().items():
        estado = estados.get(nombre)
        if estado is not None and not estado.isup:
            continue
        if VIRTUAL.search(nombre):
            continue
        for d in direcciones:
            if d.family != socket.AF_INET:
                continue
            try:
                ip = ipaddress.IPv4Address(d.address)
            except ValueError:
                continue
            if not ip.is_private or ip.is_loopback or ip.is_link_local:
                continue
            propio = d.address in IP_PUNTO_DE_ACCESO
            tipo = "punto_de_acceso" if propio else "wifi" if WIFI.search(nombre) else "cable"
            redes.append({
                "interfaz": nombre,
                "ip": d.address,
                "tipo": tipo,
                "descripcion": _describir(tipo, nombre),
            })
    prioridad = {"punto_de_acceso": 0, "wifi": 1, "cable": 2}
    return sorted(redes, key=lambda r: (prioridad[r["tipo"]], r["interfaz"]))


def _describir(tipo: str, interfaz: str) -> str:
    if tipo == "punto_de_acceso":
        return "Wi-Fi creada por esta computadora"
    if tipo == "wifi":
        return f"Wi-Fi ({interfaz})"
    return f"Red por cable ({interfaz})"


def ip_valida(ip: str) -> bool:
    """La IP pedida es de esta computadora (o 127.0.0.1, para pruebas en la misma computadora)."""
    if ip == "127.0.0.1":
        return True
    return any(r["ip"] == ip for r in listar_redes())


def abrir_socket(ip: str, puertos: list[int] | None = None) -> socket.socket:
    """Reserva el puerto de estudiantes en esa IP: el 8800 o, si está ocupado, el siguiente libre hasta el 8809."""
    puertos = puertos if puertos is not None else [PUERTO_ESTUDIANTES, *PUERTOS_DE_RESPALDO]
    ultimo_error: OSError | None = None
    for puerto in puertos:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: que otro programa no comparta el puerto
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((ip, puerto))
            sock.listen(256)
            sock.setblocking(False)
            return sock
        except OSError as e:
            ultimo_error = e
            sock.close()
    raise OSError(f"No hay un puerto libre para los estudiantes (se probó {puertos[0]} a {puertos[-1]}).") from ultimo_error
