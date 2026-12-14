"""Prueba del punto de acceso en equipos reales (SRS, sección 11, paso 2).

Crea la Wi-Fi del aula desde esta computadora, SIN internet, sirve una página de prueba y cuenta cuántos teléfonos
llegan. Responde lo que hay que saber antes de construir lo demás:

* ¿Se crea la red sin internet?
* ¿Los teléfonos reciben dirección y abren la página?
* ¿Cuántos teléfonos aguanta?
* ¿La red se apaga sola si nadie la usa un rato?

Linux:    usa NetworkManager (`nmcli`). La Wi-Fi de la computadora se desconecta de la red de casa mientras dura.
Windows:  usa Wi-Fi Direct en modo «legacy» (necesita `pip install winrt-Windows.Devices.WiFiDirect
          winrt-Windows.Security.Credentials winrt-Windows.Devices.Enumeration winrt-Windows.Foundation`).

Uso:      python prueba_red.py                 (crea la red y sirve la página)
          python prueba_red.py --sin-red       (solo la página, en la red que ya hay)

Al terminar (Ctrl+C) apaga la red y escribe un resumen en `resultado-prueba-red.txt` para mandarlo al proyecto.
No guarda nombres: solo el tipo de teléfono y a qué hora llegó.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin letras que se confunden (0/O, 1/I/L)
PUERTO = 8800

telefonos: dict[str, dict] = {}  # IP → {primero, ultimo, agente, visitas}
inicio = time.time()


# ---------------------------------------------------------------------------------------------- página de prueba

PAGINA = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Prueba de red</title>
<body style="font-family:system-ui,sans-serif;font-size:1.2rem;padding:1.25rem;line-height:1.5">
<h1 style="color:#1d5c45">¡Llegó!</h1>
<p>Este teléfono se conectó a la computadora del docente sin internet.</p>
<p>Su teléfono es el número <b>{n}</b> en llegar.</p>
<p style="color:#555">Deje esta página abierta un rato: cada 5 segundos avisa que sigue conectado.</p>
<p id="e" style="color:#555"></p>
<script>
var k=0;setInterval(function(){{fetch('/latido').then(function(){{k++;document.getElementById('e').textContent='Sigue conectado ('+k+')';}})
.catch(function(){{document.getElementById('e').textContent='Se perdió la conexión';}});}},5000);
</script>"""


class Pagina(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        ip = self.client_address[0]
        ahora = time.time()
        t = telefonos.setdefault(ip, {"primero": ahora, "agente": _tipo(self.headers.get("User-Agent")), "visitas": 0})
        t["ultimo"] = ahora
        t["visitas"] += 1
        if self.path == "/latido":
            self.send_response(204)
            self.end_headers()
            return
        n = list(telefonos).index(ip) + 1
        cuerpo = PAGINA.format(n=n).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)
        if t["visitas"] == 1:
            print(f"  [{_hora()}] llegó el teléfono {n}: {t['agente']} ({ip})", flush=True)

    def log_message(self, *_):
        pass


def _tipo(agente: str | None) -> str:
    a = (agente or "").lower()
    so = "Android" if "android" in a else "iPhone" if "iphone" in a else "otro"
    nav = ("Samsung Internet" if "samsungbrowser" in a else "Firefox" if "firefox" in a else
           "Chrome" if "chrome" in a or "crios" in a else "Safari" if "safari" in a else "navegador")
    version = ""
    if "android " in a:
        version = " " + a.split("android ")[1].split(";")[0].split(")")[0]
    return f"{so}{version} · {nav}"


def _hora() -> str:
    return datetime.now().strftime("%H:%M:%S")


# ---------------------------------------------------------------------------------------------- la red, en Linux

class RedLinux:
    nombre_conexion = "AulaSinInternet-prueba"

    def __init__(self, ssid: str, clave: str):
        self.ssid, self.clave = ssid, clave
        self.interfaz = None

    def revisar(self) -> list[str]:
        avisos = []
        if not shutil.which("nmcli"):
            raise SystemExit("Falta NetworkManager (nmcli). Esta prueba lo necesita en Linux.")
        salida = subprocess.run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"], capture_output=True, text=True).stdout
        wifi = [l.split(":")[0] for l in salida.splitlines() if l.split(":")[1:2] == ["wifi"]]
        if not wifi:
            raise SystemExit("No se encontró ninguna tarjeta Wi-Fi.")
        self.interfaz = wifi[0]
        if shutil.which("iw"):
            modos = subprocess.run(["iw", "list"], capture_output=True, text=True).stdout
            if "* AP\n" not in modos:
                avisos.append("La tarjeta no dice que admita el modo punto de acceso (AP). Se intenta igual.")
        return avisos

    def crear(self) -> str:
        r = subprocess.run(["nmcli", "device", "wifi", "hotspot", "ifname", self.interfaz, "con-name",
                            self.nombre_conexion, "ssid", self.ssid, "password", self.clave],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"No se pudo crear la red: {r.stderr.strip() or r.stdout.strip()}")
        for _ in range(20):
            ip = _ip_de(self.interfaz)
            if ip:
                return ip
            time.sleep(0.5)
        return "10.42.0.1"

    def sigue_encendida(self) -> bool:
        r = subprocess.run(["nmcli", "-t", "-f", "NAME", "connection", "show", "--active"], capture_output=True, text=True)
        return self.nombre_conexion in r.stdout.splitlines()

    def apagar(self) -> None:
        subprocess.run(["nmcli", "connection", "down", self.nombre_conexion], capture_output=True)
        subprocess.run(["nmcli", "connection", "delete", self.nombre_conexion], capture_output=True)


def _ip_de(interfaz: str) -> str | None:
    r = subprocess.run(["nmcli", "-g", "IP4.ADDRESS", "device", "show", interfaz], capture_output=True, text=True)
    linea = r.stdout.strip().split("\n")[0]
    return linea.split("/")[0] if linea else None


# ---------------------------------------------------------------------------------------------- la red, en Windows

class RedWindows:
    """Wi-Fi Direct en modo «legacy»: un punto de acceso al que se conectan teléfonos comunes, sin internet."""

    def __init__(self, ssid: str, clave: str):
        self.ssid, self.clave = ssid, clave
        self.publicador = None
        self.escucha = None
        self.dispositivos = []

    def revisar(self) -> list[str]:
        try:
            import winrt.windows.devices.wifidirect  # noqa: F401
        except ImportError:
            raise SystemExit("Faltan los paquetes de Windows. Instale:\n  pip install winrt-Windows.Devices.WiFiDirect "
                             "winrt-Windows.Security.Credentials winrt-Windows.Devices.Enumeration winrt-Windows.Foundation")
        return []

    def crear(self) -> str:
        from winrt.windows.devices import wifidirect as wd
        from winrt.windows.security.credentials import PasswordCredential

        pub = wd.WiFiDirectAdvertisementPublisher()
        anuncio = pub.advertisement
        anuncio.is_autonomous_group_owner_enabled = True
        legacy = anuncio.legacy_settings
        legacy.is_enabled = True
        legacy.ssid = self.ssid
        cred = PasswordCredential()
        cred.password = self.clave
        legacy.passphrase = cred
        pub.add_status_changed(lambda _s, e: print(f"  [{_hora()}] estado de la red: {e.status.name}"
                                                    f"{' · error ' + e.error.name if e.error.value else ''}", flush=True))
        # Los teléfonos que se conectan piden permiso: se acepta a todos.
        escucha = wd.WiFiDirectConnectionListener()

        def pedido(_s, e):
            pedido_ = e.get_connection_request()

            async def aceptar():
                try:
                    d = await wd.WiFiDirectDevice.from_id_async(pedido_.device_information.id)
                    self.dispositivos.append(d)
                    print(f"  [{_hora()}] Wi-Fi Direct aceptó un teléfono", flush=True)
                except Exception as ex:  # se informa y se sigue
                    print(f"  [{_hora()}] no se pudo aceptar un teléfono: {ex}", flush=True)
            asyncio.run(aceptar())

        escucha.add_connection_requested(pedido)
        pub.start()
        self.publicador, self.escucha = pub, escucha
        time.sleep(3)
        estado = pub.status.name
        if estado.lower() != "started":
            raise SystemExit(f"Windows no encendió la red (estado: {estado}). Anote este mensaje para el proyecto.")
        ip = _ip_windows()
        return ip or "(desconocida: revise ipconfig)"

    def sigue_encendida(self) -> bool:
        return bool(self.publicador) and self.publicador.status.name.lower() == "started"

    def apagar(self) -> None:
        if self.publicador:
            self.publicador.stop()
        for d in self.dispositivos:
            try:
                d.close()
            except Exception:
                pass


def _ip_windows() -> str | None:
    """La IP de la red que creó Wi-Fi Direct (suele ser 192.168.137.1)."""
    try:
        import psutil
        for nombre, dirs in psutil.net_if_addrs().items():
            for d in dirs:
                if d.family == socket.AF_INET and (d.address.startswith("192.168.137.") or "direct" in nombre.lower()):
                    return d.address
    except ImportError:
        pass
    r = subprocess.run(["ipconfig"], capture_output=True, text=True, errors="replace").stdout
    for linea in r.splitlines():
        if "192.168.137." in linea:
            return linea.split(":")[-1].strip()
    return None


# ---------------------------------------------------------------------------------------------- principal

def qr_wifi(ssid: str, clave: str) -> None:
    try:
        import segno
        from segno import helpers
        print("\nQR de la Wi-Fi (los teléfonos lo leen con la cámara para conectarse):")
        helpers.make_wifi(ssid=ssid, password=clave, security="WPA").terminal(compact=True)
    except ImportError:
        print("(Instale «segno» para ver aquí el QR de la Wi-Fi.)")


def qr_pagina(url: str) -> None:
    try:
        import segno
        print(f"\nQR de la página de prueba ({url}):")
        segno.make(url).terminal(compact=True)
    except ImportError:
        pass


def main() -> None:
    p = argparse.ArgumentParser(description="Prueba del punto de acceso de Aula sin internet")
    p.add_argument("--sin-red", action="store_true", help="no crear la red: usar la que ya hay")
    p.add_argument("--ip", help="con --sin-red, la IP donde escuchar")
    args = p.parse_args()

    ssid = "Aula-" + "".join(secrets.choice(LETRAS) for _ in range(4))
    clave = "".join(secrets.choice(LETRAS) for _ in range(10))
    sistema = platform.system()
    red = None
    eventos: list[str] = []

    if args.sin_red:
        ip = args.ip or "0.0.0.0"
    else:
        red = RedLinux(ssid, clave) if sistema == "Linux" else RedWindows(ssid, clave) if sistema == "Windows" else None
        if red is None:
            raise SystemExit("Esta prueba es para Linux y Windows.")
        for aviso in red.revisar():
            print("Aviso:", aviso)
        print(f"Creando la red «{ssid}» (clave {clave})…", flush=True)
        ip = red.crear()
        eventos.append(f"{_hora()} red creada, IP {ip}")
        print(f"Red creada. La computadora tiene la IP {ip}.")
        qr_wifi(ssid, clave)

    servidor = ThreadingHTTPServer(("0.0.0.0" if ip.startswith("(") else ip, PUERTO), Pagina)
    Thread(target=servidor.serve_forever, daemon=True).start()
    url = f"http://{ip}:{PUERTO}/"
    qr_pagina(url)
    print(f"\nPágina de prueba en {url}")
    print("Conecte los teléfonos a la red, abra la página y déjela abierta. Ctrl+C para terminar.\n", flush=True)

    def terminar(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, terminar)  # también al cerrar la ventana o con `kill`
    apagada_en = None
    try:
        while True:
            time.sleep(5)
            vivos = sum(1 for t in telefonos.values() if time.time() - t.get("ultimo", 0) < 15)
            if red and apagada_en is None and not red.sigue_encendida():
                apagada_en = _hora()
                eventos.append(f"{apagada_en} LA RED SE APAGÓ SOLA")
                print(f"  [{apagada_en}] ¡La red se apagó sola!", flush=True)
            print(f"  [{_hora()}] {len(telefonos)} teléfonos llegaron · {vivos} siguen conectados", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        servidor.shutdown()
        if red:
            red.apagar()
            print("Red apagada.")
        _resumen(sistema, ssid, ip, eventos, apagada_en)


def _resumen(sistema: str, ssid: str, ip: str, eventos: list[str], apagada_en: str | None) -> None:
    durante = (time.time() - inicio) / 60
    maximo_vivos = len(telefonos)
    lineas = [
        "Resultado de la prueba de red de Aula sin internet",
        f"Fecha: {datetime.now():%Y-%m-%d %H:%M}",
        f"Sistema: {platform.platform()} · Python {sys.version.split()[0]}",
        f"Red: {ssid} · IP de la computadora: {ip}",
        f"Duración: {durante:.1f} minutos",
        f"Teléfonos que llegaron: {maximo_vivos}",
        f"¿La red se apagó sola?: {'sí, a las ' + apagada_en if apagada_en else 'no'}",
        "",
        "Teléfonos (sin nombres):",
    ]
    for n, t in enumerate(telefonos.values(), 1):
        lineas.append(f"  {n:>2}. {t['agente']:<32} llegó a los {t['primero'] - inicio:5.0f} s,"
                      f" último aviso a los {t['ultimo'] - inicio:5.0f} s, {t['visitas']} avisos")
    lineas += ["", "Eventos:", *("  " + e for e in eventos)]
    texto = "\n".join(lineas)
    Path("resultado-prueba-red.txt").write_text(texto + "\n", encoding="utf-8")
    print("\n" + texto + "\n\nGuardado en resultado-prueba-red.txt")


if __name__ == "__main__":
    main()
