import { useEffect, useState } from 'react'
import { api, type Clase, type Dispositivo, type PuntoDiagnostico } from './motor'
import { abrirProyector } from './escritorio'
import { Aviso, Confirmar, Dialogo } from './Dialogo'
import { Botones } from './Botones'
import { AsistenciaEnClase } from './Asistencia'
import { Anonimas, PreguntasEnClase } from './EnVivo'

type Abierta = Extract<Clase, { abierta: true }>

const ESTADO: Record<Dispositivo['estado'], string> = {
  activo: 'En la clase',
  pendiente: 'Espera su aprobación',
  liberado: 'Debe volver a elegir',
  expulsado: 'Sin acceso',
}
const MINUTOS_SIN_NADIE = 2

export function PanelClase({ clase }: { clase: Abierta }) {
  const [error, setError] = useState<string | null>(null)
  const [cerrando, setCerrando] = useState(false)
  const [confirmarCierre, setConfirmarCierre] = useState(false)
  const [corrigiendo, setCorrigiendo] = useState<Dispositivo | null>(null)
  const [diagnostico, setDiagnostico] = useState<PuntoDiagnostico[] | null>(null)
  const [nadieAun, setNadieAun] = useState(false)
  const [pestana, setPestana] = useState<'asistencia' | 'preguntas' | 'anonimas' | 'telefonos'>('asistencia')

  // Si pasan unos minutos y no llega ningún teléfono, se ofrece la ayuda para revisar la red.
  useEffect(() => {
    if (clase.llegaron > 0) {
      setNadieAun(false)
      return
    }
    const falta = Date.parse(clase.abierta_en) + MINUTOS_SIN_NADIE * 60_000 - Date.now()
    const t = window.setTimeout(() => setNadieAun(true), Math.max(0, falta))
    return () => window.clearTimeout(t)
  }, [clase.llegaron, clase.abierta_en])

  const hacer = async (ruta: string, cuerpo?: unknown) => {
    setError(null)
    try {
      await api(ruta, 'POST', cuerpo)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const cerrar = async () => {
    setConfirmarCierre(false)
    setCerrando(true)
    await hacer('/clase/cerrar')
    setCerrando(false)
  }
  const revisarRed = async () => {
    try {
      setDiagnostico(await api<PuntoDiagnostico[]>('/clase/diagnostico'))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const pendientes = clase.dispositivos.filter((d) => d.estado === 'pendiente')
  const nuevas = clase.en_vivo.anonimas.filter((a) => a.estado === 'nueva').length
  const noEntendi = clase.en_vivo.no_entendi
  const otros = clase.dispositivos.filter((d) => d.estado !== 'pendiente')
  const direccion = clase.url.replace(/^http:\/\//, '').replace(/\/$/, '')

  return (
    <div className="clase">
      <header className="barra-clase">
        <div>
          <h1>{clase.grupo.nombre}</h1>
          <p>
            Clase abierta
            {clase.wifi ? ` · Wi-Fi del aula «${clase.wifi.ssid}»` : ''} · los estudiantes entran por {clase.url}
          </p>
        </div>
        <div className="acciones">
          <span className={`no-entendi-docente ${noEntendi ? 'hay' : ''}`} role="status" aria-live="polite"
            title="Cuántos tocaron «No entendí» en los últimos 2 minutos. No se sabe quién.">
            No entendí: <strong>{noEntendi}</strong>
          </span>
          {clase.en_vivo.pantalla !== 'entrada' && (
            <button className="boton" onClick={() => void api('/clase/pantalla', 'POST', { pantalla: 'entrada' })}
              title="El proyector vuelve a mostrar cómo entrar a la clase">
              Quitar del proyector
            </button>
          )}
          <button className="boton" onClick={() => void abrirProyector()}>
            Mostrar en el proyector
          </button>
          <button className="boton peligro" onClick={() => setConfirmarCierre(true)} disabled={cerrando}>
            {cerrando ? 'Cerrando…' : 'Cerrar la clase'}
          </button>
        </div>
      </header>
      {error && <Aviso error>{error}</Aviso>}
      {clase.aviso_red && <Aviso error={clase.aviso_red.includes('no se pudo')}>{clase.aviso_red}</Aviso>}
      {nadieAun && (
        <div className="aviso">
          <p>Todavía no ha llegado ningún teléfono.</p>
          <button className="boton" onClick={revisarRed}>¿Qué puede estar pasando?</button>
        </div>
      )}
      <div className="columnas">
        <section className="hoja entrada" aria-labelledby="t-entrada">
          <h2 id="t-entrada">Entrada</h2>
          {clase.wifi && (
            <div className="paso-entrada">
              <h3>1. Conectarse a la Wi-Fi</h3>
              <img className="qr chico" src={clase.wifi.qr}
                alt={`Código QR de la Wi-Fi del aula: red ${clase.wifi.ssid}, clave ${clase.wifi.clave}`} />
              <p className="datos-wifi">
                Red <strong>{clase.wifi.ssid}</strong> · clave <strong className="cifras">{clase.wifi.clave}</strong>
              </p>
            </div>
          )}
          <div className="paso-entrada">
            {clase.wifi && <h3>2. Abrir la clase</h3>}
            <img className={`qr ${clase.wifi ? 'chico' : ''}`} src={clase.qr} alt={`Código QR para entrar a la clase: ${direccion}`} />
            <p className="direccion">{direccion}</p>
          </div>
          <p className="ayuda">Pruebe primero con su propio teléfono: si la página abre, la red funciona.</p>
          <button className="boton enlace" onClick={revisarRed}>¿No entran los teléfonos?</button>
        </section>
        <section className="hoja">
          <div className="pestanas" role="tablist" aria-label="Panel de la clase">
            <button role="tab" id="p-asistencia" aria-selected={pestana === 'asistencia'} aria-controls="c-asistencia"
              onClick={() => setPestana('asistencia')}>
              Asistencia
              {clase.asistencia?.abierta && <span className="punto-vivo" aria-label="(pasando lista)" />}
            </button>
            <button role="tab" id="p-preguntas" aria-selected={pestana === 'preguntas'} aria-controls="c-preguntas"
              onClick={() => setPestana('preguntas')}>
              Preguntas
              {clase.en_vivo.lanzamiento?.abierta && <span className="punto-vivo" aria-label="(pregunta abierta)" />}
            </button>
            <button role="tab" id="p-anonimas" aria-selected={pestana === 'anonimas'} aria-controls="c-anonimas"
              onClick={() => setPestana('anonimas')}>
              Anónimas
              {nuevas > 0 && <span className="insignia" aria-label={`${nuevas} nuevas`}>{nuevas}</span>}
            </button>
            <button role="tab" id="p-telefonos" aria-selected={pestana === 'telefonos'} aria-controls="c-telefonos"
              onClick={() => setPestana('telefonos')}>
              Teléfonos{' '}
              <span className="contador" aria-live="polite">
                {clase.conectados} {clase.conectados === 1 ? 'conectado' : 'conectados'} de {clase.grupo.estudiantes}
              </span>
              {pendientes.length > 0 && <span className="insignia">{pendientes.length}</span>}
            </button>
          </div>
          {pestana === 'asistencia' && (
            <div role="tabpanel" id="c-asistencia" aria-labelledby="p-asistencia">
              <AsistenciaEnClase claseId={clase.id} asistencia={clase.asistencia} total={clase.grupo.estudiantes} />
            </div>
          )}
          {pestana === 'preguntas' && (
            <div role="tabpanel" id="c-preguntas" aria-labelledby="p-preguntas">
              <PreguntasEnClase grupoId={clase.grupo.id} vivo={clase.en_vivo} />
            </div>
          )}
          {pestana === 'anonimas' && (
            <div role="tabpanel" id="c-anonimas" aria-labelledby="p-anonimas">
              <Anonimas vivo={clase.en_vivo} />
            </div>
          )}
          {pestana === 'telefonos' && (
          <div role="tabpanel" id="c-telefonos" aria-labelledby="p-telefonos">
          {pendientes.length > 0 && (
            <div className="pendientes" role="region" aria-label="Teléfonos que esperan su aprobación">
              {pendientes.map((d) => (
                <div key={d.id} className="pendiente">
                  <p>
                    Un teléfono nuevo ({d.descripcion}) dice ser <strong>{d.estudiante_nombre}</strong>, que ya entró
                    desde otro teléfono.
                  </p>
                  <div className="botones-fila">
                    <button className="boton" onClick={() => hacer(`/dispositivos/${d.id}/rechazar`)}
                      aria-label={`No es ${d.estudiante_nombre}: devolverlo a la lista`}>
                      No es esa persona
                    </button>
                    <button className="boton principal" onClick={() => hacer(`/dispositivos/${d.id}/aprobar`)}
                      aria-label={`Sí, cambió de teléfono: aprobar a ${d.estudiante_nombre}`}>
                      Sí, cambió de teléfono
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          {otros.length === 0 ? (
            <p className="ayuda">Todavía no entra nadie. Muestre el código QR en el proyector.</p>
          ) : (
            <table className="tabla">
              <caption className="sr">Teléfonos del grupo</caption>
              <thead>
                <tr>
                  <th scope="col">Estudiante</th>
                  <th scope="col">Teléfono</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="sr">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {otros.map((d) => (
                  <tr key={d.id} className={d.conectado ? '' : 'desconectado'}>
                    <td>{d.estudiante_nombre ?? '—'}</td>
                    <td className="ayuda">{d.descripcion}</td>
                    <td>
                      <span className={`estado ${d.conectado ? 'en-linea' : ''}`}>
                        {d.estado === 'activo' && !d.conectado ? 'Se desconectó' : ESTADO[d.estado]}
                      </span>
                    </td>
                    <td className="botones-fila derecha">
                      {d.estado === 'activo' && (
                        <>
                          <button className="boton chico" onClick={() => setCorrigiendo(d)}
                            aria-label={`Es de otro estudiante: corregir el teléfono de ${d.estudiante_nombre}`}>
                            Es de otro estudiante
                          </button>
                          <button className="boton chico" onClick={() => hacer(`/dispositivos/${d.id}/desvincular`)}
                            aria-label={`Que vuelva a elegir su nombre, ${d.estudiante_nombre}`}>
                            Que vuelva a elegir
                          </button>
                          <button className="boton chico peligro" onClick={() => hacer(`/dispositivos/${d.id}/expulsar`)}
                            aria-label={`Quitar el acceso, ${d.estudiante_nombre}`}>
                            Quitar el acceso
                          </button>
                        </>
                      )}
                      {d.estado === 'expulsado' && (
                        <button className="boton chico" onClick={() => hacer(`/dispositivos/${d.id}/readmitir`)}
                          aria-label={`Devolver el acceso, ${d.descripcion}`}>
                          Devolver el acceso
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          </div>
          )}
        </section>
      </div>

      {confirmarCierre && (
        <Confirmar titulo="¿Cerrar la clase?" accion="Cerrar la clase" peligro
          texto={<p>Los teléfonos verán «La clase terminó» y nadie podrá entrar hasta que abra otra clase.
            {clase.wifi ? ' La Wi-Fi del aula se apaga.' : ''}</p>}
          alCerrar={() => setConfirmarCierre(false)} alAceptar={() => void cerrar()} />
      )}
      {corrigiendo && (
        <Corregir dispositivo={corrigiendo} grupoId={clase.grupo.id} alCerrar={() => setCorrigiendo(null)}
          alElegir={(id) => (setCorrigiendo(null), void hacer(`/dispositivos/${corrigiendo.id}/corregir`, { estudiante_id: id }))} />
      )}
      {diagnostico && (
        <Dialogo titulo="¿No entran los teléfonos? Revise esto" ancho="ancho" alCerrar={() => setDiagnostico(null)}>
          <ol className="diagnostico">
            {diagnostico.map((p) => (
              <li key={p.titulo} className={p.nivel}>
                <strong>{p.titulo}</strong>
                <p>{p.texto}</p>
              </li>
            ))}
          </ol>
          <Botones>
            <button type="button" className="boton principal" onClick={() => setDiagnostico(null)}>Entendido</button>
          </Botones>
        </Dialogo>
      )}
    </div>
  )
}

function Corregir({ dispositivo, grupoId, alElegir, alCerrar }: {
  dispositivo: Dispositivo
  grupoId: string
  alElegir: (estudianteId: string) => void
  alCerrar: () => void
}) {
  const [lista, setLista] = useState<{ id: string; nombre: string; retirado: number }[]>([])
  const [elegido, setElegido] = useState('')
  useEffect(() => {
    api<{ lista: { id: string; nombre: string; retirado: number }[] }>(`/grupos/${grupoId}`)
      .then((g) => setLista(g.lista.filter((e) => !e.retirado && e.id !== dispositivo.estudiante_id)))
      .catch(() => undefined)
  }, [grupoId, dispositivo.estudiante_id])
  return (
    <Dialogo titulo="¿De quién es este teléfono?" alCerrar={alCerrar}>
      <p>
        Entró como <strong>{dispositivo.estudiante_nombre}</strong> ({dispositivo.descripcion}). Elija a quién
        pertenece en realidad. Si ese estudiante tenía otro teléfono, ese tendrá que volver a elegir.
      </p>
      <label className="campo">
        <span>Estudiante</span>
        <select value={elegido} onChange={(e) => setElegido(e.target.value)} data-foco>
          <option value="">Elija un nombre…</option>
          {lista.map((e) => (
            <option key={e.id} value={e.id}>{e.nombre}</option>
          ))}
        </select>
      </label>
      <Botones>
        <button type="button" className="boton" onClick={alCerrar}>Cancelar</button>
        <button type="button" className="boton principal" disabled={!elegido} onClick={() => alElegir(elegido)}>
          Corregir
        </button>
      </Botones>
    </Dialogo>
  )
}
