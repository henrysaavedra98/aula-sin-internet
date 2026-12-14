import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  api,
  exportar,
  FORMAS,
  leerArchivo,
  LETRAS,
  reducirImagen,
  type Banco,
  type BancoCompleto,
  type DatosPregunta,
  type Grupo,
  type Pregunta,
  type TipoPregunta,
} from './motor'
import { Aviso, Confirmar, Dialogo } from './Dialogo'
import { Botones } from './Botones'

const NOMBRE_TIPO: Record<TipoPregunta, string> = {
  opcion: 'Opción múltiple',
  verdadero_falso: 'Verdadero o falso',
  corta: 'Respuesta corta',
}

/** Biblioteca de bancos de preguntas (RF-3.1, RF-3.10). */
export function Bancos({ grupos }: { grupos: Grupo[] }) {
  const [bancos, setBancos] = useState<Banco[] | null>(null)
  const [abierto, setAbierto] = useState<string | null>(null)
  const [nuevo, setNuevo] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const archivo = useRef<HTMLInputElement>(null)

  const cargar = useCallback(() => {
    api<Banco[]>('/bancos').then(setBancos).catch((e) => setError(e.message))
  }, [])
  useEffect(cargar, [cargar])

  if (abierto) return <EditorBanco id={abierto} grupos={grupos} alVolver={() => (setAbierto(null), cargar())} />

  const importar = async (f: File) => {
    setError(null)
    setHecho(null)
    try {
      const b = await api<BancoCompleto>('/bancos/importar', 'POST', { contenido: await leerArchivo(f) })
      setHecho(`Se importó «${b.titulo}» con ${b.preguntas.length} preguntas.`)
      cargar()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <section className="hoja" aria-labelledby="t-bancos">
      <header className="cabeza">
        <div>
          <h1 id="t-bancos">Preguntas</h1>
          <p className="ayuda">Bancos de preguntas para jugar o hacer sondeos en clase. Un banco puede ser de un grupo o de
            todos.</p>
        </div>
      </header>
      <div className="barra-herramientas">
        <button className="boton principal" onClick={() => setNuevo(true)}>Nuevo banco</button>
        <button className="boton" onClick={() => archivo.current?.click()}>Importar un banco</button>
        <input ref={archivo} type="file" accept=".json,application/json" hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void importar(f)
          }} />
      </div>
      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>{hecho}</Aviso>}
      {bancos?.length === 0 && <p className="ayuda">Todavía no hay bancos. Cree uno o importe el de un colega.</p>}
      <ul className="lista-simple">
        {bancos?.map((b) => (
          <li key={b.id}>
            <span>
              <strong>{b.titulo}</strong>
              <span className="ayuda"> · {b.preguntas} {b.preguntas === 1 ? 'pregunta' : 'preguntas'} ·{' '}
                {b.grupo_nombre ?? 'todos los grupos'}</span>
            </span>
            <button className="boton chico" onClick={() => setAbierto(b.id)} aria-label={`Abrir ${b.titulo}`}>Abrir</button>
          </li>
        ))}
      </ul>
      {nuevo && (
        <DatosDelBanco grupos={grupos} alCerrar={() => setNuevo(false)}
          alGuardar={async (d) => {
            const b = await api<Banco>('/bancos', 'POST', d)
            setNuevo(false)
            setAbierto(b.id)
          }} />
      )}
    </section>
  )
}

function DatosDelBanco({ grupos, inicial, alGuardar, alCerrar }: {
  grupos: Grupo[]
  inicial?: { titulo: string; grupo_id: string | null }
  alGuardar: (d: { titulo: string; grupo_id: string | null }) => Promise<void>
  alCerrar: () => void
}) {
  const [titulo, setTitulo] = useState(inicial?.titulo ?? '')
  const [grupo, setGrupo] = useState(inicial?.grupo_id ?? '')
  const [error, setError] = useState<string | null>(null)
  return (
    <Dialogo titulo={inicial ? 'Datos del banco' : 'Nuevo banco de preguntas'} alCerrar={alCerrar}>
      <form onSubmit={async (e) => {
        e.preventDefault()
        try {
          await alGuardar({ titulo, grupo_id: grupo || null })
        } catch (err) {
          setError((err as Error).message)
        }
      }}>
        {error && <Aviso error>{error}</Aviso>}
        <label className="campo"><span>Título</span>
          <input value={titulo} onChange={(e) => setTitulo(e.target.value)} required maxLength={120} data-foco
            placeholder="Por ejemplo: Repaso de la unidad 2" /></label>
        <label className="campo"><span>Para</span>
          <select value={grupo} onChange={(e) => setGrupo(e.target.value)}>
            <option value="">Todos los grupos</option>
            {grupos.map((g) => <option key={g.id} value={g.id}>{g.nombre}</option>)}
          </select></label>
        <Botones>
          <button type="button" className="boton" onClick={alCerrar}>Cancelar</button>
          <button type="submit" className="boton principal" disabled={!titulo.trim()}>Guardar</button>
        </Botones>
      </form>
    </Dialogo>
  )
}

function EditorBanco({ id, grupos, alVolver }: { id: string; grupos: Grupo[]; alVolver: () => void }) {
  const [banco, setBanco] = useState<BancoCompleto | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const [editando, setEditando] = useState<Pregunta | 'nueva' | null>(null)
  const [datos, setDatos] = useState(false)
  const [borrar, setBorrar] = useState<Pregunta | 'banco' | null>(null)

  const cargar = useCallback(() => {
    api<BancoCompleto>(`/bancos/${id}`).then(setBanco).catch((e) => setError(e.message))
  }, [id])
  useEffect(cargar, [cargar])

  if (!banco) return error ? <Aviso error>{error}</Aviso> : null

  const mover = async (i: number, paso: -1 | 1) => {
    const ids = banco.preguntas.map((p) => p.id)
    const j = i + paso
    if (j < 0 || j >= ids.length) return
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
    await api(`/bancos/${id}/orden`, 'PUT', { ids })
    cargar()
  }
  const exportarBanco = async () => {
    setError(null)
    try {
      const donde = await exportar(`/bancos/${id}`, 'banco')
      if (donde) setHecho(`Guardado: ${donde}. Puede compartirlo con colegas.`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const grupo = grupos.find((g) => g.id === banco.grupo_id)

  return (
    <section className="hoja" aria-labelledby="t-banco">
      <button className="boton enlace" onClick={alVolver}>← Todos los bancos</button>
      <header className="cabeza">
        <div>
          <h1 id="t-banco">{banco.titulo}</h1>
          <p className="ayuda">{grupo ? grupo.nombre : 'Todos los grupos'} · {banco.preguntas.length}{' '}
            {banco.preguntas.length === 1 ? 'pregunta' : 'preguntas'}</p>
        </div>
      </header>
      <div className="barra-herramientas">
        <button className="boton principal" onClick={() => setEditando('nueva')}>Agregar pregunta</button>
        <button className="boton" onClick={() => setDatos(true)}>Cambiar título o grupo</button>
        <button className="boton" onClick={exportarBanco} disabled={!banco.preguntas.length}>Exportar para compartir</button>
        <button className="boton peligro" onClick={() => setBorrar('banco')}>Borrar el banco</button>
      </div>
      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>{hecho}</Aviso>}
      {banco.preguntas.length === 0 && <p className="ayuda">Este banco no tiene preguntas. Toque «Agregar pregunta».</p>}
      <ol className="lista-preguntas">
        {banco.preguntas.map((p, i) => (
          <li key={p.id}>
            <span className="num-pregunta">{i + 1}.</span>
            <div>
              <strong>{p.enunciado}</strong>
              <span className="ayuda bloque">
                {NOMBRE_TIPO[p.tipo]} · {p.segundos ?? 20} s · correcta: {textoCorrectas(p)}
                {p.imagen ? ' · con imagen' : ''}
              </span>
            </div>
            <div className="botones-fila derecha">
              <button className="boton chico icono" onClick={() => mover(i, -1)} disabled={i === 0}
                aria-label={`Subir la pregunta ${i + 1}`} title="Subir">↑</button>
              <button className="boton chico icono" onClick={() => mover(i, 1)} disabled={i === banco.preguntas.length - 1}
                aria-label={`Bajar la pregunta ${i + 1}`} title="Bajar">↓</button>
              <button className="boton chico" onClick={() => setEditando(p)} aria-label={`Editar la pregunta ${i + 1}`}>Editar</button>
              <button className="boton chico peligro" onClick={() => setBorrar(p)} aria-label={`Borrar la pregunta ${i + 1}`}>Borrar</button>
            </div>
          </li>
        ))}
      </ol>
      {editando && (
        <EditorPregunta inicial={editando === 'nueva' ? undefined : editando} alCerrar={() => setEditando(null)}
          alGuardar={async (d) => {
            if (editando === 'nueva') await api(`/bancos/${id}/preguntas`, 'POST', d)
            else await api(`/preguntas/${editando.id}`, 'PUT', d)
            setEditando(null)
            cargar()
          }} />
      )}
      {datos && (
        <DatosDelBanco grupos={grupos} inicial={banco} alCerrar={() => setDatos(false)}
          alGuardar={async (d) => {
            await api(`/bancos/${id}`, 'PUT', d)
            setDatos(false)
            cargar()
          }} />
      )}
      {borrar && (
        <Confirmar peligro accion="Borrar" alCerrar={() => setBorrar(null)}
          titulo={borrar === 'banco' ? `¿Borrar el banco «${banco.titulo}»?` : '¿Borrar esta pregunta?'}
          texto={<p>{borrar === 'banco'
            ? 'El banco deja de aparecer. Los resultados de los juegos que ya se hicieron con él se conservan.'
            : 'Los resultados de las clases en que ya se usó se conservan.'}</p>}
          alAceptar={async () => {
            if (borrar === 'banco') {
              await api(`/bancos/${id}`, 'DELETE')
              alVolver()
            } else {
              await api(`/preguntas/${borrar.id}`, 'DELETE')
              setBorrar(null)
              cargar()
            }
          }} />
      )}
    </section>
  )
}

function textoCorrectas(p: { tipo: TipoPregunta; opciones: string[]; correctas: (number | string)[] }): string {
  if (!p.correctas.length) return 'ninguna'
  if (p.tipo === 'corta') return p.correctas.map((c) => `«${c}»`).join(', ')
  if (p.tipo === 'verdadero_falso') return p.opciones[p.correctas[0] as number]
  return (p.correctas as number[]).map((i) => LETRAS[i]).join(', ')
}

/** Editor de una pregunta. `sinCorrecta`: para el sondeo rápido, donde puede no haber respuesta correcta. */
export function EditorPregunta({ inicial, alGuardar, alCerrar, sinCorrecta, titulo, accion }: {
  inicial?: DatosPregunta
  alGuardar: (d: DatosPregunta) => Promise<void>
  alCerrar: () => void
  sinCorrecta?: boolean
  titulo?: string
  accion?: string
}) {
  const [tipo, setTipo] = useState<TipoPregunta>(inicial?.tipo ?? 'opcion')
  const [enunciado, setEnunciado] = useState(inicial?.enunciado ?? '')
  const [imagen, setImagen] = useState<string | null>(inicial?.imagen ?? null)
  const [opciones, setOpciones] = useState<string[]>(
    inicial?.tipo === 'opcion' ? inicial.opciones : ['', '', '', ''])
  const [correctas, setCorrectas] = useState<number[]>(
    inicial && inicial.tipo !== 'corta' ? (inicial.correctas as number[]) : [])
  const [aceptadas, setAceptadas] = useState(inicial?.tipo === 'corta' ? (inicial.correctas as string[]).join('\n') : '')
  const [segundos, setSegundos] = useState(inicial?.segundos ?? 20)
  const [error, setError] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)
  const archivo = useRef<HTMLInputElement>(null)

  const guardar = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setGuardando(true)
    const llenas = opciones.map((o) => o.trim())
    const datos: DatosPregunta = {
      tipo,
      enunciado,
      imagen,
      opciones: tipo === 'opcion' ? llenas.filter(Boolean) : [],
      correctas: tipo === 'corta'
        ? aceptadas.split('\n').map((a) => a.trim()).filter(Boolean)
        : tipo === 'opcion'
          // los índices cambian si se dejaron opciones vacías en medio
          ? correctas.filter((i) => llenas[i]).map((i) => llenas.slice(0, i).filter(Boolean).length)
          : correctas,
      segundos,
      puntos: inicial?.puntos ?? 1000,
    }
    try {
      await alGuardar(datos)
    } catch (err) {
      setError((err as Error).message)
      setGuardando(false)
    }
  }

  return (
    <Dialogo titulo={titulo ?? (inicial ? 'Editar pregunta' : 'Nueva pregunta')} ancho="ancho" alCerrar={alCerrar}>
      <form onSubmit={guardar}>
        {error && <Aviso error>{error}</Aviso>}
        <fieldset className="opciones fila">
          <legend>Tipo</legend>
          {(Object.keys(NOMBRE_TIPO) as TipoPregunta[]).map((t) => (
            <label key={t} className="opcion">
              <input type="radio" name="tipo" checked={tipo === t} onChange={() => (setTipo(t), setCorrectas([]))} />
              <span>{NOMBRE_TIPO[t]}</span>
            </label>
          ))}
        </fieldset>
        <label className="campo"><span>Pregunta</span>
          <textarea value={enunciado} onChange={(e) => setEnunciado(e.target.value)} rows={2} maxLength={500} required
            data-foco /></label>
        <div className="campo">
          <span>Imagen <span className="ayuda">(opcional; se achica para no cargar la Wi-Fi)</span></span>
          <div className="botones-fila">
            {imagen && <img src={imagen} alt="Imagen de la pregunta" className="miniatura" />}
            <button type="button" className="boton chico" onClick={() => archivo.current?.click()}>
              {imagen ? 'Cambiar imagen' : 'Agregar imagen'}
            </button>
            {imagen && <button type="button" className="boton chico" onClick={() => setImagen(null)}>Quitar imagen</button>}
            <input ref={archivo} type="file" accept="image/jpeg,image/png,image/webp" hidden
              onChange={async (e) => {
                const f = e.target.files?.[0]
                e.target.value = ''
                if (!f) return
                try {
                  setImagen(await reducirImagen(f))
                } catch (err) {
                  setError((err as Error).message)
                }
              }} />
          </div>
        </div>

        {tipo === 'opcion' && (
          <fieldset className="sin-borde">
            <legend>Opciones <span className="ayuda">(de 2 a 6; marque la correcta, o varias)</span></legend>
            {opciones.map((o, i) => (
              <div key={i} className="fila-opcion">
                <span className={`marca-opcion c${i}`} aria-hidden="true">{FORMAS[i]} {LETRAS[i]}</span>
                <input value={o} maxLength={120} aria-label={`Opción ${LETRAS[i]}`}
                  onChange={(e) => setOpciones(opciones.map((x, j) => (j === i ? e.target.value : x)))} />
                <label className="casilla en-linea">
                  <input type="checkbox" checked={correctas.includes(i)}
                    onChange={(e) => setCorrectas(e.target.checked ? [...correctas, i] : correctas.filter((x) => x !== i))} />
                  <span>Correcta</span>
                </label>
                <button type="button" className="boton chico icono" disabled={opciones.length <= 2}
                  aria-label={`Quitar la opción ${LETRAS[i]}`} title="Quitar"
                  onClick={() => {
                    setOpciones(opciones.filter((_, j) => j !== i))
                    setCorrectas(correctas.filter((x) => x !== i).map((x) => (x > i ? x - 1 : x)))
                  }}>×</button>
              </div>
            ))}
            {opciones.length < 6 && (
              <button type="button" className="boton chico" onClick={() => setOpciones([...opciones, ''])}>
                Agregar opción
              </button>
            )}
          </fieldset>
        )}
        {tipo === 'verdadero_falso' && (
          <fieldset className="opciones fila">
            <legend>La afirmación es</legend>
            {['Verdadero', 'Falso'].map((t, i) => (
              <label key={t} className="opcion">
                <input type="radio" name="vf" checked={correctas[0] === i} onChange={() => setCorrectas([i])} />
                <span>{t}</span>
              </label>
            ))}
          </fieldset>
        )}
        {tipo === 'corta' && (
          <label className="campo"><span>Respuestas aceptadas <span className="ayuda">(una por línea; se comparan sin
            mayúsculas ni tildes)</span></span>
            <textarea value={aceptadas} onChange={(e) => setAceptadas(e.target.value)} rows={3} /></label>
        )}
        {sinCorrecta && <p className="ayuda">En un sondeo puede dejar sin marcar la respuesta correcta.</p>}
        {!sinCorrecta && (
          <label className="campo corto"><span>Tiempo para responder en el juego (segundos)</span>
            <input type="number" min={5} max={300} value={segundos}
              onChange={(e) => setSegundos(Math.max(5, Math.min(300, Number(e.target.value) || 20)))} /></label>
        )}
        <Botones>
          <button type="button" className="boton" onClick={alCerrar}>Cancelar</button>
          <button type="submit" className="boton principal" disabled={guardando || !enunciado.trim()}>
            {accion ?? 'Guardar'}
          </button>
        </Botones>
      </form>
    </Dialogo>
  )
}
