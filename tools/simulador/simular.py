"""Simulador de estudiantes (R-8 del SRS).

Imita N teléfonos: cargan la página, eligen su nombre, se quedan conectados por WebSocket mandando latidos y, si se
pide, se desconectan y vuelven a entrar. Al final dice cuánto tardó cada cosa y si hubo errores.

Dos formas de usarlo:

1. En la misma computadora que el motor (mide el motor, no la Wi-Fi). Crea un grupo con nombres inventados, abre la
   clase, simula y la cierra:

       motor/.venv/bin/python tools/simulador/simular.py --docente 8795 --token … --estudiantes 60

2. Desde OTRA computadora conectada a la Wi-Fi del aula (mide la red). La clase ya debe estar abierta con un grupo de
   al menos N estudiantes; cada teléfono simulado elige un nombre libre:

       python simular.py --url http://10.42.0.1:8800/ --estudiantes 40

   Necesita `pip install httpx websockets`.

Los números de la forma 1 no dicen nada de la Wi-Fi: para eso es la forma 2.

Con `--asistencia` (solo la forma 1), cuando todos entraron se pasa lista: cada estudiante escribe el código en un
momento al azar de los primeros segundos, como en el aula, y al final se compara con lo que ve el panel.

Con `--preguntas` (solo la forma 1) se juega un banco inventado de 3 preguntas: cada estudiante responde al azar
entre 0,5 y 3 s después de que aparece la pregunta. Se mide «responder» y se comprueba que el panel cuenta todas las
respuestas y que la pregunta se cierra sola cuando respondieron todos. Use `--duracion 40` o más para que nadie se
desconecte a mitad del juego.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import time
from urllib.parse import urlparse

import httpx
import websockets


class Medidas:
    def __init__(self) -> None:
        self.tiempos: dict[str, list[float]] = {}
        self.errores: dict[str, int] = {}

    def anotar(self, que: str, segundos: float) -> None:
        self.tiempos.setdefault(que, []).append(segundos * 1000)

    def error(self, que: str) -> None:
        self.errores[que] = self.errores.get(que, 0) + 1

    def informe(self) -> str:
        lineas = [f"{'Paso':<22}{'veces':>7}{'mediana':>10}{'p95':>9}{'máximo':>9}   (milisegundos)"]
        for que, ts in self.tiempos.items():
            ts = sorted(ts)
            p95 = ts[min(len(ts) - 1, int(len(ts) * 0.95))]
            lineas.append(f"{que:<22}{len(ts):>7}{statistics.median(ts):>10.0f}{p95:>9.0f}{max(ts):>9.0f}")
        if self.errores:
            lineas.append("Errores: " + ", ".join(f"{k}: {v}" for k, v in self.errores.items()))
        else:
            lineas.append("Sin errores.")
        return "\n".join(lineas)


async def estudiante(n: int, base: str, nombres: asyncio.Queue, m: Medidas, duracion: float,
                     reconexiones: int, listos: list[int], tokens: list[str]) -> None:
    host = urlparse(base).netloc
    async with httpx.AsyncClient(base_url=base, timeout=20) as c:
        # 1. Cargar la página y sus archivos, como un teléfono.
        t = time.perf_counter()
        try:
            r = await c.get("/")
            for ruta in set(_archivos(r.text)):
                await c.get(ruta)
            m.anotar("cargar la página", time.perf_counter() - t)
        except httpx.HTTPError:
            m.error("cargar la página")
            return
        # 2. Elegir un nombre libre.
        token = None
        while token is None and not nombres.empty():
            est = await nombres.get()
            t = time.perf_counter()
            try:
                r = await c.post("/e/elegir", json={"estudiante_id": est["id"]})
            except httpx.HTTPError:
                m.error("elegir nombre")
                return
            if r.status_code == 200 and r.json()["yo"]["estado"] == "activo":
                m.anotar("elegir nombre", time.perf_counter() - t)
                token = r.json()["token"]
                tokens.append(token)
            else:
                m.error("elegir nombre (ocupado)")
        if not token:
            m.error("sin nombre libre")
            return
    # 3. Quedarse conectado, con desconexiones si se piden.
    fin = time.monotonic() + duracion
    cortes = sorted(random.uniform(0, duracion) for _ in range(reconexiones))
    primera = True
    while time.monotonic() < fin:
        t = time.perf_counter()
        try:
            async with websockets.connect(f"ws://{host}/e/ws?t={token}", open_timeout=15) as ws:
                estado = json.loads(await asyncio.wait_for(ws.recv(), 15))
                if estado.get("estado", {}).get("yo", {}).get("estado") != "activo":
                    m.error("reconocer al volver")
                m.anotar("conectar" if primera else "volver a conectar", time.perf_counter() - t)
                if primera:
                    listos.append(n)
                primera = False
                corte = fin
                if cortes:
                    corte = time.monotonic() + max(0.5, cortes.pop(0) - (duracion - (fin - time.monotonic())))
                while time.monotonic() < min(fin, corte):
                    t = time.perf_counter()
                    await ws.send(json.dumps({"tipo": "latido"}))
                    respuesta = json.loads(await asyncio.wait_for(ws.recv(), 15))
                    if respuesta.get("tipo") == "cerrada":
                        return
                    m.anotar("latido", time.perf_counter() - t)
                    await asyncio.sleep(random.uniform(2, 4))
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException):
            m.error("conexión")
            await asyncio.sleep(1)


async def pasar_lista(base: str, docente: httpx.AsyncClient, tokens: list[str], m: Medidas, segundos: float) -> None:
    """El docente empieza a pasar lista; cada estudiante escribe el código del proyector en un momento al azar."""
    r = await docente.post("/clase/asistencia/empezar", json={})
    codigo = r.json()["asistencia"]["codigo"]

    async def leer_codigo() -> None:  # lo que ve el proyector
        nonlocal codigo
        while True:
            await asyncio.sleep(1)
            codigo = (await docente.get("/clase")).json()["asistencia"]["codigo"]

    lector = asyncio.create_task(leer_codigo())

    async def uno(token: str) -> None:
        await asyncio.sleep(random.uniform(0, segundos))
        async with httpx.AsyncClient(base_url=base, timeout=20, headers={"X-Aula-Token": token}) as c:
            t = time.perf_counter()
            try:
                r = await c.post("/e/asistencia", json={"codigo": codigo})
            except httpx.HTTPError:
                m.error("marcar asistencia")
                return
            if r.status_code == 200 and (r.json().get("asistencia") or {}).get("marca"):
                m.anotar("marcar asistencia", time.perf_counter() - t)
            else:
                m.error(f"marcar asistencia ({r.json().get('detail', r.status_code)})")

    await asyncio.gather(*(uno(t) for t in tokens))
    lector.cancel()
    resumen = (await docente.get("/clase")).json()["asistencia"]["resumen"]
    print(f"Pasar lista: el panel ve {resumen['en_clase']} presentes de {len(tokens)} que marcaron.")
    await docente.post("/clase/asistencia/terminar")


async def jugar(base: str, docente: httpx.AsyncClient, grupo_id: str, tokens: list[str], m: Medidas) -> None:
    """Un juego de 3 preguntas inventadas; todos responden al azar."""
    import random
    import uuid
    b = (await docente.post("/bancos", json={"titulo": "Banco simulado", "grupo_id": grupo_id})).json()
    for i in range(3):
        await docente.post(f"/bancos/{b['id']}/preguntas", json={
            "tipo": "opcion", "enunciado": f"Pregunta simulada {i + 1}", "segundos": 20,
            "opciones": ["Uno", "Dos", "Tres", "Cuatro"], "correctas": [random.randrange(4)]})
    r = await docente.post("/clase/juego/empezar", json={"banco_id": b["id"]})
    if r.status_code != 200:
        m.error(f"empezar el juego ({r.json().get('detail')})")
        return

    async def uno(token: str, lanzamiento_id: str) -> None:
        await asyncio.sleep(random.uniform(0.5, 3))
        async with httpx.AsyncClient(base_url=base, headers={"X-Aula-Token": token}) as c:
            t = time.perf_counter()
            try:
                r = await c.post("/e/responder", json={"lanzamiento_id": lanzamiento_id, "id": uuid.uuid4().hex,
                                                       "valor": [random.randrange(4)]})
            except httpx.HTTPError:
                m.error("responder")
                return
            if r.status_code == 200:
                m.anotar("responder", time.perf_counter() - t)
            else:
                m.error(f"responder ({r.json().get('detail', r.status_code)})")

    for n in range(3):
        vivo = (await docente.get("/clase")).json()["en_vivo"]
        lanz = vivo["lanzamiento"]
        t0 = time.perf_counter()
        await asyncio.gather(*(uno(t, lanz["id"]) for t in tokens))
        # Se cierra sola cuando respondieron todos los conectados; se le da 2 s de margen
        for _ in range(20):
            lanz = (await docente.get("/clase")).json()["en_vivo"]["lanzamiento"]
            if not lanz["abierta"]:
                break
            await asyncio.sleep(0.1)
        cierre = "se cerró sola" if not lanz["abierta"] else "SIGUE ABIERTA"
        print(f"Pregunta {n + 1}: el panel cuenta {lanz['respondieron']} respuestas de {len(tokens)} "
              f"({lanz['esperados']} esperados); {cierre} a los {time.perf_counter() - t0:.1f} s.")
        if lanz["abierta"]:
            m.error("la pregunta no se cerró sola")
            await docente.post("/clase/pregunta/cerrar")
        if n < 2:
            await docente.post("/clase/juego/siguiente")
    await docente.post("/clase/juego/terminar")
    tabla = (await docente.get("/clase")).json()["en_vivo"]["tabla"]
    if tabla:
        print(f"Primer puesto: {tabla[0]['nombre']} con {tabla[0]['puntos']} puntos.")


def _archivos(html: str) -> list[str]:
    import re
    return re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)


async def principal(args: argparse.Namespace) -> None:
    m = Medidas()
    docente = None
    grupo_id = ""
    if args.url:
        base = args.url.rstrip("/")
    else:
        docente = httpx.AsyncClient(base_url=f"http://127.0.0.1:{args.docente}", headers={"X-Aula-Token": args.token})
        nombres_sim = [f"Estudiante Simulado {i:02d}" for i in range(1, args.estudiantes + 1)]
        g = (await docente.post("/grupos", json={"nombre": f"Simulación · {args.estudiantes} estudiantes",
                                                 "institucion": "Inst. Prueba", "estudiantes": nombres_sim})).json()
        grupo_id = g["id"]
        r = await docente.post("/clase/abrir", json={"grupo_id": g["id"], "ip": args.ip})
        if r.status_code != 200:
            raise SystemExit(f"No se pudo abrir la clase: {r.json().get('detail')}")
        base = r.json()["url"].rstrip("/")
    print(f"Simulando {args.estudiantes} estudiantes contra {base} durante {args.duracion:.0f} s…")

    async with httpx.AsyncClient(base_url=base) as c:
        lista = (await c.get("/e/estado")).json().get("lista", [])
    cola: asyncio.Queue = asyncio.Queue()
    for e in lista:
        cola.put_nowait(e)
    listos: list[int] = []
    tokens: list[str] = []
    t0 = time.perf_counter()
    tareas = []
    for n in range(args.estudiantes):
        tareas.append(asyncio.create_task(
            estudiante(n, base, cola, m, args.duracion, args.reconexiones, listos, tokens)))
        await asyncio.sleep(args.escalonado)  # no entran todos en el mismo milisegundo
    await asyncio.sleep(2)
    if docente:
        conectados = (await docente.get("/clase")).json().get("conectados")
        print(f"El panel del docente ve {conectados} conectados de {args.estudiantes}.")
        if args.asistencia:
            await pasar_lista(base, docente, tokens, m, min(10.0, args.duracion / 2))
        if args.preguntas:
            await jugar(base, docente, grupo_id, tokens, m)
    await asyncio.gather(*tareas)
    print(f"Entraron {len(listos)} de {args.estudiantes} en {time.perf_counter() - t0:.1f} s.\n")
    print(m.informe())
    if docente:
        await docente.post("/clase/cerrar")
        await docente.aclose()


def main() -> None:
    p = argparse.ArgumentParser(description="Simulador de estudiantes de Aula sin internet")
    p.add_argument("--url", help="dirección de la clase ya abierta (forma 2, desde otra computadora)")
    p.add_argument("--docente", type=int, help="puerto del servidor del docente (forma 1)")
    p.add_argument("--token", help="token del motor (forma 1)")
    p.add_argument("--ip", default="127.0.0.1", help="IP donde abrir la clase (forma 1)")
    p.add_argument("--estudiantes", type=int, default=40)
    p.add_argument("--duracion", type=float, default=20, help="segundos conectados")
    p.add_argument("--reconexiones", type=int, default=1, help="desconexiones por estudiante")
    p.add_argument("--asistencia", action="store_true", help="pasar lista cuando todos entraron (solo forma 1)")
    p.add_argument("--preguntas", action="store_true", help="jugar 3 preguntas cuando todos entraron (solo forma 1)")
    p.add_argument("--escalonado", type=float, default=0.05, help="segundos entre la entrada de cada uno")
    args = p.parse_args()
    if not args.url and not (args.docente and args.token):
        p.error("indique --url (forma 2) o --docente y --token (forma 1)")
    if args.asistencia and args.url:
        p.error("--asistencia necesita el código del proyector: úsela con --docente y --token (forma 1)")
    if args.preguntas and args.url:
        p.error("--preguntas necesita lanzar el juego desde el motor: úsela con --docente y --token (forma 1)")
    asyncio.run(principal(args))


if __name__ == "__main__":
    main()
