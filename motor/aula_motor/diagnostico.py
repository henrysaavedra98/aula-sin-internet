"""«¿No entran los teléfonos?»: qué revisar, de lo más probable a lo menos (R-4, R-5 y R-6 del SRS).

Nada de esto cambia la computadora: solo mira y explica. Cada punto tiene un título corto y qué hacer.
"""

from __future__ import annotations

import ipaddress
import shutil
import subprocess
import sys
from typing import Callable

from . import red

Ejecutar = Callable[[list[str]], subprocess.CompletedProcess]


def _ejecutar(orden: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(orden, capture_output=True, text=True, timeout=10,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(orden, 1, "", "")


def revisar(ip: str, puerto: int, propio: bool, llegaron: int, ejecutar: Ejecutar = _ejecutar,
            plataforma: str = sys.platform) -> list[dict]:
    puntos: list[dict] = []
    interfaz = next((r["interfaz"] for r in red.listar_redes() if r["ip"] == ip), None)

    if plataforma == "win32":
        perfil = _perfil_windows(interfaz, ejecutar)
        if perfil == "Public":
            puntos.append({
                "nivel": "importante",
                "titulo": "Windows trata esta red como pública",
                "texto": "En una red pública Windows no deja entrar a los teléfonos. Abra Configuración → Red e"
                         " Internet → Wi-Fi → (esta red) y elija «Red privada».",
            })
        puntos.append({
            "nivel": "revisar",
            "titulo": "El firewall de Windows",
            "texto": "Si al abrir la app la primera vez tocó «Cancelar» en el aviso del firewall, los teléfonos no"
                     " pueden entrar. Abra «Firewall de Windows Defender» → «Permitir una aplicación» y marque"
                     " «Aula sin internet» en «Privada».",
        })
    elif plataforma.startswith("linux"):
        for servicio, orden in (("firewalld", f"sudo firewall-cmd --add-port={puerto}/tcp"),
                                ("ufw", f"sudo ufw allow {puerto}/tcp")):
            if shutil.which("systemctl") or ejecutar is not _ejecutar:
                r = ejecutar(["systemctl", "is-active", servicio])
                if r.stdout.strip() == "active":
                    puntos.append({
                        "nivel": "importante",
                        "titulo": f"El firewall ({servicio}) está encendido",
                        "texto": "Puede estar bloqueando a los teléfonos. Para dejarlos entrar mientras dura la"
                                 f" clase, escriba en una terminal: {orden}",
                    })

    if not propio and llegaron == 0 and interfaz and plataforma.startswith("linux"):
        vecinos = _vecinos_linux(interfaz, ip, ejecutar)
        if vecinos is not None and vecinos <= 1:
            puntos.append({
                "nivel": "importante",
                "titulo": "La computadora no ve ningún otro equipo en esta red",
                "texto": "Muchas redes de escuelas y de invitados no dejan que los equipos se vean entre sí"
                         " («aislamiento de clientes»). Use la Wi-Fi creada por esta computadora o un router propio,"
                         " o pida a soporte técnico que lo desactive para esta red.",
            })
    elif not propio and llegaron == 0:
        puntos.append({
            "nivel": "revisar",
            "titulo": "La red puede no dejar que los equipos se vean",
            "texto": "Muchas redes de escuelas y de invitados lo bloquean («aislamiento de clientes»). Si su propio"
                     " teléfono tampoco abre la página, use un router propio o la Wi-Fi creada por esta computadora.",
        })

    puntos.append({
        "nivel": "revisar",
        "titulo": "Los datos móviles",
        "texto": "Si el teléfono dice «Sin internet», puede estar usando los datos móviles en vez de la Wi-Fi del"
                 " aula. Que toque «Mantener conexión» o apague los datos un momento.",
    })
    puntos.append({
        "nivel": "revisar",
        "titulo": "La misma red",
        "texto": f"El teléfono debe estar en la misma Wi-Fi que esta computadora y abrir exactamente"
                 f" http://{ip}:{puerto}/ (con «http», no «https»).",
    })
    return puntos


def _perfil_windows(interfaz: str | None, ejecutar: Ejecutar) -> str | None:
    if not interfaz:
        return None
    r = ejecutar(["powershell", "-NoProfile", "-Command",
                  f"(Get-NetConnectionProfile -InterfaceAlias '{interfaz}').NetworkCategory"])
    valor = r.stdout.strip()
    return valor or None


def _vecinos_linux(interfaz: str, ip: str, ejecutar: Ejecutar) -> int | None:
    """Cuántos equipos de la red conoce la computadora (sin contar fallidos)."""
    r = ejecutar(["ip", "neigh", "show", "dev", interfaz])
    if r.returncode != 0:
        return None
    red_local = ipaddress.ip_network(f"{ip}/24", strict=False)
    n = 0
    for linea in r.stdout.splitlines():
        partes = linea.split()
        if not partes or "FAILED" in linea or "INCOMPLETE" in linea:
            continue
        try:
            if ipaddress.ip_address(partes[0]) in red_local:
                n += 1
        except ValueError:
            continue
    return n
