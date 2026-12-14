import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, type Estudiante, type GrupoCompleto } from './motor'
import { AbrirClase } from './AbrirClase'
import { Aviso, Confirmar, Dialogo } from './Dialogo'
import { Botones } from './Botones'
import { ImportarLista } from './ImportarLista'
import { HistorialDelGrupo } from './Asistencia'
import { ResultadosDelGrupo } from './EnVivo'

export function GrupoVista({ grupoId, alCambiar }: { grupoId: string; alCambiar: () => void }) {
  const [grupo, setGrupo] = useState<GrupoCompleto | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const [dialogo, setDialogo] = useState<'abrir' | 'editar-grupo' | 'agregar' | 'liberar' | 'archivar' | null>(null)
  const [editando, setEditando] = useState<Estudiante | null>(null)
  const [pestana, setPestana] = useState<'lista' | 'asistencia' | 'preguntas'>('lista')

  const cargar = useCallback(async () => {
    try {
      setGrupo(await api<GrupoCompleto>(`/grupos/${grupoId}`))
    } catch (e) {
      setError((e as Error).message)
    }
  }, [grupoId])

  useEffect(() => {
    void cargar()
  }, [cargar])

  const hacer = async (fn: () => Promise<unknown>, mensaje?: string) => {
    setError(null)
    setHecho(null)
    try {
      await fn()
      if (mensaje) setHecho(mensaje)
      await cargar()
      alCambiar()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (!grupo) return error ? <Aviso error>{error}</Aviso> : null

  const telefonos = new Map(grupo.dispositivos.filter((d) => d.estado === 'activo').map((d) => [d.estudiante_id, d]))
  const activos = grupo.lista.filter((e) => !e.retirado)
  const retirados = grupo.lista.filter((e) => e.retirado)
  const conTelefono = activos.filter((e) => telefonos.has(e.id)).length

  const mover = (i: number, paso: -1 | 1) => {
    const ids = activos.map((e) => e.id)
    const j = i + paso
    if (j < 0 || j >= ids.length) return
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
    void hacer(() => api(`/grupos/${grupo.id}/orden`, 'PUT', { ids: [...ids, ...retirados.map((e) => e.id)] }))
  }

  return (
    <section className="hoja" aria-labelledby="t-grupo">
      <header className="cabeza">
        <div>
          <h1 id="t-grupo">{grupo.nombre}</h1>
          <p className="ayuda">
            {[grupo.asignatura, grupo.institucion].filter(Boolean).join(' · ') || 'Sin asignatura ni institución'}
            {' · '}
            {activos.length} {activos.length === 1 ? 'estudiante' : 'estudiantes'}, {conTelefono} con teléfono
          </p>
        </div>
        <button className="boton principal grande" onClick={() => setDialogo('abrir')} disabled={activos.length === 0}>
          Abrir la clase
        </button>
      </header>

      <div className="pestanas" role="tablist" aria-label="Grupo">
        <button role="tab" id="p-lista" aria-selected={pestana === 'lista'} aria-controls="c-lista"
          onClick={() => setPestana('lista')}>Lista</button>
        <button role="tab" id="p-asis" aria-selected={pestana === 'asistencia'} aria-controls="c-asis"
          onClick={() => setPestana('asistencia')}>Asistencia</button>
        <button role="tab" id="p-preg" aria-selected={pestana === 'preguntas'} aria-controls="c-preg"
          onClick={() => setPestana('preguntas')}>Preguntas</button>
      </div>

      {pestana === 'preguntas' && (
        <div role="tabpanel" id="c-preg" aria-labelledby="p-preg">
          <ResultadosDelGrupo grupoId={grupo.id} />
        </div>
      )}

      {pestana === 'asistencia' && (
        <div role="tabpanel" id="c-asis" aria-labelledby="p-asis">
          <HistorialDelGrupo grupoId={grupo.id} />
        </div>
      )}
      {pestana === 'lista' && (
      <div role="tabpanel" id="c-lista" aria-labelledby="p-lista">
      <div className="barra-herramientas" role="toolbar" aria-label="Acciones del grupo">
        <ImportarLista grupoId={grupo.id}
          alImportar={(estudiantes) => hacer(() => api(`/grupos/${grupo.id}/estudiantes`, 'POST', { estudiantes }),
            `Se ${estudiantes.length === 1 ? 'agregó 1 estudiante' : `agregaron ${estudiantes.length} estudiantes`}.`)} />
        <button className="boton" onClick={() => setDialogo('agregar')}>Agregar estudiante</button>
        <button className="boton" onClick={() => setDialogo('editar-grupo')}>Cambiar nombre del grupo</button>
        <button className="boton" onClick={() => setDialogo('liberar')} disabled={conTelefono === 0}>
          Que todos vuelvan a elegir
        </button>
        <button className="boton" onClick={() => setDialogo('archivar')}>Archivar el grupo</button>
      </div>

      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>{hecho}</Aviso>}
      {activos.length === 0 && <Aviso>Este grupo no tiene estudiantes. Importe la lista o agréguelos para abrir la clase.</Aviso>}

      {activos.length > 0 && (
        <table className="tabla">
          <caption className="sr">Estudiantes del grupo</caption>
          <thead>
            <tr>
              <th scope="col" className="num">N.º</th>
              <th scope="col">Nombre</th>
              <th scope="col">Carné</th>
              <th scope="col">Teléfono</th>
              <th scope="col"><span className="sr">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {activos.map((e, i) => {
              const t = telefonos.get(e.id)
              return (
                <tr key={e.id}>
                  <td className="num">{i + 1}</td>
                  <td>{e.nombre}</td>
                  <td className="cifras">{e.carne ?? '—'}</td>
                  <td className="ayuda">{t ? t.descripcion : 'Todavía no entra'}</td>
                  <td className="botones-fila derecha">
                    <button className="boton chico icono" onClick={() => mover(i, -1)} disabled={i === 0}
                      aria-label={`Subir, ${e.nombre}`} title="Subir">↑</button>
                    <button className="boton chico icono" onClick={() => mover(i, 1)} disabled={i === activos.length - 1}
                      aria-label={`Bajar, ${e.nombre}`} title="Bajar">↓</button>
                    <button className="boton chico" onClick={() => setEditando(e)} aria-label={`Editar, ${e.nombre}`}>
                      Editar
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}

      {retirados.length > 0 && (
        <details className="retirados">
          <summary>Retirados ({retirados.length})</summary>
          <ul>
            {retirados.map((e) => (
              <li key={e.id}>
                <span>{e.nombre}</span>
                <button className="boton chico" aria-label={`Volver a la lista, ${e.nombre}`}
                  onClick={() => hacer(() => api(`/estudiantes/${e.id}`, 'PATCH', { retirado: false }))}>
                  Volver a la lista
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      </div>
      )}

      {dialogo === 'abrir' && <AbrirClase grupo={grupo} alCerrar={() => (setDialogo(null), alCambiar())} />}
      {dialogo === 'editar-grupo' && (
        <EditarGrupo grupo={grupo} alCerrar={() => setDialogo(null)}
          alGuardar={(datos) => hacer(() => api(`/grupos/${grupo.id}`, 'PUT', datos)).then(() => setDialogo(null))} />
      )}
      {dialogo === 'agregar' && (
        <EditarEstudiante titulo="Agregar estudiante" alCerrar={() => setDialogo(null)}
          alGuardar={async (datos) => {
            await api(`/grupos/${grupo.id}/estudiantes`, 'POST', { estudiantes: [datos] })
            setDialogo(null)
            await cargar()
            alCambiar()
          }} />
      )}
      {editando && (
        <EditarEstudiante titulo="Editar estudiante" estudiante={editando} alCerrar={() => setEditando(null)}
          alGuardar={async (datos) => {
            await api(`/estudiantes/${editando.id}`, 'PATCH', datos)
            setEditando(null)
            await cargar()
            alCambiar()
          }}
          alQuitar={async () => {
            await api(`/estudiantes/${editando.id}`, 'DELETE')
            setEditando(null)
            await cargar()
            alCambiar()
          }} />
      )}
      {dialogo === 'liberar' && (
        <Confirmar titulo="¿Que todos vuelvan a elegir su nombre?" accion="Sí, que vuelvan a elegir"
          texto={<p>Los {conTelefono} teléfonos de este grupo olvidan el nombre elegido. Cada estudiante tendrá que
            buscar su nombre otra vez. Sirve si hubo confusiones al entrar.</p>}
          alCerrar={() => setDialogo(null)}
          alAceptar={() => (setDialogo(null), void hacer(() => api(`/grupos/${grupo.id}/liberar`, 'POST'), 'Listo: todos vuelven a elegir su nombre.'))} />
      )}
      {dialogo === 'archivar' && (
        <Confirmar titulo={`¿Archivar «${grupo.nombre}»?`} accion="Archivar"
          texto={<p>El grupo deja de aparecer en la lista, pero no se borra nada. Lo encuentra en «Grupos archivados».</p>}
          alCerrar={() => setDialogo(null)}
          alAceptar={() => (setDialogo(null), void hacer(() => api(`/grupos/${grupo.id}/archivar`, 'POST', { archivado: true })))} />
      )}
    </section>
  )
}

function EditarGrupo({ grupo, alGuardar, alCerrar }: {
  grupo: GrupoCompleto
  alGuardar: (d: { nombre: string; asignatura: string; institucion: string }) => void
  alCerrar: () => void
}) {
  const [nombre, setNombre] = useState(grupo.nombre)
  const [asignatura, setAsignatura] = useState(grupo.asignatura)
  const [institucion, setInstitucion] = useState(grupo.institucion)
  return (
    <Dialogo titulo="Datos del grupo" alCerrar={alCerrar}>
      <form onSubmit={(e) => (e.preventDefault(), alGuardar({ nombre, asignatura, institucion }))}>
        <label className="campo"><span>Nombre del grupo</span>
          <input value={nombre} onChange={(e) => setNombre(e.target.value)} required maxLength={120} data-foco /></label>
        <label className="campo"><span>Asignatura</span>
          <input value={asignatura} onChange={(e) => setAsignatura(e.target.value)} maxLength={120} /></label>
        <label className="campo"><span>Institución</span>
          <input value={institucion} onChange={(e) => setInstitucion(e.target.value)} maxLength={120} /></label>
        <Botones>
          <button type="button" className="boton" onClick={alCerrar}>Cancelar</button>
          <button type="submit" className="boton principal" disabled={!nombre.trim()}>Guardar</button>
        </Botones>
      </form>
    </Dialogo>
  )
}

function EditarEstudiante({ titulo, estudiante, alGuardar, alQuitar, alCerrar }: {
  titulo: string
  estudiante?: Estudiante
  alGuardar: (d: { nombre: string; carne: string; retirado?: boolean }) => Promise<void>
  alQuitar?: () => Promise<void>
  alCerrar: () => void
}) {
  const [nombre, setNombre] = useState(estudiante?.nombre ?? '')
  const [carne, setCarne] = useState(estudiante?.carne ?? '')
  const [retirado, setRetirado] = useState(Boolean(estudiante?.retirado))
  const [error, setError] = useState<string | null>(null)
  const [quitar, setQuitar] = useState(false)

  const guardar = async (e: FormEvent) => {
    e.preventDefault()
    try {
      await alGuardar(estudiante ? { nombre, carne, retirado } : { nombre, carne })
    } catch (err) {
      setError((err as Error).message)
    }
  }

  if (quitar && alQuitar && estudiante) {
    return (
      <Confirmar titulo={`¿Quitar a ${estudiante.nombre} de la lista?`} accion="Quitar de la lista" peligro
        texto={<p>Úselo solo si el nombre no era de este grupo. Si el estudiante dejó el curso, mejor márquelo como
          retirado: así se conserva lo que hizo en clase.</p>}
        alCerrar={() => setQuitar(false)}
        alAceptar={() => void alQuitar().catch((err) => (setQuitar(false), setError((err as Error).message)))} />
    )
  }

  return (
    <Dialogo titulo={titulo} alCerrar={alCerrar}>
      <form onSubmit={guardar}>
        {error && <Aviso error>{error}</Aviso>}
        <label className="campo"><span>Nombre</span>
          <input value={nombre} onChange={(e) => setNombre(e.target.value)} required maxLength={120} data-foco /></label>
        <label className="campo"><span>Carné <span className="ayuda">(opcional)</span></span>
          <input value={carne} onChange={(e) => setCarne(e.target.value)} maxLength={40} /></label>
        {estudiante && (
          <label className="casilla">
            <input type="checkbox" checked={retirado} onChange={(e) => setRetirado(e.target.checked)} />
            <span>Retirado: dejó el curso y no aparece en la lista del teléfono</span>
          </label>
        )}
        <div className="pie-dialogo">
          {alQuitar && (
            <button type="button" className="boton peligro" onClick={() => setQuitar(true)}>Quitar de la lista</button>
          )}
          <Botones>
            <button type="button" className="boton" onClick={alCerrar}>Cancelar</button>
            <button type="submit" className="boton principal" disabled={!nombre.trim()}>Guardar</button>
          </Botones>
        </div>
      </form>
    </Dialogo>
  )
}
