import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, type Grupo, type PuntoDeAcceso, type Respaldo } from './motor'
import { Aviso, Confirmar } from './Dialogo'

/** Nombre y clave de la Wi-Fi que crea la computadora. */
export function WifiAula() {
  const [punto, setPunto] = useState<PuntoDeAcceso | null>(null)
  const [ssid, setSsid] = useState('')
  const [clave, setClave] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState(false)

  useEffect(() => {
    api<PuntoDeAcceso>('/punto-de-acceso')
      .then((p) => (setPunto(p), setSsid(p.ssid), setClave(p.clave)))
      .catch((e) => setError((e as Error).message))
  }, [])

  const guardar = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setHecho(false)
    try {
      await api('/punto-de-acceso', 'PUT', { ssid, clave })
      setHecho(true)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <form className="hoja estrecha" onSubmit={guardar} aria-labelledby="t-wifi">
      <h1 id="t-wifi">Wi-Fi del aula</h1>
      <p>
        Para las escuelas sin Wi-Fi, la computadora crea su propia red al abrir la clase y la apaga al cerrarla. Los
        teléfonos que ya se conectaron una vez se conectan solos las clases siguientes, mientras no cambie el nombre ni
        la clave.
      </p>
      {punto && !punto.puede && <Aviso>{punto.motivo}</Aviso>}
      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>Guardado. Los teléfonos tendrán que conectarse otra vez con los datos nuevos.</Aviso>}
      <label className="campo"><span>Nombre de la red</span>
        <input value={ssid} onChange={(e) => (setSsid(e.target.value), setHecho(false))} maxLength={32} required /></label>
      <label className="campo"><span>Clave</span>
        <span className="ayuda">De 8 letras o números en adelante. Se muestra en el proyector al abrir la clase.</span>
        <input value={clave} onChange={(e) => (setClave(e.target.value), setHecho(false))} maxLength={63} required
          className="cifras" spellCheck={false} /></label>
      <div className="botones-dialogo">
        <button type="submit" className="boton principal">Guardar</button>
      </div>
    </form>
  )
}

/** Respaldos: copia de todos los datos en un archivo .zip, y volver a uno. */
export function Respaldos() {
  const [datos, setDatos] = useState<{ carpeta: string; respaldos: Respaldo[] } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const [restaurar, setRestaurar] = useState<Respaldo | null>(null)

  const cargar = useCallback(() => {
    api<{ carpeta: string; respaldos: Respaldo[] }>('/respaldos').then(setDatos).catch((e) => setError((e as Error).message))
  }, [])
  useEffect(cargar, [cargar])

  const crear = async () => {
    setError(null)
    try {
      const r = await api<Respaldo>('/respaldos', 'POST')
      setHecho(`Respaldo guardado: ${r.nombre}`)
      cargar()
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const volver = async (r: Respaldo) => {
    setRestaurar(null)
    setError(null)
    try {
      const res = await api<{ copia_de_lo_anterior: string }>('/respaldos/restaurar', 'POST', { nombre: r.nombre })
      setHecho(`Listo: los datos son los del ${fecha(r.creado)}. Lo que había antes quedó en «${res.copia_de_lo_anterior}».`)
      cargar()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <section className="hoja estrecha" aria-labelledby="t-respaldos">
      <h1 id="t-respaldos">Respaldos</h1>
      <p>Un respaldo es una copia de todos sus grupos y de lo que pasó en sus clases. Guárdelo también en una memoria USB.</p>
      {error && <Aviso error>{error}</Aviso>}
      {hecho && <Aviso>{hecho}</Aviso>}
      <div className="botones-fila">
        <button className="boton principal" onClick={crear}>Hacer un respaldo ahora</button>
      </div>
      {datos && (
        <>
          <p className="ayuda">Los respaldos están en la carpeta <span className="ruta">{datos.carpeta}</span></p>
          {datos.respaldos.length === 0 ? (
            <p className="ayuda">Todavía no hay respaldos.</p>
          ) : (
            <table className="tabla">
              <caption className="sr">Respaldos guardados</caption>
              <thead>
                <tr>
                  <th scope="col">Fecha</th>
                  <th scope="col">Tamaño</th>
                  <th scope="col"><span className="sr">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {datos.respaldos.map((r) => (
                  <tr key={r.nombre}>
                    <td>
                      {fecha(r.creado)}
                      {r.antes_de_restaurar && <span className="ayuda"> · copia automática antes de restaurar</span>}
                    </td>
                    <td className="cifras">{(r.bytes / 1024).toLocaleString('es', { maximumFractionDigits: 0 })} KB</td>
                    <td className="derecha">
                      <button className="boton chico" onClick={() => setRestaurar(r)}
                        aria-label={`Volver a este respaldo, ${fecha(r.creado)}`}>
                        Volver a este respaldo
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
      {restaurar && (
        <Confirmar titulo="¿Volver a este respaldo?" accion="Volver a este respaldo" peligro
          texto={<p>Todos los datos pasan a ser los del {fecha(restaurar.creado)}. Lo que hizo después se pierde, pero
            antes la app guarda una copia de lo que hay ahora, por si se equivocó.</p>}
          alCerrar={() => setRestaurar(null)} alAceptar={() => void volver(restaurar)} />
      )}
    </section>
  )
}

/** Grupos archivados, para volver a usarlos. */
export function Archivados({ alCambiar }: { alCambiar: () => void }) {
  const [grupos, setGrupos] = useState<Grupo[] | null>(null)
  const cargar = useCallback(() => {
    api<Grupo[]>('/grupos?archivados=true').then(setGrupos).catch(() => setGrupos([]))
  }, [])
  useEffect(cargar, [cargar])
  return (
    <section className="hoja estrecha" aria-labelledby="t-archivados">
      <h1 id="t-archivados">Grupos archivados</h1>
      {grupos?.length === 0 && <p className="ayuda">No hay grupos archivados.</p>}
      <ul className="lista-simple">
        {grupos?.map((g) => (
          <li key={g.id}>
            <span>
              <strong>{g.nombre}</strong>
              <span className="ayuda"> · {g.estudiantes} estudiantes{g.institucion ? ` · ${g.institucion}` : ''}</span>
            </span>
            <button className="boton chico" aria-label={`Sacar del archivo, ${g.nombre}`}
              onClick={async () => {
                await api(`/grupos/${g.id}/archivar`, 'POST', { archivado: false })
                cargar()
                alCambiar()
              }}>
              Sacar del archivo
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

function fecha(iso: string): string {
  return new Date(iso).toLocaleString('es', { dateStyle: 'long', timeStyle: 'short' })
}
