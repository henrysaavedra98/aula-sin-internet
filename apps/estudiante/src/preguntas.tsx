import { useEffect, useState } from 'preact/hooks'
import type { Conexion, Pregunta, Valor } from './conexion'

// Cada opción con color, forma y letra: no depende solo del color (RF-3.3).
export const LETRAS = ['A', 'B', 'C', 'D', 'E', 'F']
export const FORMAS = ['▲', '◆', '●', '■', '★', '⬢']
export const NOMBRE_FORMA = ['triángulo', 'rombo', 'círculo', 'cuadrado', 'estrella', 'hexágono']

function Restan({ ms }: { ms: number }) {
  const [fin] = useState(() => Date.now() + ms)
  const [resto, setResto] = useState(ms)
  useEffect(() => {
    const t = window.setInterval(() => setResto(Math.max(0, fin - Date.now())), 250)
    return () => window.clearInterval(t)
  }, [fin])
  return (
    <span class="restan" aria-live="off">
      {Math.ceil(resto / 1000)} s
    </span>
  )
}

function textoValor(p: Pregunta, v: Valor | null | undefined): string {
  if (v == null) return ''
  if (typeof v === 'string') return `«${v}»`
  return v.map((i) => (p.tipo === 'verdadero_falso' ? p.opciones[i] : LETRAS[i])).join(', ')
}

export function PreguntaEnVivo({ p, conexion }: { p: Pregunta; conexion: Conexion }) {
  const [elegidas, setElegidas] = useState<number[]>([])
  const [texto, setTexto] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const pendiente = conexion.pendiente(p.id)

  useEffect(() => {
    setElegidas([])
    setTexto('')
    setError(null)
  }, [p.id])

  const enviar = async (valor: Valor) => {
    setEnviando(true)
    setError(null)
    const e = await conexion.responder(p.id, valor)
    setEnviando(false)
    if (e) setError(e)
  }

  const cabeza = (
    <>
      <div class="pregunta-cabeza">
        <span class="etiqueta">{p.modo === 'juego' ? 'Pregunta' : 'Sondeo'}</span>
        {p.abierta && p.restan_ms != null && <Restan key={p.id} ms={p.restan_ms} />}
      </div>
      <h1 id="t-preg" class="enunciado">
        {p.enunciado}
      </h1>
      {p.imagen && <img class="imagen-pregunta" src={p.imagen} alt="Imagen de la pregunta" />}
    </>
  )

  // Ya respondió (o quedó guardada para reintentar) y todavía está abierta
  const mia = p.mia?.valor ?? pendiente
  if (p.abierta && mia != null) {
    return (
      <section class="hoja pregunta" aria-labelledby="t-preg">
        {cabeza}
        <p class="enviada" role="status">
          {p.mia ? 'Respuesta enviada' : 'Enviando… (se manda sola al volver la conexión)'}: {textoValor(p, mia)}
        </p>
        <p class="ayuda">Espere a que su docente cierre la pregunta.</p>
      </section>
    )
  }

  // Cerrada: resultado
  if (!p.abierta) {
    const r = p.mia
    let titulo = 'Pregunta cerrada'
    let clase = ''
    if (!r) titulo = p.modo === 'juego' ? 'Se acabó el tiempo' : 'Pregunta cerrada'
    else if (r.correcta === true) (titulo = '¡Correcta!'), (clase = 'bien')
    else if (r.correcta === false) (titulo = 'No era esa'), (clase = 'mal')
    else titulo = 'Respuesta recibida'
    return (
      <section class={`hoja pregunta resultado ${clase}`} aria-labelledby="t-res">
        <h1 id="t-res">{titulo}</h1>
        <p class="enunciado-chico">{p.enunciado}</p>
        {r && <p>Usted respondió: {textoValor(p, r.valor)}</p>}
        {p.correctas && r?.correcta !== true && (
          <p>
            {p.tipo === 'corta' ? 'Respuesta aceptada' : 'Correcta'}:{' '}
            {p.tipo === 'corta'
              ? `«${p.correctas[0]}»`
              : (p.correctas as number[]).map((i) => (p.tipo === 'verdadero_falso' ? p.opciones[i] : `${LETRAS[i]} · ${p.opciones[i]}`)).join(', ')}
          </p>
        )}
        {p.juego && (
          <p class="puntaje">
            {r?.puntos ? `+${r.puntos} puntos · ` : ''}
            {p.juego.puntos} en total{p.juego.posicion ? ` · puesto ${p.juego.posicion}` : ''}
          </p>
        )}
      </section>
    )
  }

  // Abierta, sin responder
  return (
    <section class="hoja pregunta" aria-labelledby="t-preg">
      {cabeza}
      {error && (
        <p class="aviso" role="alert">
          {error}
        </p>
      )}
      {p.tipo === 'corta' ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (texto.trim()) void enviar(texto)
          }}
        >
          <label class="campo-texto">
            <span>Su respuesta</span>
            <input value={texto} maxLength={120} autocomplete="off" enterKeyHint="send"
              onInput={(e) => setTexto((e.target as HTMLInputElement).value)} />
          </label>
          <button class="principal" type="submit" disabled={!texto.trim() || enviando}>
            Enviar
          </button>
        </form>
      ) : (
        <>
          {p.varias && <p class="ayuda">Puede haber más de una correcta: elija todas y toque «Enviar».</p>}
          <div class={`opciones-grandes n${p.opciones.length}`} role={p.varias ? 'group' : undefined}
            aria-label="Opciones">
            {p.opciones.map((o, i) => {
              const marcada = elegidas.includes(i)
              const forma = p.tipo === 'verdadero_falso' ? (i === 0 ? '✓' : '✗') : FORMAS[i]
              return (
                <button key={i} class={`opcion-grande c${i} ${marcada ? 'marcada' : ''}`} disabled={enviando}
                  aria-pressed={p.varias ? marcada : undefined}
                  aria-label={p.tipo === 'verdadero_falso' ? o : `${LETRAS[i]}, ${NOMBRE_FORMA[i]}: ${o}`}
                  onClick={() => {
                    if (p.varias) setElegidas(marcada ? elegidas.filter((x) => x !== i) : [...elegidas, i])
                    else void enviar([i])
                  }}>
                  <span class="forma" aria-hidden="true">{forma}</span>
                  {p.tipo !== 'verdadero_falso' && <span class="letra" aria-hidden="true">{LETRAS[i]}</span>}
                  <span class="texto-opcion">{o}</span>
                </button>
              )
            })}
          </div>
          {p.varias && (
            <button class="principal" disabled={!elegidas.length || enviando} onClick={() => void enviar(elegidas)}>
              Enviar
            </button>
          )}
        </>
      )}
    </section>
  )
}

/** «No entendí» y «Preguntar»: siempre a mano, al pie de la página (RF-3.7, RF-3.8). */
export function BarraAnonima({ conexion }: { conexion: Conexion }) {
  const [hasta, setHasta] = useState(0)
  const [ahora, setAhora] = useState(Date.now())
  const [aviso, setAviso] = useState<string | null>(null)
  const [preguntando, setPreguntando] = useState(false)
  const [texto, setTexto] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (hasta <= ahora) return
    const t = window.setTimeout(() => setAhora(Date.now()), 1000)
    return () => window.clearTimeout(t)
  }, [hasta, ahora])
  useEffect(() => {
    if (!aviso) return
    const t = window.setTimeout(() => setAviso(null), 4000)
    return () => window.clearTimeout(t)
  }, [aviso])

  const noEntendi = async () => {
    const r = await conexion.noEntendi()
    if (r.error) setAviso(r.error)
    else {
      setHasta(Date.now() + (r.espera ?? 120) * 1000)
      setAhora(Date.now())
      setAviso('Listo. Su docente lo ve sin saber quién fue.')
    }
  }
  const enviar = async (e: Event) => {
    e.preventDefault()
    const err = await conexion.preguntar(texto)
    if (err) setError(err)
    else {
      setPreguntando(false)
      setTexto('')
      setError(null)
      setAviso('Pregunta enviada sin su nombre.')
    }
  }
  const espera = Math.ceil((hasta - ahora) / 1000)

  return (
    <>
      {preguntando && (
        <section class="hoja hoja-preguntar" aria-labelledby="t-anon">
          <h2 id="t-anon">Preguntar sin su nombre</h2>
          <form onSubmit={enviar}>
            <label class="campo-texto">
              <span>Su pregunta</span>
              <textarea value={texto} maxLength={280} rows={3}
                onInput={(e) => setTexto((e.target as HTMLTextAreaElement).value)} />
            </label>
            <p class="ayuda">{280 - texto.length} caracteres. La app no guarda quién la mandó.</p>
            {error && (
              <p class="aviso" role="alert">
                {error}
              </p>
            )}
            <div class="botones">
              <button class="principal" type="submit" disabled={!texto.trim()}>
                Enviar pregunta
              </button>
              <button class="secundario" type="button" onClick={() => (setPreguntando(false), setError(null))}>
                Cancelar
              </button>
            </div>
          </form>
        </section>
      )}
      <div class="espacio-barra" aria-hidden="true" />
      <nav class="barra-anonima" aria-label="Sin su nombre">
        {aviso && (
          <p class="aviso-barra" role="status">
            {aviso}
          </p>
        )}
        <div class="botones-barra">
          <button class="no-entendi" onClick={noEntendi} disabled={espera > 0}>
            {espera > 0 ? `No entendí (otra vez en ${espera} s)` : 'No entendí'}
          </button>
          <button class="preguntar" onClick={() => setPreguntando(true)} disabled={preguntando}>
            Preguntar
          </button>
        </div>
      </nav>
    </>
  )
}
