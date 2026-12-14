import subprocess

from aula_motor import diagnostico


def falso(respuestas: dict[str, str]):
    def ejecutar(orden):
        clave = " ".join(orden)
        for k, v in respuestas.items():
            if k in clave:
                return subprocess.CompletedProcess(orden, 0, v, "")
        return subprocess.CompletedProcess(orden, 0, "", "")
    return ejecutar


def titulos(puntos):
    return [p["titulo"] for p in puntos]


def test_linux_firewall_encendido(monkeypatch):
    monkeypatch.setattr(diagnostico.red, "listar_redes", lambda: [{"interfaz": "wlan0", "ip": "192.168.5.10"}])
    puntos = diagnostico.revisar("192.168.5.10", 8800, False, 3,
                                 falso({"is-active ufw": "active\n", "is-active firewalld": "inactive\n"}), "linux")
    assert "El firewall (ufw) está encendido" in titulos(puntos)
    assert "sudo ufw allow 8800/tcp" in puntos[0]["texto"]


def test_linux_aislamiento_de_clientes(monkeypatch):
    monkeypatch.setattr(diagnostico.red, "listar_redes", lambda: [{"interfaz": "wlan0", "ip": "192.168.5.10"}])
    solo_el_router = "192.168.5.1 lladdr 00:00:5e:00:53:01 REACHABLE\n192.168.5.77 FAILED\n"
    puntos = diagnostico.revisar("192.168.5.10", 8800, False, 0, falso({"ip neigh": solo_el_router}), "linux")
    assert titulos(puntos)[0] == "La computadora no ve ningún otro equipo en esta red"
    # con varios equipos a la vista no se sospecha
    muchos = solo_el_router + "".join(f"192.168.5.{i} lladdr 00:00:5e:00:53:{i:02x} STALE\n" for i in range(20, 30))
    puntos = diagnostico.revisar("192.168.5.10", 8800, False, 0, falso({"ip neigh": muchos}), "linux")
    assert "La computadora no ve ningún otro equipo en esta red" not in titulos(puntos)


def test_windows_red_publica(monkeypatch):
    monkeypatch.setattr(diagnostico.red, "listar_redes", lambda: [{"interfaz": "Wi-Fi", "ip": "192.168.5.10"}])
    puntos = diagnostico.revisar("192.168.5.10", 8800, False, 0, falso({"NetworkCategory": "Public\n"}), "win32")
    assert titulos(puntos)[0] == "Windows trata esta red como pública"


def test_siempre_recuerda_los_datos_moviles(monkeypatch):
    monkeypatch.setattr(diagnostico.red, "listar_redes", lambda: [])
    puntos = diagnostico.revisar("10.42.0.1", 8800, True, 5, falso({}), "linux")
    assert "Los datos móviles" in titulos(puntos)
