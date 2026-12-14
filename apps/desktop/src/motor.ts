// Cliente del motor (servidor del docente en 127.0.0.1) y los tipos de lo que devuelve.
// Si cambia una respuesta en `motor/aula_motor/api_docente.py`, se cambia aquí.

import { useEffect, useState } from 'react'
import { enTauri } from './escritorio'

export type Grupo = { id: string; nombre: string; asignatura: string; institucion: string; estudiantes: number }
export type Estudiante = { id: string; carne: string | null; nombre: string; orden: number; retirado: number }
export type Dispositivo = {
  id: string
  estudiante_id: string | null
  estudiante_nombre: string | null
  estado: 'activo' | 'pendiente' | 'liberado' | 'expulsado'
  descripcion: string
  visto_en: string
  conectado?: boolean
}
export type GrupoCompleto = Grupo & { lista: Estudiante[]; dispositivos: Dispositivo[] }
export type Red = { interfaz: string; ip: string; tipo: 'punto_de_acceso' | 'wifi' | 'cable'; descripcion: string }
export type PuntoDeAcceso = {
  puede: boolean
  motivo?: string
  interfaz?: string
  desconecta?: string | null
  ssid: string
  clave: string
}
export type FilaImportada = { carne: string | null; nombre: string; estado: 'nuevo' | 'repetido' | 'ya_esta' }
export type VistaPrevia = {
  columnas: Record<string, string>
  estudiantes: FilaImportada[]
  avisos: string[]
  nuevos: number
}
export type Respaldo = { nombre: string; ruta: string; bytes: number; creado: string; antes_de_restaurar: boolean }
export type PuntoDiagnostico = { nivel: 'importante' | 'revisar'; titulo: string; texto: string }
export type Clase =
  | { abierta: false }
  | {
      abierta: true
      id: string
      grupo: Grupo
      ip: string
      puerto: number
      url: string
      qr: string
      abierta_en: string
      wifi: { ssid: string; clave: string; qr: string } | null
      aviso_red: string | null
      llegaron: number
      conectados: number
      pendientes: number
      dispositivos: Dispositivo[]
      asistencia: AsistenciaClase | null
      en_vivo: EnVivo
    }

export type TipoPregunta = 'opcion' | 'verdadero_falso' | 'corta'
export type DatosPregunta = {
  tipo: TipoPregunta
  enunciado: string
  imagen: string | null
  opciones: string[]
  correctas: (number | string)[]
  segundos: number | null
  puntos: number
}
export type Pregunta = DatosPregunta & { id: string; banco_id: string; orden: number }
export type Banco = {
  id: string
  titulo: string
  grupo_id: string | null
  grupo_nombre?: string | null
  preguntas: number
  actualizado_en: string
}
export type BancoCompleto = Omit<Banco, 'preguntas'> & { preguntas: Pregunta[] }
export type Distribucion = {
  total: number
  opciones?: number[]
  textos?: { texto: string; cuantos: number; correcta: boolean | null }[]
  otras?: number
}
export type Lanzamiento = {
  id: string
  modo: 'juego' | 'sondeo'
  tipo: TipoPregunta
  enunciado: string
  imagen: string | null
  opciones: string[]
  correctas: (number | string)[]
  segundos: number | null
  abierta: boolean
  restan_ms: number | null
  respondieron: number
  esperados: number
  distribucion: Distribucion
}
export type Puesto = { estudiante_id: string; nombre: string; puntos: number; aciertos: number; posicion: number }
export type Anonima = { id: string; texto: string; recibida_en: string; estado: 'nueva' | 'respondida' | 'oculta' }
export type EnVivo = {
  pantalla: 'entrada' | 'asistencia' | 'pregunta' | 'tabla' | 'anonima'
  no_entendi: number
  anonimas: Anonima[]
  proyectada: string | null
  partida: { id: string; titulo: string; hechas: number; total: number; hay_siguiente: boolean; terminada: boolean } | null
  lanzamiento: Lanzamiento | null
  tabla: Puesto[] | null
}
export type Actividad = {
  tipo: 'juego' | 'sondeo'
  id: string
  titulo: string
  momento: string
  fecha: string
  preguntas: number
  participantes: number
}
export type ResultadosPartida = {
  partida: { id: string; titulo: string; fecha: string }
  preguntas: { id: string; enunciado: string; tipo: TipoPregunta; respuestas: number; aciertos: number }[]
  estudiantes: {
    id: string
    nombre: string
    carne: string | null
    respuestas: ({ correcta: boolean | null; puntos: number } | null)[]
    aciertos: number
    puntos: number
  }[]
}
export const LETRAS = ['A', 'B', 'C', 'D', 'E', 'F']
export const FORMAS = ['▲', '◆', '●', '■', '★', '⬢']

export type EstadoAsistencia = 'presente' | 'tarde' | 'ausente' | 'justificado'
export type FilaAsistencia = {
  estudiante_id: string
  nombre: string
  carne: string | null
  estado: EstadoAsistencia | null
  via: 'codigo' | 'qr' | 'docente' | null
  marcada_en: string | null
}
export type AsistenciaClase = {
  abierta: boolean
  desde: string
  hasta: string | null
  tarde_desde: string | null
  resumen: Record<EstadoAsistencia, number> & { sin_marca: number; en_clase: number }
  lista: FilaAsistencia[]
  codigo?: string
  qr?: string
  cambia_en?: number
  segundos?: number
}
export type HistorialAsistencia = {
  grupo: Grupo
  clases: { id: string; fecha: string; abierta_en: string; titulo: string }[]
  estudiantes: {
    id: string
    nombre: string
    carne: string | null
    retirado: number
    marcas: (EstadoAsistencia | null)[]
    totales: Record<EstadoAsistencia, number>
  }[]
}
export const NOMBRE_ESTADO: Record<EstadoAsistencia, string> = {
  presente: 'Presente',
  tarde: 'Tarde',
  ausente: 'Ausente',
  justificado: 'Justificado',
}

type Motor = { port: number; token: string; version?: string; data_dir?: string }

let motor: Promise<Motor> | null = null

/** Puerto y token del motor: en la app, los da Tauri; en el navegador de desarrollo, la dirección (?port=&token=). */
function conseguirMotor(): Promise<Motor> {
  if (!motor) {
    motor = (async () => {
      if (enTauri()) {
        const { invoke } = await import('@tauri-apps/api/core')
        return invoke<Motor>('motor_info')
      }
      const q = new URLSearchParams(location.search)
      const port = Number(q.get('port'))
      const token = q.get('token') || ''
      if (!port || !token) throw new Error('Abra la página con ?port=…&token=… del motor de prueba.')
      return { port, token }
    })()
  }
  return motor
}

export class ErrorMotor extends Error {}

export async function api<T>(ruta: string, metodo = 'GET', cuerpo?: unknown): Promise<T> {
  const m = await conseguirMotor()
  let r: Response
  try {
    r = await fetch(`http://127.0.0.1:${m.port}${ruta}`, {
      method: metodo,
      headers: { 'X-Aula-Token': m.token, ...(cuerpo !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined,
    })
  } catch {
    throw new ErrorMotor('No hay comunicación con el motor de la app. Cierre la app y vuelva a abrirla.')
  }
  if (!r.ok) {
    let detalle = ''
    try {
      const d = await r.json()
      detalle = typeof d.detail === 'string' ? d.detail : ''
    } catch {
      /* sin cuerpo */
    }
    throw new ErrorMotor(detalle || `El motor respondió con un error (${r.status}).`)
  }
  return r.json() as Promise<T>
}

/** Estado de la clase en vivo, por WebSocket, con reconexión. */
export function useClase(): Clase | null {
  const [clase, setClase] = useState<Clase | null>(null)
  useEffect(() => {
    let ws: WebSocket | null = null
    let vivo = true
    let reintento = 0
    let latido = 0
    const conectar = async () => {
      const m = await conseguirMotor()
      if (!vivo) return
      ws = new WebSocket(`ws://127.0.0.1:${m.port}/eventos?token=${encodeURIComponent(m.token)}`)
      ws.onopen = () => {
        reintento = 0
        latido = window.setInterval(() => ws?.readyState === 1 && ws.send('latido'), 25000)
      }
      ws.onmessage = (ev) => {
        const datos = JSON.parse(ev.data)
        if (datos.tipo === 'clase') setClase(datos.clase)
      }
      ws.onclose = () => {
        window.clearInterval(latido)
        if (vivo) window.setTimeout(conectar, Math.min(500 * 2 ** reintento++, 5000))
      }
    }
    void conectar().catch(() => undefined)
    return () => {
      vivo = false
      window.clearInterval(latido)
      ws?.close()
    }
  }, [])
  return clase
}

/** Lee un archivo elegido por el docente y lo devuelve en base64 (así viaja al motor). */
export function leerArchivo(archivo: File): Promise<string> {
  return new Promise((resolver, fallar) => {
    const lector = new FileReader()
    lector.onload = () => resolver(String(lector.result).split(',', 2)[1] ?? '')
    lector.onerror = () => fallar(new ErrorMotor('No se pudo leer el archivo.'))
    lector.readAsDataURL(archivo)
  })
}

export type FormatoExportar = 'xlsx' | 'csv' | 'aula' | 'banco'
const EXPORTAR: Record<FormatoExportar, { extension: string; filtro: string }> = {
  xlsx: { extension: 'xlsx', filtro: 'Libro de Excel' },
  csv: { extension: 'csv', filtro: 'CSV' },
  aula: { extension: 'aula.json', filtro: 'Archivo para Asistente Docente' },
  banco: { extension: 'banco.json', filtro: 'Banco de preguntas' },
}

/** Guarda un archivo que arma el motor. `base` es la ruta del motor sin el final: `${base}/nombre-de-archivo` sugiere
 *  el nombre y `${base}/exportar` lo hace. En la app pregunta dónde guardar con el diálogo del sistema; en el
 *  navegador de desarrollo, lo descarga. Devuelve dónde quedó, o null si el docente canceló. */
export async function exportar(base: string, formato: FormatoExportar): Promise<string | null> {
  const { extension, filtro } = EXPORTAR[formato]
  const { nombre } = await api<{ nombre: string }>(`${base}/nombre-de-archivo`)
  const archivo = `${nombre}.${extension}`
  const cuerpo = { formato: formato === 'banco' ? 'json' : formato }
  if (enTauri()) {
    const { save } = await import('@tauri-apps/plugin-dialog')
    let ruta = await save({ defaultPath: archivo, filters: [{ name: filtro, extensions: [extension.split('.').pop()!] }] })
    if (!ruta) return null
    if (!ruta.toLowerCase().endsWith(`.${extension}`)) ruta = ruta.replace(/\.(aula\.json|banco\.json|json|xlsx|csv)$/i, '') + `.${extension}`
    const r = await api<{ ruta: string }>(`${base}/exportar`, 'POST', { ...cuerpo, ruta })
    return r.ruta
  }
  const m = await conseguirMotor()
  const r = await fetch(`http://127.0.0.1:${m.port}${base}/exportar`, {
    method: 'POST',
    headers: { 'X-Aula-Token': m.token, 'Content-Type': 'application/json' },
    body: JSON.stringify(cuerpo),
  })
  if (!r.ok) throw new ErrorMotor('No se pudo exportar.')
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = archivo
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return archivo
}

export function exportarAsistencia(grupoId: string, formato: FormatoExportar): Promise<string | null> {
  return exportar(`/grupos/${grupoId}/asistencia`, formato)
}

/** Reduce una imagen para no cargar la Wi-Fi (RF-3.2): lado mayor de 800 px, JPEG. */
export function reducirImagen(archivo: File, lado = 800): Promise<string> {
  return new Promise((ok, mal) => {
    const url = URL.createObjectURL(archivo)
    const img = new Image()
    img.onload = () => {
      const escala = Math.min(1, lado / Math.max(img.width, img.height))
      const c = document.createElement('canvas')
      c.width = Math.round(img.width * escala)
      c.height = Math.round(img.height * escala)
      const ctx = c.getContext('2d')!
      ctx.fillStyle = '#fff'
      ctx.fillRect(0, 0, c.width, c.height)
      ctx.drawImage(img, 0, 0, c.width, c.height)
      URL.revokeObjectURL(url)
      let calidad = 0.8
      let datos = c.toDataURL('image/jpeg', calidad)
      while (datos.length > 280_000 && calidad > 0.35) {
        calidad -= 0.15
        datos = c.toDataURL('image/jpeg', calidad)
      }
      ok(datos)
    }
    img.onerror = () => (URL.revokeObjectURL(url), mal(new Error('No se pudo abrir la imagen.')))
    img.src = url
  })
}
