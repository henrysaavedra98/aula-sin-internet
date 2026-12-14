import { useEffect, useState } from 'react'
import {
  api,
  exportar,
  FORMAS,
  LETRAS,
  type Actividad,
  type Banco,
  type BancoCompleto,
  type DatosPregunta,
  type Distribucion,
  type EnVivo,
  type Lanzamiento,
  type Puesto,
  type ResultadosPartida,
} from './motor'
import { Aviso, Confirmar } from './Dialogo'
import { EditorPregunta } from './Bancos'

function hora(iso: string): string {
  return new Date(iso).toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' })
}

/** Segundos que faltan, contados aquí a partir de lo que dijo el motor. */
export function Restan({ ms, clase }: { ms: number; clase?: string }) {
  const [fin] = useState(() => Date.now() + ms)
  const [resto, setResto] = useState(ms)
  useEffect(() => {
    const t = window.setInterval(() => setResto(Math.max(0, fin - Date.now())), 200)
    return () => window.clearInterval(t)
  }, [fin])
  return <span className={clase ?? 'restan'}>{Math.ceil(resto / 1000)}</span>
}

/** Barras de la distribución de respuestas (forma y letra, no solo color). */
export function Barras({ l, mostrarCorrecta, grande }: { l: Pick<Lanzamiento, 'tipo' | 'opciones' | 'correctas'> & { distribucion: Distribucion }; mostrarCorrecta: boolean; grande?: boolean }) {
  const d = l.distribucion
  if (l.tipo === 'corta') {
    if (!d.textos?.length) return <p className="ayuda">Todavía no hay respuestas.</p>
    return (
      <ul className={`textos-respuesta ${grande ? 'grande' : ''}`}>
        {d.textos.map((t) => (
          <li key={t.texto} className={mostrarCorrecta && t.correcta ? 'correcta' : ''}>
            <span>{t.texto}{mostrarCorrecta && t.correcta ? ' ✓' : ''}</span>
            <strong>{t.cuantos}</strong>
          </li>
        ))}
        {d.otras ? <li className="ayuda">y {d.otras} respuestas distintas más</li> : null}
      </ul>
    )
  }
  const max = Math.max(1, ...(d.opciones ?? []))
  return (
    <div className={`barras ${grande ? 'grande' : ''}`}>
      {l.opciones.map((o, i) => {
        const correcta = mostrarCorrecta && (l.correctas as number[]).includes(i)
        const n = d.opciones?.[i] ?? 0
        return (
          <div key={i} className={`barra-op ${correcta ? 'correcta' : ''}`}>
            <div className="barra-alto">
              <span className="barra-n">{n}</span>
              <div className={`barra-relleno c${i}`} style={{ height: `${(n / max) * 100}%` }} />
            </div>
            <span className="barra-etiqueta">
              {l.tipo === 'verdadero_falso' ? o : `${FORMAS[i]} ${LETRAS[i]}`}{correcta ? ' ✓' : ''}
            </span>
          </div>
        )
      })}
    </div>
  )
}

export function Tabla({ puestos, grande }: { puestos: Puesto[]; grande?: boolean }) {
  if (!puestos.length) return <p className="ayuda">Todavía nadie suma puntos.</p>
  return (
    <ol className={`tabla-puestos ${grande ? 'grande' : ''}`}>
      {puestos.map((p) => (
        <li key={p.estudiante_id}>
          <span className="puesto">{p.posicion}</span>
          <span className="nombre-puesto">{p.nombre}</span>
          <strong>{p.puntos}</strong>
        </li>
      ))}
    </ol>
  )
}

/** Pestaña «Preguntas» del panel de la clase. */
export function PreguntasEnClase({ grupoId, vivo }: { grupoId: string; vivo: EnVivo }) {
  const [bancos, setBancos] = useState<Banco[] | null>(null)
  const [elegido, setElegido] = useState('')
  const [banco, setBanco] = useState<BancoCompleto | null>(null)
  const [rapido, setRapido] = useState(false)
  const [terminar, setTerminar] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api<Banco[]>(`/bancos?grupo_id=${grupoId}`).then((b) => {
      setBancos(b)
      if (b.length && !elegido) setElegido(b[0].id)
    }).catch((e) => setError(e.message))
  }, [grupoId])
  useEffect(() => {
    if (elegido) api<BancoCompleto>(`/bancos/${elegido}`).then(setBanco).catch(() => setBanco(null))
  }, [elegido])

  const hacer = async (ruta: string, cuerpo?: unknown) => {
    setError(null)
    try {
      await api(ruta, 'POST', cuerpo ?? {})
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const l = vivo.lanzamiento
  const partida = vivo.partida && !vivo.partida.terminada ? vivo.partida : null

  // Juego terminado: tabla final
  if (vivo.pantalla === 'tabla' && vivo.partida?.terminada && vivo.tabla) {
    return (
      <div className="en-vivo">
        <h3>Fin de «{vivo.partida.titulo}»</h3>
        <Tabla puestos={vivo.tabla} />
        <button className="boton" onClick={() => hacer('/clase/pantalla', { pantalla: 'entrada' })}>Listo, quitar del proyector</button>
      </div>
    )
  }

  // Hay una pregunta en pantalla (abierta o con resultados)
  if (l) {
    return (
      <div className="en-vivo">
        {error && <Aviso error>{error}</Aviso>}
        <div className="en-vivo-cabeza">
          <span className="ayuda">
            {l.modo === 'sondeo' ? 'Sondeo' : partida ? `${partida.titulo} · pregunta ${partida.hechas} de ${partida.total}` : 'Juego terminado'}
          </span>
          {l.abierta && l.restan_ms != null && <Restan key={l.id} ms={l.restan_ms} />}
        </div>
        <h3 className="enunciado-panel">{l.enunciado}</h3>
        <p className="contador-respuestas" aria-live="polite">
          {l.abierta ? 'Respondieron' : 'Cerrada ·'} <strong>{l.respondieron}</strong> de {l.esperados} conectados
        </p>
        <Barras l={l} mostrarCorrecta={!l.abierta} />
        <div className="botones-fila">
          {l.abierta && <button className="boton principal" onClick={() => hacer('/clase/pregunta/cerrar')}>Cerrar la pregunta</button>}
          {!l.abierta && partida?.hay_siguiente && (
            <button className="boton principal" onClick={() => hacer('/clase/juego/siguiente')}>Siguiente pregunta</button>
          )}
          {!l.abierta && partida && vivo.pantalla !== 'tabla' && (
            <button className="boton" onClick={() => hacer('/clase/pantalla', { pantalla: 'tabla' })}>Mostrar la tabla</button>
          )}
          {!l.abierta && partida && vivo.pantalla === 'tabla' && (
            <button className="boton" onClick={() => hacer('/clase/pantalla', { pantalla: 'pregunta' })}>Mostrar la pregunta</button>
          )}
          {partida && <button className="boton" onClick={() => setTerminar(true)}>Terminar el juego</button>}
          {!partida && !l.abierta && (
            <button className="boton" onClick={() => hacer('/clase/pantalla', { pantalla: 'entrada' })}>Quitar la pregunta</button>
          )}
        </div>
        {partida && vivo.tabla && (
          <>
            <h3>Los primeros</h3>
            <Tabla puestos={vivo.tabla} />
          </>
        )}
        {terminar && (
          <Confirmar titulo="¿Terminar el juego?" accion="Terminar"
            texto={<p>El proyector muestra la tabla final. {partida?.hay_siguiente ? 'Las preguntas que faltan no se hacen.' : ''}</p>}
            alCerrar={() => setTerminar(false)}
            alAceptar={() => (setTerminar(false), void hacer('/clase/juego/terminar'))} />
        )}
      </div>
    )
  }

  return (
    <div className="en-vivo">
      {error && <Aviso error>{error}</Aviso>}
      {bancos && bancos.length === 0 && (
        <p className="ayuda">No hay bancos de preguntas para este grupo. Créelos en «Preguntas», en la barra lateral, o
          haga un sondeo rápido.</p>
      )}
      {bancos && bancos.length > 0 && (
        <>
          <label className="campo"><span>Banco de preguntas</span>
            <select value={elegido} onChange={(e) => setElegido(e.target.value)}>
              {bancos.map((b) => <option key={b.id} value={b.id}>{b.titulo} ({b.preguntas})</option>)}
            </select></label>
          <div className="botones-fila">
            <button className="boton principal grande" disabled={!banco?.preguntas.length}
              onClick={() => hacer('/clase/juego/empezar', { banco_id: elegido })}>Jugar con este banco</button>
          </div>
          <p className="ayuda">En el juego, cada pregunta tiene tiempo y suma puntos por acierto y rapidez. También puede hacer
            una sola pregunta como sondeo, sin tiempo ni puntos:</p>
          <ul className="lista-simple">
            {banco?.preguntas.map((p) => (
              <li key={p.id}>
                <span>{p.enunciado}</span>
                <button className="boton chico" onClick={() => hacer('/clase/sondeo', { pregunta_id: p.id })}
                  aria-label={`Sondeo: ${p.enunciado}`}>Sondeo</button>
              </li>
            ))}
          </ul>
        </>
      )}
      <button className="boton" onClick={() => setRapido(true)}>Sondeo rápido…</button>
      {rapido && (
        <EditorPregunta sinCorrecta titulo="Sondeo rápido" accion="Preguntar ahora" alCerrar={() => setRapido(false)}
          alGuardar={async (d: DatosPregunta) => {
            await api('/clase/sondeo', 'POST', { pregunta: d })
            setRapido(false)
          }} />
      )}
    </div>
  )
}

/** Pestaña «Anónimas» del panel: preguntas sin nombre al docente (RF-3.8). */
export function Anonimas({ vivo }: { vivo: EnVivo }) {
  const [error, setError] = useState<string | null>(null)
  const hacer = async (ruta: string, cuerpo: unknown) => {
    setError(null)
    try {
      await api(ruta, 'POST', cuerpo)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  return (
    <div>
      {error && <Aviso error>{error}</Aviso>}
      <p className="ayuda">Llegan sin el nombre de quien las mandó. La app no lo guarda.</p>
      {vivo.anonimas.length === 0 && <p className="ayuda">Todavía no hay preguntas.</p>}
      <ul className="lista-anonimas">
        {vivo.anonimas.map((a) => (
          <li key={a.id} className={a.estado}>
            <p>{a.texto}</p>
            <div className="botones-fila">
              <span className="ayuda">{hora(a.recibida_en)}{a.estado === 'respondida' ? ' · respondida' : ''}</span>
              {vivo.proyectada === a.id ? (
                <button className="boton chico" onClick={() => hacer('/clase/anonimas/proyectar', { anonima_id: null })}>
                  Quitar del proyector</button>
              ) : (
                <button className="boton chico" onClick={() => hacer('/clase/anonimas/proyectar', { anonima_id: a.id })}>
                  Proyectar</button>
              )}
              {a.estado === 'nueva' && (
                <button className="boton chico" onClick={() => hacer(`/anonimas/${a.id}`, { estado: 'respondida' })}>
                  Respondida</button>
              )}
              <button className="boton chico" onClick={() => hacer(`/anonimas/${a.id}`, { estado: 'oculta' })}>Ocultar</button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Pestaña «Preguntas» del grupo: juegos y sondeos hechos (RF-3.9). */
export function ResultadosDelGrupo({ grupoId }: { grupoId: string }) {
  const [acts, setActs] = useState<Actividad[] | null>(null)
  const [abierta, setAbierta] = useState<Actividad | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api<Actividad[]>(`/grupos/${grupoId}/actividades`).then(setActs).catch((e) => setError(e.message))
  }, [grupoId])

  if (abierta) {
    return abierta.tipo === 'juego'
      ? <ResultadosJuego id={abierta.id} alVolver={() => setAbierta(null)} />
      : <ResultadoSondeo id={abierta.id} alVolver={() => setAbierta(null)} />
  }
  if (error) return <Aviso error>{error}</Aviso>
  if (acts?.length === 0) return <p className="ayuda">Todavía no hay juegos ni sondeos en este grupo.</p>
  return (
    <table className="tabla">
      <caption className="sr">Juegos y sondeos del grupo</caption>
      <thead>
        <tr><th scope="col">Fecha</th><th scope="col">Qué</th><th scope="col" className="num">Participaron</th>
          <th scope="col"><span className="sr">Acciones</span></th></tr>
      </thead>
      <tbody>
        {acts?.map((a) => (
          <tr key={a.id}>
            <td className="cifras">{new Date(a.momento).toLocaleDateString('es', { day: 'numeric', month: 'short' })} {hora(a.momento)}</td>
            <td>{a.tipo === 'juego' ? `Juego: ${a.titulo} (${a.preguntas} preguntas)` : `Sondeo: ${a.titulo}`}</td>
            <td className="num">{a.participantes}</td>
            <td className="derecha"><button className="boton chico" onClick={() => setAbierta(a)}
              aria-label={`Ver resultados: ${a.titulo}`}>Ver</button></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ResultadosJuego({ id, alVolver }: { id: string; alVolver: () => void }) {
  const [r, setR] = useState<ResultadosPartida | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api<ResultadosPartida>(`/partidas/${id}`).then(setR).catch((e) => setError(e.message))
  }, [id])
  const exp = async (f: 'xlsx' | 'csv') => {
    setError(null)
    try {
      const donde = await exportar(`/partidas/${id}`, f)
      if (donde) setHecho(`Guardado: ${donde}`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  if (!r) return error ? <Aviso error>{error}</Aviso> : null
  return (
    <div>
      <button className="boton enlace" onClick={alVolver}>← Todos los juegos y sondeos</button>
      <h2>{r.partida.titulo} · {new Date(r.partida.fecha + 'T12:00').toLocaleDateString('es', { day: 'numeric', month: 'long', year: 'numeric' })}</h2>
      <div className="barra-herramientas">
        <button className="boton" onClick={() => exp('xlsx')}>Exportar a Excel</button>
        <button className="boton" onClick={() => exp('csv')}>Exportar a CSV</button>
      </div>
      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>{hecho}</Aviso>}
      <p className="ayuda">Para pasarlo a Asistente Docente como nota (aciertos de {r.preguntas.length}), use «Archivo para
        Asistente Docente» en la pestaña Asistencia: incluye todos los juegos.</p>
      <div className="tabla-ancha">
        <table className="tabla historial">
          <caption className="sr">Resultados por estudiante</caption>
          <thead>
            <tr>
              <th scope="col">Estudiante</th>
              {r.preguntas.map((p, i) => <th scope="col" key={p.id} title={p.enunciado}>P{i + 1}</th>)}
              <th scope="col" className="num">Aciertos</th>
              <th scope="col" className="num">Puntos</th>
            </tr>
          </thead>
          <tbody>
            {r.estudiantes.map((e) => (
              <tr key={e.id}>
                <th scope="row">{e.nombre}</th>
                {e.respuestas.map((x, i) => (
                  <td key={i} className={x ? (x.correcta ? 'bien' : 'mal') : 'sin'}>
                    {x ? (x.correcta ? 'Bien' : 'Mal') : '—'}
                  </td>
                ))}
                <td className="num">{e.aciertos} de {r.preguntas.length}</td>
                <td className="num">{e.puntos}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>Preguntas</h3>
      <ol className="lista-preguntas">
        {r.preguntas.map((p, i) => (
          <li key={p.id}><span className="num-pregunta">P{i + 1}</span><div>{p.enunciado} <span className="ayuda">· {p.aciertos} de {p.respuestas} acertaron</span></div></li>
        ))}
      </ol>
    </div>
  )
}

function ResultadoSondeo({ id, alVolver }: { id: string; alVolver: () => void }) {
  const [l, setL] = useState<(Lanzamiento & { abierto_en: string }) | null>(null)
  useEffect(() => {
    api<Lanzamiento & { abierto_en: string }>(`/lanzamientos/${id}`).then(setL).catch(() => setL(null))
  }, [id])
  if (!l) return null
  return (
    <div>
      <button className="boton enlace" onClick={alVolver}>← Todos los juegos y sondeos</button>
      <h2>{l.enunciado}</h2>
      <p className="ayuda">Sondeo · {l.distribucion.total} respuestas</p>
      <Barras l={l} mostrarCorrecta />
    </div>
  )
}
