import { useEffect, useState } from 'react'
import {
  api,
  exportarAsistencia,
  NOMBRE_ESTADO,
  type AsistenciaClase,
  type EstadoAsistencia,
  type FormatoExportar,
  type HistorialAsistencia,
} from './motor'
import { Aviso, Confirmar } from './Dialogo'

const ESTADOS: EstadoAsistencia[] = ['presente', 'tarde', 'ausente', 'justificado']

function hora(iso: string): string {
  return new Date(iso).toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' })
}

/** Barra que se vacía hasta que cambia el código. */
export function CuentaRegresiva({ cambiaEn, segundos, grande }: { cambiaEn: number; segundos: number; grande?: boolean }) {
  const [resto, setResto] = useState(() => Math.max(0, cambiaEn - Date.now()))
  useEffect(() => {
    const t = window.setInterval(() => setResto(Math.max(0, cambiaEn - Date.now())), 200)
    return () => window.clearInterval(t)
  }, [cambiaEn])
  const s = Math.ceil(resto / 1000)
  return (
    <div className={`cuenta ${grande ? 'grande' : ''}`}>
      <div className="cuenta-barra" aria-hidden="true">
        <div style={{ width: `${Math.min(100, (resto / (segundos * 1000)) * 100)}%` }} />
      </div>
      <span className="cuenta-texto">Cambia en {s} s</span>
    </div>
  )
}

/** Selector para marcar a mano (RF-2.6). */
function Marcar({ nombre, valor, alCambiar }: {
  nombre: string
  valor: EstadoAsistencia | null
  alCambiar: (e: EstadoAsistencia | null) => void
}) {
  return (
    <select className={`marca ${valor ?? 'sin'}`} value={valor ?? ''} aria-label={`Asistencia de ${nombre}`}
      onChange={(e) => alCambiar((e.target.value || null) as EstadoAsistencia | null)}>
      <option value="">Sin marcar</option>
      {ESTADOS.map((s) => (
        <option key={s} value={s}>{NOMBRE_ESTADO[s]}</option>
      ))}
    </select>
  )
}

/** La asistencia dentro del panel de la clase abierta. */
export function AsistenciaEnClase({ claseId, asistencia, total }: {
  claseId: string
  asistencia: AsistenciaClase | null
  total: number
}) {
  const [conTarde, setConTarde] = useState(false)
  const [minutos, setMinutos] = useState(10)
  const [error, setError] = useState<string | null>(null)
  const [terminar, setTerminar] = useState(false)

  const hacer = async (ruta: string, cuerpo?: unknown) => {
    setError(null)
    try {
      await api(ruta, 'POST', cuerpo)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const empezar = () => hacer('/clase/asistencia/empezar', { minutos_tarde: conTarde ? minutos : null })

  if (!asistencia) {
    return (
      <div className="asistencia-inicio">
        {error && <Aviso error>{error}</Aviso>}
        <p>
          Al pasar lista, el proyector muestra un código que cambia cada 15 segundos. Los estudiantes lo escriben en la
          página de la clase que ya tienen abierta.
        </p>
        <label className="casilla">
          <input type="checkbox" checked={conTarde} onChange={(e) => setConTarde(e.target.checked)} />
          <span>
            Contar como «tarde» a quien marque después de{' '}
            <input type="number" className="minutos" min={0} max={600} value={minutos} disabled={!conTarde}
              aria-label="Minutos" onChange={(e) => setMinutos(Math.max(0, Math.min(600, Number(e.target.value) || 0)))} />{' '}
            minutos
          </span>
        </label>
        <button className="boton principal grande" onClick={empezar}>Pasar lista</button>
      </div>
    )
  }

  const r = asistencia.resumen
  return (
    <div className="asistencia-clase">
      {error && <Aviso error>{error}</Aviso>}
      <div className="asistencia-cabeza">
        <div className="total-presentes" aria-live="polite">
          <span className="numero">{r.en_clase}</span>
          <span>de {total} en clase</span>
        </div>
        {asistencia.abierta && asistencia.codigo ? (
          <div className="codigo-panel">
            <span className="ayuda">Código</span>
            <span className="codigo" aria-label={`Código actual: ${asistencia.codigo.split('').join(' ')}`}>
              {asistencia.codigo}
            </span>
            <CuentaRegresiva cambiaEn={asistencia.cambia_en!} segundos={asistencia.segundos!} />
          </div>
        ) : (
          <p className="ayuda">Lista terminada a las {hora(asistencia.hasta ?? asistencia.desde)}. Puede corregir a mano.</p>
        )}
        <div className="botones-fila">
          {asistencia.abierta ? (
            <button className="boton" onClick={() => setTerminar(true)}>Terminar de pasar lista</button>
          ) : (
            <button className="boton" onClick={empezar}>Volver a abrir</button>
          )}
        </div>
      </div>
      <p className="ayuda">
        {r.presente} presentes · {r.tarde} tarde · {r.justificado} justificados · {r.ausente + r.sin_marca} sin marcar o
        ausentes
        {asistencia.tarde_desde ? ` · desde las ${hora(asistencia.tarde_desde)} cuenta como tarde` : ''}. Cuente las
        personas en el aula: si son menos que «en clase», alguien marcó por otro.
      </p>
      <table className="tabla">
        <caption className="sr">Asistencia de esta clase</caption>
        <thead>
          <tr>
            <th scope="col">Estudiante</th>
            <th scope="col">Hora</th>
            <th scope="col">Asistencia</th>
          </tr>
        </thead>
        <tbody>
          {asistencia.lista.map((f) => (
            <tr key={f.estudiante_id} className={f.estado ? '' : 'sin-marca'}>
              <td>{f.nombre}</td>
              <td className="ayuda cifras">
                {f.marcada_en ? hora(f.marcada_en) : '—'}
                {f.via === 'docente' ? ' · a mano' : ''}
              </td>
              <td>
                <Marcar nombre={f.nombre} valor={f.estado}
                  alCambiar={(estado) => void hacer('/asistencia/marcar',
                    { clase_id: claseId, estudiante_id: f.estudiante_id, estado })} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {terminar && (
        <Confirmar titulo="¿Terminar de pasar lista?" accion="Terminar"
          texto={<p>El código desaparece del proyector y nadie más puede marcar. Quienes no marcaron quedan como
            ausentes; puede corregirlos a mano o volver a abrir la lista.</p>}
          alCerrar={() => setTerminar(false)}
          alAceptar={() => (setTerminar(false), void hacer('/clase/asistencia/terminar'))} />
      )}
    </div>
  )
}

/** Historial del grupo: una columna por clase, corregible, y exportar. */
export function HistorialDelGrupo({ grupoId }: { grupoId: string }) {
  const [h, setH] = useState<HistorialAsistencia | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)

  const cargar = () => api<HistorialAsistencia>(`/grupos/${grupoId}/asistencia`).then(setH).catch((e) => setError(e.message))
  useEffect(() => {
    void cargar()
  }, [grupoId])

  const exportar = async (f: FormatoExportar) => {
    setError(null)
    setHecho(null)
    try {
      const donde = await exportarAsistencia(grupoId, f)
      if (donde) setHecho(`Guardado: ${donde}`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const marcar = async (claseId: string, estudianteId: string, estado: EstadoAsistencia | null) => {
    try {
      await api('/asistencia/marcar', 'POST', { clase_id: claseId, estudiante_id: estudianteId, estado })
      await cargar()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (!h) return error ? <Aviso error>{error}</Aviso> : null
  if (h.clases.length === 0) {
    return <p className="ayuda">Todavía no ha pasado lista en este grupo. Abra la clase y toque «Pasar lista».</p>
  }
  return (
    <div>
      <div className="barra-herramientas" role="toolbar" aria-label="Exportar la asistencia">
        <button className="boton" onClick={() => exportar('xlsx')}>Exportar a Excel</button>
        <button className="boton" onClick={() => exportar('csv')}>Exportar a CSV</button>
        <button className="boton" onClick={() => exportar('aula')}>Archivo para Asistente Docente</button>
      </div>
      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>{hecho}</Aviso>}
      <p className="ayuda">
        {h.clases.length} {h.clases.length === 1 ? 'clase' : 'clases'} con lista. Sin marca cuenta como ausente. Para
        corregir, cambie la marca.
      </p>
      <div className="tabla-ancha">
        <table className="tabla historial">
          <caption className="sr">Asistencia del grupo por clase</caption>
          <thead>
            <tr>
              <th scope="col">Estudiante</th>
              {h.clases.map((c) => (
                <th scope="col" key={c.id} className="fecha">
                  {new Date(`${c.fecha}T12:00:00`).toLocaleDateString('es', { day: 'numeric', month: 'short' })}
                  {c.titulo.includes('(') ? ` ${c.titulo.slice(c.titulo.indexOf('('))}` : ''}
                </th>
              ))}
              <th scope="col" className="num">Ausencias</th>
            </tr>
          </thead>
          <tbody>
            {h.estudiantes.map((e) => (
              <tr key={e.id} className={e.retirado ? 'apagado' : ''}>
                <th scope="row">{e.nombre}{e.retirado ? ' (retirado)' : ''}</th>
                {e.marcas.map((m, i) => (
                  <td key={h.clases[i].id}>
                    <Marcar nombre={`${e.nombre}, ${h.clases[i].titulo}`} valor={m}
                      alCambiar={(estado) => void marcar(h.clases[i].id, e.id, estado)} />
                  </td>
                ))}
                <td className="num">{e.totales.ausente}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
