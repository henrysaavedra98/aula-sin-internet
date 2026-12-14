"""Servidor del docente: solo escucha en 127.0.0.1 y cada pedido lleva el token (`X-Aula-Token`).

Los errores que debe leer el docente salen como 422 con `detail` en español.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from . import VERSION, asistencia, diagnostico, en_vivo, preguntas, grupos, identidad, importar, punto_de_acceso, red, respaldo
from .clase import Aula, ErrorClase

# La interfaz del escritorio: Tauri (Linux usa tauri://localhost; Windows, http://tauri.localhost) y Vite en desarrollo.
ORIGENES = ["tauri://localhost", "http://tauri.localhost", "https://tauri.localhost",
            "http://localhost:1430", "http://127.0.0.1:1430"]


class EstudianteNuevo(BaseModel):
    nombre: str
    carne: str | None = None


class NuevoGrupo(BaseModel):
    nombre: str
    asignatura: str = ""
    institucion: str = ""
    estudiantes: list[EstudianteNuevo | str] = Field(default_factory=list)


class DatosGrupo(BaseModel):
    nombre: str
    asignatura: str = ""
    institucion: str = ""


class NuevosEstudiantes(BaseModel):
    estudiantes: list[EstudianteNuevo | str]


class CambioEstudiante(BaseModel):
    nombre: str | None = None
    carne: str | None = None
    retirado: bool | None = None


class Orden(BaseModel):
    ids: list[str]


class Archivar(BaseModel):
    archivado: bool = True


class Archivo(BaseModel):
    nombre_archivo: str
    contenido: str = Field(max_length=8 * 1024 * 1024)  # base64 de hasta ~5 MB
    grupo_id: str | None = None


class Abrir(BaseModel):
    grupo_id: str
    ip: str | None = None
    crear_red: bool = False


class DatosRed(BaseModel):
    ssid: str
    clave: str


class Restaurar(BaseModel):
    nombre: str


class EmpezarAsistencia(BaseModel):
    minutos_tarde: int | None = None


class MarcaManual(BaseModel):
    clase_id: str
    estudiante_id: str
    estado: str | None = None  # None: sin marcar


class DatosBanco(BaseModel):
    titulo: str
    grupo_id: str | None = None


class DatosPregunta(BaseModel):
    tipo: str
    enunciado: str
    imagen: str | None = Field(default=None, max_length=500_000)
    opciones: list[str] = Field(default_factory=list)
    correctas: list[int] | list[str] = Field(default_factory=list)
    segundos: int | None = None
    puntos: int = 1000


class Sondeo(BaseModel):
    pregunta_id: str | None = None
    pregunta: DatosPregunta | None = None


class Juego(BaseModel):
    banco_id: str


class Pantalla(BaseModel):
    pantalla: str


class EstadoAnonima(BaseModel):
    estado: str


class Proyectar(BaseModel):
    anonima_id: str | None = None


class ImportarBanco(BaseModel):
    contenido: str = Field(max_length=40 * 1024 * 1024)  # base64
    grupo_id: str | None = None


class Exportar(BaseModel):
    formato: str
    ruta: str | None = None  # Tauri: el archivo que eligió el docente; sin ruta, se devuelve el contenido


class Corregir(BaseModel):
    estudiante_id: str


def nombre_de_archivo(texto: str, que: str = "Asistencia") -> str:
    """«Asistencia - Taller de Algoritmos · G1», sin caracteres que Windows no acepta en un nombre de archivo."""
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", texto).strip(" .") or "grupo"
    return f"{que} - {limpio}"[:120]


def entregar(contenido: bytes, tipo: str, nombre: str, extension: str, ruta: str | None):
    """Sin ruta (navegador de desarrollo), devuelve el archivo. Con ruta (la eligió el docente en «Guardar como»), lo
    escribe ahí."""
    if ruta is None:
        return Response(contenido, media_type=tipo,
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(nombre + extension)}"})
    destino = Path(ruta)
    if not destino.is_absolute() or not destino.name.lower().endswith(extension):
        raise asistencia.ErrorAsistencia(f"El archivo tiene que terminar en {extension}.")
    if not destino.parent.is_dir():
        raise asistencia.ErrorAsistencia("Esa carpeta no existe.")
    try:
        destino.write_bytes(contenido)
    except OSError as ex:
        raise asistencia.ErrorAsistencia(f"No se pudo guardar el archivo: {ex.strerror or ex}.") from ex
    return {"ruta": str(destino)}


def _dicts(estudiantes: list) -> list:
    return [e.model_dump() if isinstance(e, BaseModel) else e for e in estudiantes]


def crear_app(aula: Aula, token: str, info: dict | None = None, datos: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def ciclo(_app):
        yield
        await aula.cerrar_si_abierta()  # al apagarse el motor, nada queda abierto en la red

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=ciclo)
    app.add_middleware(CORSMiddleware, allow_origins=ORIGENES, allow_methods=["*"], allow_headers=["*"])
    conn = aula.conn

    def autorizado(x_aula_token: str | None = Header(default=None)) -> None:
        if not x_aula_token or not hmac.compare_digest(x_aula_token, token):
            raise HTTPException(status_code=401, detail="Falta el permiso de la app.")

    @app.exception_handler(grupos.ErrorGrupo)
    @app.exception_handler(identidad.ErrorIdentidad)
    @app.exception_handler(ErrorClase)
    @app.exception_handler(importar.ErrorImportar)
    @app.exception_handler(punto_de_acceso.ErrorPuntoDeAcceso)
    @app.exception_handler(respaldo.ErrorRespaldo)
    @app.exception_handler(asistencia.ErrorAsistencia)
    @app.exception_handler(preguntas.ErrorPregunta)
    async def error_para_el_docente(_request: Request, exc: Exception):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.get("/salud")
    async def salud():
        return {"ok": True, "version": VERSION}

    ruta = {"dependencies": [Depends(autorizado)]}

    @app.get("/info", **ruta)
    async def acerca():
        return {"version": VERSION, **(info or {})}

    async def tras_cambiar_lista(grupo_id: str) -> None:
        """Si el grupo tiene la clase abierta, el panel y los teléfonos ven la lista nueva."""
        if aula.clase and aula.clase.grupo_id == grupo_id:
            for did in list(aula.clase.sockets):
                await aula.avisar_telefono(did)
            await aula.avisar_docentes()

    @app.get("/grupos", **ruta)
    async def ver_grupos(archivados: bool = False):
        return grupos.listar_archivados(conn) if archivados else grupos.listar_grupos(conn)

    @app.post("/grupos", status_code=201, **ruta)
    async def nuevo_grupo(datos: NuevoGrupo):
        g = grupos.crear_grupo(conn, datos.nombre, datos.asignatura, datos.institucion)
        if datos.estudiantes:
            grupos.agregar_estudiantes(conn, g["id"], _dicts(datos.estudiantes))
        return grupos.obtener_grupo(conn, g["id"])

    @app.put("/grupos/{grupo_id}", **ruta)
    async def editar_grupo(grupo_id: str, datos: DatosGrupo):
        g = grupos.editar_grupo(conn, grupo_id, datos.nombre, datos.asignatura, datos.institucion)
        await tras_cambiar_lista(grupo_id)
        return g

    @app.post("/grupos/{grupo_id}/archivar", **ruta)
    async def archivar(grupo_id: str, datos: Archivar):
        if datos.archivado and aula.clase and aula.clase.grupo_id == grupo_id:
            raise ErrorClase("Cierre la clase de este grupo antes de archivarlo.")
        return grupos.archivar_grupo(conn, grupo_id, datos.archivado)

    @app.post("/importar/vista-previa", **ruta)
    async def vista_previa(archivo: Archivo):
        existentes = grupos.listar_estudiantes(conn, archivo.grupo_id) if archivo.grupo_id else []
        return importar.vista_previa(archivo.nombre_archivo, archivo.contenido, existentes)

    @app.put("/grupos/{grupo_id}/orden", **ruta)
    async def ordenar(grupo_id: str, datos: Orden):
        lista = grupos.ordenar_estudiantes(conn, grupo_id, datos.ids)
        await tras_cambiar_lista(grupo_id)
        return lista

    @app.patch("/estudiantes/{estudiante_id}", **ruta)
    async def cambiar_estudiante(estudiante_id: str, datos: CambioEstudiante):
        e = grupos.editar_estudiante(conn, estudiante_id, datos.nombre, datos.carne, datos.retirado)
        await tras_cambiar_lista(e["grupo_id"])
        return e

    @app.delete("/estudiantes/{estudiante_id}", **ruta)
    async def quitar_estudiante(estudiante_id: str):
        e = grupos._estudiante(conn, estudiante_id)
        grupos.quitar_estudiante(conn, estudiante_id)
        await tras_cambiar_lista(e["grupo_id"])
        return {"quitado": estudiante_id}

    @app.get("/grupos/{grupo_id}", **ruta)
    async def ver_grupo(grupo_id: str):
        g = grupos.obtener_grupo(conn, grupo_id)
        return {**g, "lista": grupos.listar_estudiantes(conn, grupo_id),
                "dispositivos": identidad.listar(conn, grupo_id)}

    @app.post("/grupos/{grupo_id}/estudiantes", **ruta)
    async def agregar(grupo_id: str, datos: NuevosEstudiantes):
        lista = grupos.agregar_estudiantes(conn, grupo_id, _dicts(datos.estudiantes))
        await tras_cambiar_lista(grupo_id)
        return lista

    @app.post("/grupos/{grupo_id}/liberar", **ruta)
    async def liberar(grupo_id: str):
        n = identidad.liberar_todos(conn, grupo_id)
        if aula.clase and aula.clase.grupo_id == grupo_id:
            for did in list(aula.clase.sockets):
                await aula.avisar_telefono(did)
        await aula.avisar_docentes()
        return {"liberados": n}

    @app.get("/redes", **ruta)
    async def redes():
        return red.listar_redes()

    @app.get("/clase", **ruta)
    async def clase():
        return aula.estado_docente()

    @app.post("/clase/abrir", **ruta)
    async def abrir(datos: Abrir):
        return await aula.abrir(datos.grupo_id, datos.ip, datos.crear_red)

    @app.get("/clase/diagnostico", **ruta)
    async def diagnosticar():
        c = aula.clase
        if not c:
            raise ErrorClase("No hay ninguna clase abierta.")
        llegaron = aula.estado_docente()["llegaron"]
        return await asyncio.to_thread(diagnostico.revisar, c.ip, c.puerto, c.propio, llegaron)

    @app.get("/punto-de-acceso", **ruta)
    async def ver_punto_de_acceso():
        estado = await asyncio.to_thread(aula.punto.disponible)
        return {**estado, **punto_de_acceso.datos_de_la_red(conn)}

    @app.put("/punto-de-acceso", **ruta)
    async def cambiar_punto_de_acceso(datos: DatosRed):
        if aula.clase and aula.clase.propio:
            raise ErrorClase("Cierre la clase antes de cambiar el nombre o la clave de la Wi-Fi del aula.")
        return punto_de_acceso.cambiar_datos(conn, datos.ssid, datos.clave)

    def carpeta_datos() -> Path:
        if datos is None:
            raise respaldo.ErrorRespaldo("Los respaldos no están disponibles.")
        return datos

    @app.get("/respaldos", **ruta)
    async def ver_respaldos():
        return {"carpeta": str(respaldo.carpeta(carpeta_datos())), "respaldos": respaldo.listar(carpeta_datos())}

    @app.post("/respaldos", status_code=201, **ruta)
    async def respaldar():
        return respaldo.crear(conn, carpeta_datos())

    @app.post("/respaldos/restaurar", **ruta)
    async def restaurar(datos_r: Restaurar):
        if aula.clase:
            raise ErrorClase("Cierre la clase antes de restaurar un respaldo.")
        return respaldo.restaurar(conn, carpeta_datos(), datos_r.nombre)

    # ------------------------------------------------------------------ asistencia (M2)

    @app.post("/clase/asistencia/empezar", **ruta)
    async def empezar_asistencia(datos_a: EmpezarAsistencia):
        return await aula.empezar_asistencia(datos_a.minutos_tarde)

    @app.post("/clase/asistencia/terminar", **ruta)
    async def terminar_asistencia():
        return await aula.terminar_asistencia()

    @app.post("/asistencia/marcar", **ruta)
    async def marcar_a_mano(m: MarcaManual):
        await aula.marcar_a_mano(m.clase_id, m.estudiante_id, m.estado)
        return {"ok": True}

    @app.get("/grupos/{grupo_id}/asistencia", **ruta)
    async def historial(grupo_id: str):
        return asistencia.historial(conn, grupo_id)

    @app.post("/grupos/{grupo_id}/asistencia/exportar", **ruta)
    async def exportar(grupo_id: str, e: Exportar):
        if e.formato not in asistencia.FORMATOS:
            raise asistencia.ErrorAsistencia("Formato desconocido.")
        hacer, tipo, extension = asistencia.FORMATOS[e.formato]
        nombre = nombre_de_archivo(grupos.obtener_grupo(conn, grupo_id)["nombre"])
        return entregar(hacer(conn, grupo_id), tipo, nombre, extension, e.ruta)

    @app.get("/grupos/{grupo_id}/asistencia/nombre-de-archivo", **ruta)
    async def sugerir_nombre(grupo_id: str):
        return {"nombre": nombre_de_archivo(grupos.obtener_grupo(conn, grupo_id)["nombre"])}

    # ------------------------------------------------------------------ bancos de preguntas (M3)

    @app.get("/bancos", **ruta)
    async def bancos(grupo_id: str | None = None):
        return preguntas.listar_bancos(conn, grupo_id)

    @app.post("/bancos", status_code=201, **ruta)
    async def crear_banco(b: DatosBanco):
        return preguntas.crear_banco(conn, b.titulo, b.grupo_id)

    @app.get("/bancos/{banco_id}", **ruta)
    async def ver_banco(banco_id: str):
        return preguntas.obtener_banco(conn, banco_id)

    @app.put("/bancos/{banco_id}", **ruta)
    async def editar_banco(banco_id: str, b: DatosBanco):
        return preguntas.editar_banco(conn, banco_id, b.titulo, b.grupo_id)

    @app.delete("/bancos/{banco_id}", **ruta)
    async def borrar_banco(banco_id: str):
        preguntas.borrar_banco(conn, banco_id)
        return {"ok": True}

    @app.post("/bancos/{banco_id}/preguntas", status_code=201, **ruta)
    async def crear_pregunta(banco_id: str, p: DatosPregunta):
        return preguntas.crear_pregunta(conn, banco_id, p.model_dump())

    @app.put("/preguntas/{pregunta_id}", **ruta)
    async def editar_pregunta(pregunta_id: str, p: DatosPregunta):
        return preguntas.editar_pregunta(conn, pregunta_id, p.model_dump())

    @app.delete("/preguntas/{pregunta_id}", **ruta)
    async def borrar_pregunta(pregunta_id: str):
        preguntas.borrar_pregunta(conn, pregunta_id)
        return {"ok": True}

    @app.put("/bancos/{banco_id}/orden", **ruta)
    async def ordenar(banco_id: str, o: Orden):
        preguntas.ordenar_preguntas(conn, banco_id, o.ids)
        return {"ok": True}

    @app.post("/bancos/{banco_id}/exportar", **ruta)
    async def exportar_banco(banco_id: str, e: Exportar):
        titulo = preguntas.obtener_banco(conn, banco_id)["titulo"]
        return entregar(preguntas.exportar_banco(conn, banco_id), "application/json",
                        nombre_de_archivo(titulo, "Banco"), ".banco.json", e.ruta)

    @app.post("/bancos/importar", status_code=201, **ruta)
    async def importar_banco(i: ImportarBanco):
        try:
            contenido = base64.b64decode(i.contenido, validate=True)
        except ValueError as ex:
            raise preguntas.ErrorPregunta("No se pudo leer el archivo.") from ex
        return preguntas.importar_banco(conn, contenido, i.grupo_id)

    # ------------------------------------------------------------------ en la clase (M3)

    @app.post("/clase/sondeo", **ruta)
    async def sondeo(s_: Sondeo):
        if not s_.pregunta_id and not s_.pregunta:
            raise preguntas.ErrorPregunta("Falta la pregunta.")
        return await aula.sondeo(s_.pregunta_id, s_.pregunta.model_dump() if s_.pregunta else None)

    @app.post("/clase/juego/empezar", **ruta)
    async def empezar_juego(j: Juego):
        return await aula.empezar_juego(j.banco_id)

    @app.post("/clase/juego/siguiente", **ruta)
    async def siguiente():
        return await aula.siguiente_pregunta()

    @app.post("/clase/juego/terminar", **ruta)
    async def terminar_juego():
        return await aula.terminar_juego()

    @app.post("/clase/pregunta/cerrar", **ruta)
    async def cerrar_pregunta():
        return await aula.cerrar_pregunta()

    @app.post("/clase/pantalla", **ruta)
    async def pantalla(p: Pantalla):
        return await aula.mostrar(p.pantalla)

    @app.post("/clase/anonimas/proyectar", **ruta)
    async def proyectar(p: Proyectar):
        await aula.proyectar_anonima(p.anonima_id)
        return {"ok": True}

    @app.post("/anonimas/{anonima_id}", **ruta)
    async def marcar_anonima(anonima_id: str, e: EstadoAnonima):
        await aula.marcar_anonima(anonima_id, e.estado)
        return {"ok": True}

    # ------------------------------------------------------------------ resultados (M3)

    @app.get("/grupos/{grupo_id}/actividades", **ruta)
    async def actividades(grupo_id: str):
        grupos.obtener_grupo(conn, grupo_id)
        return en_vivo.actividades(conn, grupo_id)

    @app.get("/partidas/{partida_id}", **ruta)
    async def resultados(partida_id: str):
        return en_vivo.resultados_partida(conn, partida_id)

    @app.get("/lanzamientos/{lanzamiento_id}", **ruta)
    async def ver_lanzamiento(lanzamiento_id: str):
        l = en_vivo.obtener(conn, lanzamiento_id)
        return {**l, "distribucion": en_vivo.distribucion(conn, l)}

    @app.post("/partidas/{partida_id}/exportar", **ruta)
    async def exportar_partida(partida_id: str, e: Exportar):
        formatos = {"xlsx": (en_vivo.exportar_partida_xlsx, asistencia.FORMATOS["xlsx"][1], ".xlsx"),
                    "csv": (en_vivo.exportar_partida_csv, asistencia.FORMATOS["csv"][1], ".csv")}
        if e.formato not in formatos:
            raise preguntas.ErrorPregunta("Formato desconocido.")
        hacer, tipo, extension = formatos[e.formato]
        r = en_vivo.resultados_partida(conn, partida_id)
        nombre = nombre_de_archivo(f"{r['partida']['titulo']} {r['partida']['fecha']}", "Resultados")
        return entregar(hacer(conn, partida_id), tipo, nombre, extension, e.ruta)

    @app.get("/partidas/{partida_id}/nombre-de-archivo", **ruta)
    async def nombre_partida(partida_id: str):
        r = en_vivo.resultados_partida(conn, partida_id)
        return {"nombre": nombre_de_archivo(f"{r['partida']['titulo']} {r['partida']['fecha']}", "Resultados")}

    @app.get("/bancos/{banco_id}/nombre-de-archivo", **ruta)
    async def nombre_banco(banco_id: str):
        return {"nombre": nombre_de_archivo(preguntas.obtener_banco(conn, banco_id)["titulo"], "Banco")}

    @app.post("/clase/cerrar", **ruta)
    async def cerrar():
        return await aula.cerrar()

    async def tras_cambio(dispositivo: dict) -> dict:
        await aula.avisar_telefono(dispositivo["id"])
        await aula.avisar_docentes()
        return dispositivo

    @app.post("/dispositivos/{dispositivo_id}/aprobar", **ruta)
    async def aprobar(dispositivo_id: str):
        return await tras_cambio(identidad.aprobar(conn, dispositivo_id))

    @app.post("/dispositivos/{dispositivo_id}/rechazar", **ruta)
    async def rechazar(dispositivo_id: str):
        return await tras_cambio(identidad.rechazar(conn, dispositivo_id))

    @app.post("/dispositivos/{dispositivo_id}/desvincular", **ruta)
    async def desvincular(dispositivo_id: str):
        return await tras_cambio(identidad.desvincular(conn, dispositivo_id))

    @app.post("/dispositivos/{dispositivo_id}/expulsar", **ruta)
    async def expulsar(dispositivo_id: str):
        d = identidad.expulsar(conn, dispositivo_id)
        await tras_cambio(d)
        if aula.clase:  # además, se le cierra la conexión
            for ws in list(aula.clase.sockets.get(dispositivo_id, ())):
                try:
                    await ws.close(code=4003)
                except Exception:
                    pass
        return d

    @app.post("/dispositivos/{dispositivo_id}/readmitir", **ruta)
    async def readmitir(dispositivo_id: str):
        return await tras_cambio(identidad.readmitir(conn, dispositivo_id))

    @app.post("/dispositivos/{dispositivo_id}/corregir", **ruta)
    async def corregir(dispositivo_id: str, datos: Corregir):
        return await tras_cambio(identidad.corregir(conn, dispositivo_id, datos.estudiante_id))

    @app.websocket("/eventos")
    async def eventos(ws: WebSocket):
        if not hmac.compare_digest(ws.query_params.get("token", ""), token):
            await ws.close(code=4001)
            return
        await ws.accept()
        aula.docentes.add(ws)
        try:
            await ws.send_json({"tipo": "clase", "clase": aula.estado_docente()})
            while True:
                await ws.receive_text()  # solo latidos
        except WebSocketDisconnect:
            pass
        finally:
            aula.docentes.discard(ws)

    return app
