// Conexión con la computadora del docente.
//
// El motor manda: el teléfono pide el estado y lo muestra. Tiempo real por WebSocket; si no funciona, consulta cada
// 3 segundos (con una variación al azar para que 60 teléfonos no pregunten al mismo tiempo). Al volver a la pestaña
// reconecta de inmediato. El token del teléfono va en una cookie; aquí se guarda una copia por si el navegador la
// pierde (R-9 y R-10 del SRS).

export type EstadoYo = { estado: 'nuevo' | 'activo' | 'pendiente' | 'expulsado'; nombre?: string }
export type Marca = { estado: 'presente' | 'tarde' | 'ausente' | 'justificado'; via: string; marcada_en: string }
export type Estado = {
  clase: { id: string; grupo_id: string; grupo: string; asignatura: string } | null
  yo?: EstadoYo
  lista?: { id: string; nombre: string }[]
  asistencia?: { abierta: boolean; marca: Marca | null }
  pregunta?: Pregunta | null
}
export type Valor = number[] | string
export type Pregunta = {
  id: string
  modo: 'juego' | 'sondeo'
  tipo: 'opcion' | 'verdadero_falso' | 'corta'
  enunciado: string
  imagen: string | null
  opciones: string[]
  varias: boolean
  abierta: boolean
  restan_ms: number | null
  mia: { valor: Valor; correcta?: boolean | null; puntos?: number } | null
  correctas?: (number | string)[] | null
  juego?: { puntos: number; posicion: number | null }
}

const PENDIENTE = 'aula-respuesta-pendiente'
type Pendiente = { lanzamiento_id: string; id: string; valor: Valor }

function nuevaId(): string {
  const a = new Uint8Array(12)
  crypto.getRandomValues(a)
  return Array.from(a, (b) => b.toString(16).padStart(2, '0')).join('')
}
export type Red = 'conectado' | 'reconectando' | 'sin-red'

const CLAVE = 'aula-tokens'

function tokens(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(CLAVE) || '{}')
  } catch {
    return {}
  }
}

export function guardarToken(grupoId: string, token: string) {
  try {
    localStorage.setItem(CLAVE, JSON.stringify({ ...tokens(), [grupoId]: token }))
  } catch {
    /* sin espacio o navegación privada: queda la cookie */
  }
}

function tokenDe(grupoId?: string): string | undefined {
  return grupoId ? tokens()[grupoId] : undefined
}

export class Conexion {
  private ws: WebSocket | null = null
  private consulta = 0
  private latido = 0
  private reintento = 0
  private grupoId?: string
  private cerrada = false
  private enviando = false

  constructor(
    private alEstado: (e: Estado) => void,
    private alRed: (r: Red) => void,
  ) {
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && !this.cerrada) this.revisar(true)
    })
    window.addEventListener('online', () => this.revisar(true))
  }

  /** Pide el estado por HTTP y, si el teléfono ya es de alguien, abre el WebSocket. */
  async revisar(reconectar = false): Promise<void> {
    try {
      const cabeceras: Record<string, string> = {}
      const t = tokenDe(this.grupoId)
      if (t) cabeceras['X-Aula-Token'] = t
      const r = await fetch('/e/estado', { headers: cabeceras, credentials: 'same-origin' })
      if (!r.ok) throw new Error(String(r.status))
      this.recibir(await r.json())
      if (!this.ws || this.ws.readyState !== 1) this.alRed('conectado')
      if (reconectar || !this.ws) this.abrirWs()
    } catch {
      this.alRed(this.grupoId ? 'reconectando' : 'sin-red')
      this.programarConsulta()
    }
  }

  async elegir(estudianteId: string): Promise<string | null> {
    try {
      const r = await fetch('/e/elegir', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ estudiante_id: estudianteId }),
      })
      const datos = await r.json()
      if (!r.ok) return datos.detail || 'No se pudo guardar. Intente otra vez.'
      if (datos.clase && datos.token) guardarToken(datos.clase.grupo_id, datos.token)
      this.recibir(datos)
      this.abrirWs()
      return null
    } catch {
      return 'No hay conexión con la computadora del docente. Intente otra vez.'
    }
  }

  private async post(ruta: string, cuerpo: object): Promise<{ ok: boolean; datos: any }> {
    const cabeceras: Record<string, string> = { 'Content-Type': 'application/json' }
    const t = tokenDe(this.grupoId)
    if (t) cabeceras['X-Aula-Token'] = t
    const r = await fetch(ruta, { method: 'POST', headers: cabeceras, credentials: 'same-origin', body: JSON.stringify(cuerpo) })
    return { ok: r.ok, datos: await r.json() }
  }

  /** Manda una respuesta. Si no hay red, queda guardada y se reintenta con la misma id (no se duplica).
   *  Devuelve el motivo si el motor no la aceptó; null si se aceptó o quedó para reintentar. */
  async responder(lanzamientoId: string, valor: Valor): Promise<string | null> {
    const p: Pendiente = { lanzamiento_id: lanzamientoId, id: nuevaId(), valor }
    try {
      localStorage.setItem(PENDIENTE, JSON.stringify(p))
    } catch {
      /* sin espacio: se intenta igual */
    }
    return this.enviarPendiente(p)
  }

  private async enviarPendiente(p: Pendiente): Promise<string | null> {
    this.enviando = true
    try {
      const { ok, datos } = await this.post('/e/responder', p)
      this.olvidarPendiente()
      if (!ok) return datos.detail || 'No se pudo enviar. Intente otra vez.'
      this.recibir(datos)
      return null
    } catch {
      this.alRed('reconectando')
      return null // queda guardada: se manda al volver la red
    } finally {
      this.enviando = false
    }
  }

  private olvidarPendiente() {
    try {
      localStorage.removeItem(PENDIENTE)
    } catch {
      /* nada */
    }
  }

  /** La respuesta guardada que todavía no llegó, si es de esta pregunta. */
  pendiente(lanzamientoId: string): Valor | null {
    try {
      const p = JSON.parse(localStorage.getItem(PENDIENTE) || 'null') as Pendiente | null
      return p && p.lanzamiento_id === lanzamientoId ? p.valor : null
    } catch {
      return null
    }
  }

  private reintentarPendiente(e: Estado) {
    let p: Pendiente | null = null
    try {
      p = JSON.parse(localStorage.getItem(PENDIENTE) || 'null')
    } catch {
      return
    }
    if (!p || this.enviando) return
    if (e.pregunta && e.pregunta.id === p.lanzamiento_id && e.pregunta.mia) {
      this.olvidarPendiente() // ya había llegado
      return
    }
    // Con la misma id: el motor no la duplica, y si la pregunta ya se cerró, avisa y se olvida.
    void this.enviarPendiente(p)
  }

  async noEntendi(): Promise<{ espera?: number; error?: string }> {
    try {
      const { ok, datos } = await this.post('/e/no-entendi', {})
      return ok ? { espera: datos.espera } : { error: datos.detail }
    } catch {
      return { error: 'No hay conexión con la computadora del docente.' }
    }
  }

  async preguntar(texto: string): Promise<string | null> {
    try {
      const { ok, datos } = await this.post('/e/preguntar', { texto })
      return ok ? null : datos.detail || 'No se pudo enviar.'
    } catch {
      return 'No hay conexión con la computadora del docente. Intente otra vez.'
    }
  }

  /** Manda el código de asistencia. Devuelve el motivo si no se aceptó. */
  async marcar(codigo: string, qr = false): Promise<string | null> {
    try {
      const cabeceras: Record<string, string> = { 'Content-Type': 'application/json' }
      const t = tokenDe(this.grupoId)
      if (t) cabeceras['X-Aula-Token'] = t
      const r = await fetch('/e/asistencia', {
        method: 'POST',
        headers: cabeceras,
        credentials: 'same-origin',
        body: JSON.stringify({ codigo, qr }),
      })
      const datos = await r.json()
      if (!r.ok) return datos.detail || 'No se pudo marcar. Intente otra vez.'
      this.recibir(datos)
      return null
    } catch {
      return 'No hay conexión con la computadora del docente. Intente otra vez.'
    }
  }

  private recibir(e: Estado) {
    if (e.clase) this.grupoId = e.clase.grupo_id
    this.cerrada = !e.clase
    this.alEstado(e)
    if (e.clase) this.reintentarPendiente(e)
    if (this.cerrada) this.parar()
  }

  private abrirWs() {
    if (this.cerrada) return
    if (this.ws && this.ws.readyState <= 1) return
    const t = tokenDe(this.grupoId)
    let ws: WebSocket
    try {
      ws = new WebSocket(`ws://${location.host}/e/ws${t ? `?t=${encodeURIComponent(t)}` : ''}`)
    } catch {
      this.programarConsulta()
      return
    }
    this.ws = ws
    ws.onopen = () => {
      this.reintento = 0
      this.alRed('conectado')
      window.clearTimeout(this.consulta)
      window.clearInterval(this.latido)
      this.latido = window.setInterval(() => this.enviar({ tipo: 'latido' }), 20000)
    }
    ws.onmessage = (m) => {
      let datos: { tipo: string; estado?: Estado }
      try {
        datos = JSON.parse(m.data)
      } catch {
        return
      }
      if (datos.tipo === 'estado' && datos.estado) this.recibir(datos.estado)
      else if (datos.tipo === 'revisar') void this.revisar()
      else if (datos.tipo === 'cerrada') this.recibir({ clase: null })
    }
    ws.onclose = (ev) => {
      window.clearInterval(this.latido)
      this.ws = null
      if (this.cerrada) return
      // 4001: el teléfono todavía no tiene nombre (o no hay clase); 4003: expulsado. Se sigue consultando.
      if (ev.code !== 4001 && ev.code !== 4003) this.alRed('reconectando')
      this.programarConsulta()
    }
  }

  private enviar(datos: object) {
    if (this.ws && this.ws.readyState === 1) this.ws.send(JSON.stringify(datos))
  }

  private programarConsulta() {
    window.clearTimeout(this.consulta)
    if (this.cerrada) return
    this.reintento = Math.min(this.reintento + 1, 5)
    const espera = 2000 + this.reintento * 200 + Math.random() * 1500
    this.consulta = window.setTimeout(() => void this.revisar(true), espera)
  }

  private parar() {
    window.clearTimeout(this.consulta)
    window.clearInterval(this.latido)
    if (this.ws) {
      this.ws.onclose = null
      this.ws.close()
      this.ws = null
    }
  }
}
