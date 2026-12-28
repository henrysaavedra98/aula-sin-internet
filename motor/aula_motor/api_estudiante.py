"""Servidor de estudiantes: lo único que escucha en la red del aula.

Solo tiene las rutas del estudiante (`/e/…`) y los archivos de su página. Ninguna ruta del docente existe aquí.
El teléfono se identifica con su token: una cookie `HttpOnly` y, de respaldo, una copia en `localStorage` que la
página manda en la cabecera `X-Aula-Token` (si el navegador perdió la cookie, se le vuelve a poner).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import base64

from . import asistencia, identidad, preguntas

if TYPE_CHECKING:
    from .clase import Aula

WEB = Path(__file__).parent / "estudiante_web"
MAX_CUERPO = 16 * 1024          # ningún pedido del estudiante necesita más (las entregas, en M4, tendrán su ruta)
MAX_MENSAJE_WS = 4 * 1024
DOS_ANOS = 2 * 365 * 24 * 3600

SIN_PAGINA = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Aula sin internet</title>
<body style="font-family:system-ui,sans-serif;padding:1.5rem;font-size:1.2rem">
<h1>Falta la página del estudiante</h1><p>Compílela con <code>npm run build</code> en <code>apps/estudiante</code>.</p>"""


class Eleccion(BaseModel):
    estudiante_id: str


class Respuesta(BaseModel):
    lanzamiento_id: str = Field(max_length=64)
    id: str = Field(max_length=64)          # la genera el teléfono: los reintentos no se duplican
    valor: list[int] | str


class TextoAnonimo(BaseModel):
    texto: str = Field(max_length=280)  # mismo límite que en_vivo.MAX_TEXTO_ANONIMO (RF-3.8)


class Codigo(BaseModel):
    codigo: str = Field(max_length=20)
    qr: bool = False  # vino por el QR del proyector (la página lo leyó de ?c=)


def nombre_cookie(grupo_id: str) -> str:
    return f"aula_{grupo_id}"


def crear_app(aula: "Aula") -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def token_de(request: Request | WebSocket) -> str | None:
        c = aula.clase
        if not c:
            return None
        return request.cookies.get(nombre_cookie(c.grupo_id)) or request.headers.get("x-aula-token") or None

    def poner_cookie(resp: Response, token: str) -> None:
        if aula.clase:
            resp.set_cookie(nombre_cookie(aula.clase.grupo_id), token, max_age=DOS_ANOS, httponly=True,
                            samesite="strict", path="/")

    @app.middleware("http")
    async def proteger(request: Request, call_next):
        largo = request.headers.get("content-length")
        if largo and largo.isdigit() and int(largo) > MAX_CUERPO:
            return JSONResponse({"detail": "El pedido es demasiado grande."}, status_code=413)
        resp = await call_next(request)
        host = request.headers.get("host", "")
        resp.headers["Content-Security-Policy"] = (
            f"default-src 'self'; connect-src 'self' ws://{host}; img-src 'self' data:; style-src 'self';"
            " script-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/assets/"):
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/e/estado")
    async def estado(request: Request):
        token = token_de(request)
        datos = aula.estado_estudiante(token)
        c = aula.clase
        resp = JSONResponse(datos)
        if c and token:
            d = identidad.dispositivo_por_token(aula.conn, c.grupo_id, token)
            if d and d["estado"] in ("activo", "pendiente"):
                await aula.telefono_entro(d["id"])
                if not request.cookies.get(nombre_cookie(c.grupo_id)):
                    poner_cookie(resp, token)
        return resp

    @app.post("/e/elegir")
    async def elegir(eleccion: Eleccion, request: Request):
        c = aula.clase
        if not c:
            return JSONResponse({"detail": "La clase ya terminó."}, status_code=409)
        try:
            d, token = identidad.elegir_nombre(aula.conn, c.grupo_id, eleccion.estudiante_id, token_de(request),
                                               request.headers.get("user-agent"))
        except identidad.ErrorIdentidad as e:
            return JSONResponse({"detail": str(e)}, status_code=422)
        await aula.telefono_entro(d["id"])
        await aula.avisar_docentes()
        resp = JSONResponse({**aula.estado_estudiante(token), "token": token})
        poner_cookie(resp, token)
        return resp

    @app.post("/e/asistencia")
    async def marcar(datos: Codigo, request: Request):
        if not aula.clase:
            return JSONResponse({"detail": "La clase ya terminó."}, status_code=409)
        token = token_de(request)
        try:
            await aula.marcar_asistencia(token, datos.codigo, "qr" if datos.qr else "codigo")
        except asistencia.ErrorAsistencia as e:
            return JSONResponse({"detail": str(e)}, status_code=422)
        return JSONResponse(aula.estado_estudiante(token))

    @app.post("/e/responder")
    async def responder(datos: Respuesta, request: Request):
        if not aula.clase:
            return JSONResponse({"detail": "La clase ya terminó."}, status_code=409)
        token = token_de(request)
        try:
            r = await aula.responder(token, datos.lanzamiento_id, datos.id, datos.valor)
        except preguntas.ErrorPregunta as e:
            return JSONResponse({"detail": str(e)}, status_code=422)
        return JSONResponse({"ok": True, "id": r["id"], **aula.estado_estudiante(token)})

    @app.post("/e/no-entendi")
    async def no_entendi(request: Request):
        if not aula.clase:
            return JSONResponse({"detail": "La clase ya terminó."}, status_code=409)
        try:
            espera = await aula.no_entendi(token_de(request))
        except preguntas.ErrorPregunta as e:
            return JSONResponse({"detail": str(e)}, status_code=422)
        return {"espera": espera}

    @app.post("/e/preguntar")
    async def preguntar(datos: TextoAnonimo, request: Request):
        if not aula.clase:
            return JSONResponse({"detail": "La clase ya terminó."}, status_code=409)
        try:
            await aula.preguntar_anonimo(token_de(request), datos.texto)
        except preguntas.ErrorPregunta as e:
            return JSONResponse({"detail": str(e)}, status_code=422)
        return {"ok": True}

    @app.get("/e/imagen/{lanzamiento_id}")
    async def imagen(lanzamiento_id: str):
        datos = aula.imagen_actual(lanzamiento_id)
        if not datos:
            return Response(status_code=404)
        cabeza, _, b64 = datos.partition(",")
        tipo = cabeza.removeprefix("data:").removesuffix(";base64")
        return Response(base64.b64decode(b64), media_type=tipo)

    @app.websocket("/e/ws")
    async def tiempo_real(ws: WebSocket):
        c = aula.clase
        token = token_de(ws) or ws.query_params.get("t")
        d = identidad.dispositivo_por_token(aula.conn, c.grupo_id, token) if c else None
        await ws.accept()
        if not c or not d or d["estado"] not in ("activo", "pendiente") or aula.total_sockets() >= 300:
            await ws.close(code=4001)
            return
        await aula.telefono_entro(d["id"], ws)
        try:
            await ws.send_json({"tipo": "estado", "estado": aula.estado_estudiante(token)})
            while True:
                texto = await ws.receive_text()
                if len(texto) > 4096:
                    await ws.close(code=1009)
                    break
                try:
                    mensaje = json.loads(texto)
                except ValueError:
                    continue
                if mensaje.get("tipo") == "latido":
                    await ws.send_json({"tipo": "latido"})
                elif mensaje.get("tipo") == "estado":
                    await ws.send_json({"tipo": "estado", "estado": aula.estado_estudiante(token)})
        except WebSocketDisconnect:
            pass
        except RuntimeError:
            pass  # la clase se cerró mientras tanto
        finally:
            await aula.telefono_salio(d["id"], ws)

    if (WEB / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/")
    async def pagina():
        indice = WEB / "index.html"
        if indice.is_file():
            return FileResponse(indice, media_type="text/html; charset=utf-8")
        return HTMLResponse(SIN_PAGINA)

    @app.get("/favicon.ico")
    async def icono():
        return Response(status_code=204)

    return app
