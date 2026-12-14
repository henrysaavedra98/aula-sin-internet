"""La clase abierta: estado en vivo, servidor de estudiantes y avisos en tiempo real.

Hay a lo sumo una clase abierta. Mientras lo está, el servidor de estudiantes escucha en la IP del aula; al cerrarla
se avisa a los teléfonos, se cierran sus conexiones y se apaga el servidor (RF-1.12, R-11 del SRS): no queda nada
escuchando en la red.

Todo corre en el mismo ciclo de eventos que el servidor del docente, así que la base se usa siempre desde el mismo
hilo y no hacen falta candados.
"""

from __future__ import annotations

import asyncio
import contextlib
import secrets
import socket
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import segno
import uvicorn
from starlette.websockets import WebSocket

from . import asistencia, en_vivo, grupos, identidad, preguntas, red
from .punto_de_acceso import ErrorPuntoDeAcceso, PuntoDeAcceso, datos_de_la_red, qr_wifi
from .db import ahora, nuevo_id

# Un teléfono que consulta en vez de usar WebSocket cuenta como conectado si consultó hace menos de esto.
SEGUNDOS_CONSULTA = 8.0
MAX_CONEXIONES = 300
INTENTOS_POR_MINUTO = 6  # códigos equivocados que acepta un teléfono por minuto
NO_ENTENDI_CADA = 120.0  # un teléfono suma un «no entendí» cada 2 minutos como mucho (RF-3.7)
ANONIMAS_POR_2_MIN = 3   # preguntas anónimas por teléfono cada 2 minutos
VIGILAR_RED_CADA = 10.0  # segundos: si la Wi-Fi del aula se apaga sola durante la clase, se vuelve a encender


class ErrorClase(ValueError):
    pass


class _ServidorSinSenales(uvicorn.Server):
    """El servidor de estudiantes no toma las señales del sistema: esas son del servidor del docente."""

    @contextlib.contextmanager
    def capture_signals(self):  # type: ignore[override]
        yield


@dataclass
class ClaseEnVivo:
    id: str
    grupo_id: str
    ip: str
    puerto: int
    abierta_en: str
    propio: bool
    servidor: uvicorn.Server
    tarea: asyncio.Task
    sock: socket.socket
    # dispositivo_id → conexiones WebSocket abiertas (un teléfono puede tener dos pestañas)
    sockets: dict[str, set[WebSocket]] = field(default_factory=dict)
    # dispositivo_id → última consulta periódica (respaldo cuando el WebSocket no funciona)
    consultas: dict[str, float] = field(default_factory=dict)
    # dispositivo_id → fila abierta en `conexion`
    conexiones: dict[str, str] = field(default_factory=dict)
    vigilancia: asyncio.Task | None = None
    aviso_red: str | None = None
    # Asistencia: la clave del código vive solo aquí, en memoria (RF-2.2)
    clave: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    intentos: dict[str, list[float]] = field(default_factory=dict)  # dispositivo_id → códigos equivocados
    reloj: asyncio.Task | None = None  # avisa al panel y al proyector cada vez que cambia el código
    # Preguntas en vivo (M3)
    pantalla: str = "entrada"          # lo que muestra el proyector: entrada, asistencia, pregunta, tabla, anonima
    lanzamiento_id: str | None = None  # la pregunta en pantalla (abierta o mostrando resultados)
    partida_id: str | None = None      # el juego en curso
    proyectada: str | None = None      # pregunta anónima en el proyector
    cierre: asyncio.Task | None = None # cierra la pregunta cuando se acaba el tiempo
    # Solo en memoria y se olvida al cerrar la clase: qué teléfono mandó algo anónimo, para limitar abusos.
    ultimo_no_entendi: dict[str, float] = field(default_factory=dict)
    envios_anonimos: dict[str, list[float]] = field(default_factory=dict)

    @property
    def url(self) -> str:
        return f"http://{self.ip}:{self.puerto}/"


class Aula:
    """Lo que el motor sabe de la clase abierta y de quién la está mirando."""

    def __init__(self, conn: sqlite3.Connection, puertos: list[int] | None = None,
                 punto: PuntoDeAcceso | None = None):
        self.conn = conn
        self.puertos = puertos  # None: 8800 a 8809; las pruebas piden otros
        self.punto = punto or PuntoDeAcceso()
        self.clase: ClaseEnVivo | None = None
        self.docentes: set[WebSocket] = set()
        self._cerrar_huerfanas()

    # ------------------------------------------------------------------ abrir y cerrar

    def _cerrar_huerfanas(self) -> None:
        """Al arrancar, ninguna clase queda abierta: las que quedaron así (la app se cerró de golpe) se cierran, y si
        la app había creado la Wi-Fi del aula, se apaga."""
        red_propia = self.conn.execute(
            "SELECT 1 FROM clase WHERE cerrada_en IS NULL AND punto_de_acceso_propio = 1").fetchone()
        if red_propia:
            with contextlib.suppress(Exception):
                self.punto.apagar()
        self.conn.execute(
            "UPDATE clase SET cerrada_en = coalesce("
            " (SELECT max(coalesce(salio_en, entro_en)) FROM conexion WHERE clase_id = clase.id), abierta_en)"
            " WHERE cerrada_en IS NULL")
        self.conn.execute("UPDATE conexion SET salio_en = entro_en WHERE salio_en IS NULL")

    async def abrir(self, grupo_id: str, ip: str | None = None, crear_red: bool = False) -> dict:
        """Abre la clase en la red elegida (`ip`) o creando la Wi-Fi del aula (`crear_red`)."""
        from .api_estudiante import crear_app  # evita la importación circular

        if self.clase:
            raise ErrorClase("Ya hay una clase abierta. Ciérrela antes de abrir otra.")
        grupo = grupos.obtener_grupo(self.conn, grupo_id)
        if not grupos.listar_estudiantes(self.conn, grupo_id):
            raise ErrorClase(f"El grupo «{grupo['nombre']}» no tiene estudiantes. Agregue la lista antes de abrir la clase.")
        if crear_red:
            datos = datos_de_la_red(self.conn)
            try:
                ip = await asyncio.to_thread(self.punto.encender, datos["ssid"], datos["clave"])
            except ErrorPuntoDeAcceso as e:
                raise ErrorClase(str(e)) from e
        elif not ip or not red.ip_valida(ip):
            raise ErrorClase("Esa red ya no está disponible en esta computadora. Revise la Wi-Fi y vuelva a intentarlo.")
        try:
            sock = red.abrir_socket(ip, self.puertos)
        except OSError as e:
            if crear_red:
                await asyncio.to_thread(self.punto.apagar)
            raise ErrorClase(str(e)) from e
        puerto = sock.getsockname()[1]

        clase_id, t = nuevo_id(), ahora()
        self.conn.execute(
            "INSERT INTO clase(id, grupo_id, fecha, abierta_en, ip, puerto, punto_de_acceso_propio) VALUES (?,?,?,?,?,?,?)",
            (clase_id, grupo_id, date.today().isoformat(), t, ip, puerto, int(crear_red)))
        config = uvicorn.Config(crear_app(self), log_level="warning", access_log=False, lifespan="off",
                                ws_ping_interval=20, ws_ping_timeout=20, timeout_graceful_shutdown=3,
                                limit_concurrency=MAX_CONEXIONES + 50)
        servidor = _ServidorSinSenales(config)
        tarea = asyncio.create_task(servidor.serve(sockets=[sock]))
        self.clase = ClaseEnVivo(clase_id, grupo_id, ip, puerto, t, crear_red, servidor, tarea, sock)
        # Esperar a que el servidor esté atendiendo antes de responder.
        for _ in range(200):
            if servidor.started or tarea.done():
                break
            await asyncio.sleep(0.01)
        if tarea.done():
            self.clase = None
            sock.close()
            self.conn.execute("UPDATE clase SET cerrada_en = ? WHERE id = ?", (ahora(), clase_id))
            if crear_red:
                await asyncio.to_thread(self.punto.apagar)
            raise ErrorClase("No se pudo arrancar el servidor de estudiantes.")
        if crear_red:
            self.clase.vigilancia = asyncio.create_task(self._vigilar_red())
        await self.avisar_docentes()
        return self.estado_docente()

    async def cerrar(self) -> dict:
        clase = self.clase
        if not clase:
            raise ErrorClase("No hay ninguna clase abierta.")
        # 1. Avisar a los teléfonos y cerrar sus conexiones.
        for conjunto in list(clase.sockets.values()):
            for ws in list(conjunto):
                with contextlib.suppress(Exception):
                    await ws.send_json({"tipo": "cerrada"})
                    await ws.close(code=1000)
        if clase.vigilancia:
            clase.vigilancia.cancel()
        if clase.reloj:
            clase.reloj.cancel()
        if clase.cierre:
            clase.cierre.cancel()
        asistencia.terminar(self.conn, clase.id)
        if clase.lanzamiento_id:
            en_vivo.cerrar(self.conn, clase.lanzamiento_id)
        if clase.partida_id:
            en_vivo.terminar_partida(self.conn, clase.partida_id)
        # 2. Apagar el servidor de estudiantes y soltar el puerto.
        clase.servidor.should_exit = True
        with contextlib.suppress(Exception):
            await asyncio.wait_for(clase.tarea, timeout=6)
        clase.sock.close()
        t = ahora()
        self.conn.execute("UPDATE clase SET cerrada_en = ? WHERE id = ?", (t, clase.id))
        self.conn.execute("UPDATE conexion SET salio_en = ? WHERE clase_id = ? AND salio_en IS NULL", (t, clase.id))
        self.clase = None
        # 3. Apagar la Wi-Fi del aula si la creó la app.
        if clase.propio:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(self.punto.apagar)
        await self.avisar_docentes()
        return self.estado_docente()

    async def _vigilar_red(self) -> None:
        """Si la Wi-Fi del aula se apaga sola durante la clase (ahorro de energía, la tarjeta se reinicia), se
        vuelve a encender con el mismo nombre y clave: los teléfonos se reconectan solos."""
        while self.clase and self.clase.propio:
            await asyncio.sleep(VIGILAR_RED_CADA)
            clase = self.clase
            if not clase:
                return
            if await asyncio.to_thread(self.punto.encendido):
                continue
            datos = datos_de_la_red(self.conn)
            try:
                await asyncio.to_thread(self.punto.encender, datos["ssid"], datos["clave"])
                clase.aviso_red = "La Wi-Fi del aula se apagó y se volvió a encender. Los teléfonos se reconectan solos."
            except ErrorPuntoDeAcceso:
                clase.aviso_red = ("La Wi-Fi del aula se apagó y no se pudo volver a encender. Cierre la clase y"
                                   " ábrala de nuevo.")
            await self.avisar_docentes()

    # ------------------------------------------------------------------ asistencia

    def _la_clase(self) -> ClaseEnVivo:
        if not self.clase:
            raise ErrorClase("No hay ninguna clase abierta.")
        return self.clase

    async def empezar_asistencia(self, minutos_tarde: int | None = None) -> dict:
        c = self._la_clase()
        asistencia.empezar(self.conn, c.id, minutos_tarde)
        if not c.reloj or c.reloj.done():
            c.reloj = asyncio.create_task(self._reloj())
        c.pantalla = "asistencia"
        await self.avisar_todos_los_telefonos()
        await self.avisar_docentes()
        return self.estado_docente()

    async def terminar_asistencia(self) -> dict:
        c = self._la_clase()
        asistencia.terminar(self.conn, c.id)
        if c.reloj:
            c.reloj.cancel()
            c.reloj = None
        if c.pantalla == "asistencia":
            c.pantalla = "entrada"
        await self.avisar_todos_los_telefonos()
        await self.avisar_docentes()
        return self.estado_docente()

    async def _reloj(self) -> None:
        """Mientras se pasa lista, avisa al panel y al proyector justo cuando cambia el código."""
        while self.clase and asistencia.abierta(self.conn, self.clase.id):
            await asyncio.sleep(max(0.05, asistencia.cambia_en() - time.time() + 0.05))
            await self.avisar_docentes()

    async def marcar_asistencia(self, token: str | None, escrito: str, via: str) -> dict:
        """El teléfono manda el código. Devuelve la marca o lanza ErrorAsistencia con el motivo."""
        c = self._la_clase()
        d = identidad.dispositivo_por_token(self.conn, c.grupo_id, token)
        if not d or d["estado"] != "activo":
            raise asistencia.ErrorAsistencia("Primero elija su nombre en la lista.")
        if not asistencia.abierta(self.conn, c.id):
            raise asistencia.ErrorAsistencia("Ahora no se está pasando lista.")
        ya = asistencia.marca_de(self.conn, c.id, d["estudiante_id"])
        if ya:
            return ya
        t = time.monotonic()
        fallos = [x for x in c.intentos.get(d["id"], []) if t - x < 60]
        if len(fallos) >= INTENTOS_POR_MINUTO:
            c.intentos[d["id"]] = fallos
            raise asistencia.ErrorAsistencia("Demasiados intentos. Espere un minuto y escriba el código del proyector.")
        if not asistencia.es_valido(c.clave, escrito):
            c.intentos[d["id"]] = [*fallos, t]
            raise asistencia.ErrorAsistencia("Ese no es el código del proyector. Revíselo: cambia cada 15 segundos.")
        marca = asistencia.marcar_desde_telefono(self.conn, c.id, d, via)
        c.intentos.pop(d["id"], None)
        await self.avisar_docentes()
        return marca

    async def marcar_a_mano(self, clase_id: str, estudiante_id: str, estado: str | None) -> None:
        asistencia.marcar_a_mano(self.conn, clase_id, estudiante_id, estado)
        c = self.clase
        if c and c.id == clase_id:
            for d in identidad.listar(self.conn, c.grupo_id):
                if d["estudiante_id"] == estudiante_id and d["estado"] == "activo":
                    await self.avisar_telefono(d["id"])
            await self.avisar_docentes()

    def _asistencia_docente(self, c: ClaseEnVivo) -> dict | None:
        fila = self.conn.execute("SELECT asistencia_desde, asistencia_hasta, tarde_desde FROM clase WHERE id = ?",
                                 (c.id,)).fetchone()
        if fila["asistencia_desde"] is None:
            return None
        lista = asistencia.lista_de_clase(self.conn, c.id)
        datos: dict[str, Any] = {"abierta": fila["asistencia_hasta"] is None, "desde": fila["asistencia_desde"],
                                 "hasta": fila["asistencia_hasta"],
                                 "tarde_desde": fila["tarde_desde"], "resumen": asistencia.resumen(lista),
                                 "lista": lista}
        if datos["abierta"]:
            cod = asistencia.codigo(c.clave, asistencia.ventana())
            datos.update({
                "codigo": cod,
                "qr": segno.make(f"{c.url}?c={cod}", error="m").svg_data_uri(scale=10, border=2, dark="#000",
                                                                              light="#fff"),
                "cambia_en": int(asistencia.cambia_en() * 1000),
                "segundos": asistencia.VENTANA,
            })
        return datos

    # ------------------------------------------------------------------ preguntas en vivo (M3)

    def _cerrar_actual(self, c: ClaseEnVivo) -> None:
        if c.cierre:
            c.cierre.cancel()
            c.cierre = None
        if c.lanzamiento_id:
            en_vivo.cerrar(self.conn, c.lanzamiento_id)

    async def _lanzar(self, p: dict, modo: str, pregunta_id: str | None = None) -> dict:
        c = self._la_clase()
        self._cerrar_actual(c)
        lanz = en_vivo.lanzar(self.conn, c.id, p, modo, pregunta_id, c.partida_id if modo == "juego" else None)
        c.lanzamiento_id = lanz["id"]
        c.pantalla = "pregunta"
        if lanz["segundos"]:
            c.cierre = asyncio.create_task(self._cerrar_al_vencer(lanz["id"], en_vivo.vence_ms(lanz)))
        await self.avisar_todos_los_telefonos()
        await self.avisar_docentes()
        return self.estado_docente()

    async def _cerrar_al_vencer(self, lanzamiento_id: str, vence: int) -> None:
        await asyncio.sleep(max(0, (vence + en_vivo.GRACIA_MS - en_vivo.ahora_ms()) / 1000))
        c = self.clase
        if c and c.lanzamiento_id == lanzamiento_id:
            c.cierre = None
            en_vivo.cerrar(self.conn, lanzamiento_id)
            await self.avisar_todos_los_telefonos()
            await self.avisar_docentes()

    async def sondeo(self, pregunta_id: str | None = None, datos: dict | None = None) -> dict:
        """Una pregunta suelta, sin tiempo ni puntos: del banco (`pregunta_id`) o escrita en el momento (`datos`)."""
        c = self._la_clase()
        if c.partida_id:
            raise ErrorClase("Hay un juego en curso. Termínelo antes de hacer un sondeo.")
        if pregunta_id:
            p = preguntas.obtener_pregunta(self.conn, pregunta_id)
        else:
            p = preguntas.validar({**(datos or {}), "segundos": None}, sin_correcta=True)
        return await self._lanzar(p, "sondeo", pregunta_id)

    async def empezar_juego(self, banco_id: str) -> dict:
        c = self._la_clase()
        if c.partida_id:
            raise ErrorClase("Ya hay un juego en curso.")
        partida = en_vivo.empezar_partida(self.conn, c.id, banco_id)
        c.partida_id = partida["id"]
        return await self.siguiente_pregunta()

    async def siguiente_pregunta(self) -> dict:
        c = self._la_clase()
        if not c.partida_id:
            raise ErrorClase("No hay ningún juego en curso.")
        partida = en_vivo.obtener_partida(self.conn, c.partida_id)
        sig = partida["siguiente"]
        if not sig:
            raise ErrorClase("Ya no quedan preguntas en este juego.")
        return await self._lanzar(sig, "juego", sig["id"])

    async def cerrar_pregunta(self) -> dict:
        c = self._la_clase()
        self._cerrar_actual(c)
        await self.avisar_todos_los_telefonos()
        await self.avisar_docentes()
        return self.estado_docente()

    async def terminar_juego(self) -> dict:
        c = self._la_clase()
        if not c.partida_id:
            raise ErrorClase("No hay ningún juego en curso.")
        self._cerrar_actual(c)
        en_vivo.terminar_partida(self.conn, c.partida_id)
        c.pantalla = "tabla"
        await self.avisar_todos_los_telefonos()
        await self.avisar_docentes()
        return self.estado_docente()

    async def mostrar(self, pantalla: str) -> dict:
        """El docente elige qué muestra el proyector. «entrada» también quita la pregunta de los teléfonos."""
        c = self._la_clase()
        if pantalla not in ("entrada", "asistencia", "pregunta", "tabla"):
            raise ErrorClase("Pantalla desconocida.")
        if pantalla == "tabla" and not (c.partida_id or self._ultima_partida(c)):
            raise ErrorClase("No hay ningún juego para mostrar.")
        if pantalla == "pregunta" and not c.lanzamiento_id:
            raise ErrorClase("No hay ninguna pregunta para mostrar.")
        if pantalla == "entrada":
            self._cerrar_actual(c)
            c.lanzamiento_id = None
            if c.partida_id and en_vivo.obtener_partida(self.conn, c.partida_id)["terminada_en"]:
                c.partida_id = None
            c.proyectada = None
            await self.avisar_todos_los_telefonos()
        c.pantalla = pantalla
        await self.avisar_docentes()
        return self.estado_docente()

    def _ultima_partida(self, c: ClaseEnVivo) -> str | None:
        f = self.conn.execute("SELECT id FROM partida WHERE clase_id = ? ORDER BY empezada_en DESC LIMIT 1",
                              (c.id,)).fetchone()
        return f[0] if f else None

    def _dispositivo_activo(self, token: str | None) -> dict:
        c = self._la_clase()
        d = identidad.dispositivo_por_token(self.conn, c.grupo_id, token)
        if not d or d["estado"] != "activo":
            raise preguntas.ErrorPregunta("Primero elija su nombre en la lista.")
        return d

    async def responder(self, token: str | None, lanzamiento_id: str, respuesta_id: str, valor) -> dict:
        c = self._la_clase()
        d = self._dispositivo_activo(token)
        if lanzamiento_id != c.lanzamiento_id:
            ya = en_vivo.respuesta_de(self.conn, lanzamiento_id, d["estudiante_id"]) if lanzamiento_id else None
            if ya:
                return ya
            raise preguntas.ErrorPregunta("La pregunta ya se cerró.")
        r = en_vivo.responder(self.conn, lanzamiento_id, d["estudiante_id"], respuesta_id, valor)
        # En el juego, si ya respondieron todos los que están conectados, se cierra sin esperar el tiempo.
        lanz = en_vivo.obtener(self.conn, lanzamiento_id)
        if lanz["modo"] == "juego" and not lanz["cerrado_en"]:
            esperados = self._esperados(c)
            if esperados and en_vivo.contar_respuestas(self.conn, lanzamiento_id) >= esperados:
                self._cerrar_actual(c)
                await self.avisar_todos_los_telefonos()
        self.avisar_docentes_pronto()
        return r

    def _esperados(self, c: ClaseEnVivo) -> int:
        return len({d["estudiante_id"] for d in identidad.listar(self.conn, c.grupo_id)
                    if d["estado"] == "activo" and self.conectado(d["id"])})

    async def no_entendi(self, token: str | None) -> int:
        """Suma un «no entendí» anónimo. Devuelve cuántos segundos faltan para que este teléfono pueda volver a sumar."""
        c = self._la_clase()
        d = self._dispositivo_activo(token)
        t = time.monotonic()
        antes = c.ultimo_no_entendi.get(d["id"])
        if antes is not None and t - antes < NO_ENTENDI_CADA:
            return int(NO_ENTENDI_CADA - (t - antes)) + 1
        c.ultimo_no_entendi[d["id"]] = t
        en_vivo.no_entendi(self.conn, c.id)
        self.avisar_docentes_pronto()
        return int(NO_ENTENDI_CADA)

    async def preguntar_anonimo(self, token: str | None, texto: str) -> None:
        c = self._la_clase()
        d = self._dispositivo_activo(token)
        t = time.monotonic()
        envios = [x for x in c.envios_anonimos.get(d["id"], []) if t - x < 120]
        if len(envios) >= ANONIMAS_POR_2_MIN:
            raise preguntas.ErrorPregunta("Ya mandó varias preguntas. Espere un par de minutos.")
        en_vivo.pregunta_anonima(self.conn, c.id, texto)
        c.envios_anonimos[d["id"]] = [*envios, t]
        await self.avisar_docentes()

    async def marcar_anonima(self, anonima_id: str, estado: str) -> None:
        en_vivo.marcar_anonima(self.conn, anonima_id, estado)
        c = self.clase
        if c and c.proyectada == anonima_id and estado == "oculta":
            c.proyectada = None
            if c.pantalla == "anonima":
                c.pantalla = "entrada"
        await self.avisar_docentes()

    async def proyectar_anonima(self, anonima_id: str | None) -> None:
        c = self._la_clase()
        if anonima_id and not self.conn.execute("SELECT 1 FROM pregunta_anonima WHERE id = ? AND clase_id = ?",
                                                (anonima_id, c.id)).fetchone():
            raise ErrorClase("Esa pregunta ya no está.")
        c.proyectada = anonima_id
        c.pantalla = "anonima" if anonima_id else "entrada"
        await self.avisar_docentes()

    def imagen_actual(self, lanzamiento_id: str) -> str | None:
        c = self.clase
        if not c or c.lanzamiento_id != lanzamiento_id:
            return None
        return en_vivo.obtener(self.conn, lanzamiento_id)["imagen"]

    def _en_vivo_docente(self, c: ClaseEnVivo) -> dict:
        datos: dict[str, Any] = {"pantalla": c.pantalla, "no_entendi": en_vivo.contar_no_entendi(self.conn, c.id),
                                 "anonimas": en_vivo.anonimas(self.conn, c.id), "proyectada": c.proyectada,
                                 "partida": None, "lanzamiento": None, "tabla": None}
        partida_id = c.partida_id or (self._ultima_partida(c) if c.pantalla == "tabla" else None)
        if partida_id:
            p = en_vivo.obtener_partida(self.conn, partida_id)
            datos["partida"] = {"id": p["id"], "titulo": p["titulo"], "hechas": p["hechas"], "total": p["total"],
                                "hay_siguiente": p["siguiente"] is not None, "terminada": p["terminada_en"] is not None}
            datos["tabla"] = en_vivo.tabla(self.conn, partida_id)
        if c.lanzamiento_id:
            l = en_vivo.obtener(self.conn, c.lanzamiento_id)
            vence = en_vivo.vence_ms(l)
            abierta = en_vivo.abierta(l)
            datos["lanzamiento"] = {
                **{k: l[k] for k in ("id", "modo", "tipo", "enunciado", "imagen", "opciones", "correctas", "segundos")},
                "abierta": abierta,
                "restan_ms": max(0, vence - en_vivo.ahora_ms()) if vence and abierta else None,
                "respondieron": en_vivo.contar_respuestas(self.conn, l["id"]),
                "esperados": self._esperados(c),
                "distribucion": en_vivo.distribucion(self.conn, l),
            }
        return datos

    def _pregunta_estudiante(self, c: ClaseEnVivo, estudiante_id: str) -> dict | None:
        if not c.lanzamiento_id:
            return None
        l = en_vivo.obtener(self.conn, c.lanzamiento_id)
        abierta = en_vivo.abierta(l)
        vence = en_vivo.vence_ms(l)
        mia = en_vivo.respuesta_de(self.conn, l["id"], estudiante_id)
        datos: dict[str, Any] = {
            "id": l["id"], "modo": l["modo"], "tipo": l["tipo"], "enunciado": l["enunciado"],
            "imagen": f"/e/imagen/{l['id']}" if l["imagen"] else None,
            "opciones": l["opciones"],
            "varias": l["tipo"] == "opcion" and len(l["correctas"]) > 1,
            "abierta": abierta,
            "restan_ms": max(0, vence - en_vivo.ahora_ms()) if vence and abierta else None,
            "mia": None,
        }
        if mia:
            # mientras está abierta no se dice si acertó: así no se lo pasa al compañero
            datos["mia"] = {"valor": mia["valor"]} if abierta else mia
        if not abierta:
            datos["correctas"] = l["correctas"] or None
            if l["partida_id"]:
                puesto = next((t for t in en_vivo.tabla(self.conn, l["partida_id"], None)
                               if t["estudiante_id"] == estudiante_id), None)
                datos["juego"] = {"puntos": puesto["puntos"] if puesto else 0,
                                  "posicion": puesto["posicion"] if puesto else None}
        return datos

    def avisar_docentes_pronto(self) -> None:
        """Con muchas respuestas seguidas, se avisa al panel a lo sumo cada 0,3 s en vez de una vez por respuesta."""
        if getattr(self, "_aviso_pendiente", None) and not self._aviso_pendiente.done():
            return

        async def luego():
            await asyncio.sleep(0.3)
            await self.avisar_docentes()

        self._aviso_pendiente = asyncio.create_task(luego())

    async def avisar_todos_los_telefonos(self) -> None:
        c = self.clase
        if not c:
            return
        for dispositivo_id in list(c.sockets):
            await self.avisar_telefono(dispositivo_id)

    async def cerrar_si_abierta(self) -> None:
        if self.clase:
            await self.cerrar()

    # ------------------------------------------------------------------ teléfonos

    def conectado(self, dispositivo_id: str) -> bool:
        c = self.clase
        if not c:
            return False
        if c.sockets.get(dispositivo_id):
            return True
        return time.monotonic() - c.consultas.get(dispositivo_id, -1e9) < SEGUNDOS_CONSULTA

    def total_sockets(self) -> int:
        return sum(len(s) for s in self.clase.sockets.values()) if self.clase else 0

    async def telefono_entro(self, dispositivo_id: str, ws: WebSocket | None = None) -> None:
        c = self.clase
        if not c:
            return
        antes = self.conectado(dispositivo_id)
        if ws is not None:
            c.sockets.setdefault(dispositivo_id, set()).add(ws)
        else:
            c.consultas[dispositivo_id] = time.monotonic()
        identidad.tocar(self.conn, dispositivo_id)
        if dispositivo_id not in c.conexiones:
            cid = nuevo_id()
            self.conn.execute("INSERT INTO conexion(id, clase_id, dispositivo_id, entro_en) VALUES (?,?,?,?)",
                              (cid, c.id, dispositivo_id, ahora()))
            c.conexiones[dispositivo_id] = cid
        if not antes:
            await self.avisar_docentes()

    async def telefono_salio(self, dispositivo_id: str, ws: WebSocket) -> None:
        c = self.clase
        if not c:
            return
        conjunto = c.sockets.get(dispositivo_id, set())
        conjunto.discard(ws)
        if not conjunto:
            c.sockets.pop(dispositivo_id, None)
            c.consultas.pop(dispositivo_id, None)
            cid = c.conexiones.pop(dispositivo_id, None)
            if cid:
                self.conn.execute("UPDATE conexion SET salio_en = ? WHERE id = ?", (ahora(), cid))
            await self.avisar_docentes()

    def estado_estudiante(self, token: str | None) -> dict[str, Any]:
        """Lo que ve el teléfono. La lista de nombres solo va mientras tiene que elegir."""
        c = self.clase
        if not c:
            return {"clase": None}
        grupo = grupos.obtener_grupo(self.conn, c.grupo_id)
        d = identidad.dispositivo_por_token(self.conn, c.grupo_id, token)
        estado = d["estado"] if d else "nuevo"
        respuesta: dict[str, Any] = {
            "clase": {"id": c.id, "grupo_id": c.grupo_id, "grupo": grupo["nombre"], "asignatura": grupo["asignatura"]},
            "yo": {"estado": estado if estado != "liberado" else "nuevo"},
        }
        if d and estado in ("activo", "pendiente"):
            respuesta["yo"]["nombre"] = d["estudiante_nombre"]
        if d and estado == "activo":
            fila = self.conn.execute("SELECT asistencia_desde, asistencia_hasta FROM clase WHERE id = ?",
                                     (c.id,)).fetchone()
            if fila["asistencia_desde"] is not None:
                respuesta["asistencia"] = {"abierta": fila["asistencia_hasta"] is None,
                                           "marca": asistencia.marca_de(self.conn, c.id, d["estudiante_id"])}
            respuesta["pregunta"] = self._pregunta_estudiante(c, d["estudiante_id"])
        if respuesta["yo"]["estado"] == "nuevo":
            respuesta["lista"] = [{"id": e["id"], "nombre": e["nombre"]}
                                  for e in grupos.listar_estudiantes(self.conn, c.grupo_id) if not e["retirado"]]
        return respuesta

    async def avisar_telefono(self, dispositivo_id: str) -> None:
        """Le manda al teléfono su estado nuevo (por ejemplo, el docente lo aprobó)."""
        c = self.clase
        if not c:
            return
        for ws in list(c.sockets.get(dispositivo_id, ())):
            with contextlib.suppress(Exception):
                await ws.send_json({"tipo": "revisar"})

    # ------------------------------------------------------------------ docente

    def estado_docente(self) -> dict[str, Any]:
        c = self.clase
        if not c:
            return {"abierta": False}
        grupo = grupos.obtener_grupo(self.conn, c.grupo_id)
        dispositivos = []
        for d in identidad.listar(self.conn, c.grupo_id):
            d["conectado"] = self.conectado(d["id"])
            dispositivos.append(d)
        return {
            "abierta": True,
            "id": c.id,
            "grupo": grupo,
            "ip": c.ip,
            "puerto": c.puerto,
            "url": c.url,
            "qr": segno.make(c.url, error="m").svg_data_uri(scale=10, border=2, dark="#000", light="#fff"),
            "abierta_en": c.abierta_en,
            "wifi": self._wifi() if c.propio else None,
            "aviso_red": c.aviso_red,
            "llegaron": self.conn.execute(
                "SELECT count(DISTINCT dispositivo_id) FROM conexion WHERE clase_id = ?", (c.id,)).fetchone()[0],
            "conectados": sum(1 for d in dispositivos if d["conectado"]),
            "pendientes": sum(1 for d in dispositivos if d["estado"] == "pendiente"),
            "dispositivos": dispositivos,
            "asistencia": self._asistencia_docente(c),
            "en_vivo": self._en_vivo_docente(c),
        }

    def _wifi(self) -> dict:
        datos = datos_de_la_red(self.conn)
        return {**datos, "qr": qr_wifi(datos["ssid"], datos["clave"])}

    async def avisar_docentes(self) -> None:
        if not self.docentes:
            return
        estado = self.estado_docente()
        for ws in list(self.docentes):
            try:
                await ws.send_json({"tipo": "clase", "clase": estado})
            except Exception:
                self.docentes.discard(ws)
