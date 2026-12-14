import { useEffect, useState } from 'react'
import { api, type Grupo, type PuntoDeAcceso, type Red } from './motor'
import { Botones } from './Botones'
import { Aviso, Dialogo } from './Dialogo'

const RED_PROPIA = 'crear'

/** Por dónde entran los estudiantes. Lo primero que se ofrece es crear la Wi-Fi del aula desde esta computadora
 *  (muchas escuelas no tienen Wi-Fi); después, las redes a las que ya está conectada. */
export function AbrirClase({ grupo, alCerrar }: { grupo: Grupo; alCerrar: () => void }) {
  const [redes, setRedes] = useState<Red[] | null>(null)
  const [punto, setPunto] = useState<PuntoDeAcceso | null>(null)
  const [eleccion, setEleccion] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [abriendo, setAbriendo] = useState(false)

  useEffect(() => {
    Promise.all([api<Red[]>('/redes'), api<PuntoDeAcceso>('/punto-de-acceso')])
      .then(([r, p]) => {
        // En desarrollo se puede probar en la misma computadora, sin abrir nada en la red.
        const todas = import.meta.env.DEV
          ? [...r, { interfaz: 'lo', ip: '127.0.0.1', tipo: 'cable' as const, descripcion: 'Solo esta computadora (para probar)' }]
          : r
        setRedes(todas)
        setPunto(p)
        setEleccion(p.puede ? RED_PROPIA : todas[0]?.ip ?? '')
      })
      .catch((e) => setError((e as Error).message))
  }, [])

  const abrir = async () => {
    setAbriendo(true)
    setError(null)
    try {
      await api('/clase/abrir', 'POST',
        eleccion === RED_PROPIA ? { grupo_id: grupo.id, crear_red: true } : { grupo_id: grupo.id, ip: eleccion })
      // El panel de la clase aparece solo: llega por el aviso en tiempo real.
    } catch (e) {
      setError((e as Error).message)
      setAbriendo(false)
    }
  }

  return (
    <Dialogo titulo={`Abrir la clase de ${grupo.nombre}`} alCerrar={alCerrar}>
      {error && <Aviso error>{error}</Aviso>}
      {redes && punto && (
        <fieldset className="opciones">
          <legend>¿Por dónde se conectan sus estudiantes?</legend>
          <label className={`opcion ${punto.puede ? '' : 'apagado'}`}>
            <input type="radio" name="red" value={RED_PROPIA} checked={eleccion === RED_PROPIA}
              onChange={() => setEleccion(RED_PROPIA)} disabled={!punto.puede} />
            <span>
              <strong>Crear la Wi-Fi del aula desde esta computadora</strong>
              <span className="ayuda bloque">
                {punto.puede
                  ? `Red «${punto.ssid}». Sirve aunque la escuela no tenga Wi-Fi. Hasta unos 25 teléfonos.`
                  : punto.motivo}
              </span>
              {punto.puede && punto.desconecta && eleccion === RED_PROPIA && (
                <span className="ayuda bloque atencion">
                  Esta computadora se desconectará de «{punto.desconecta}» mientras dure la clase.
                </span>
              )}
            </span>
          </label>
          {redes.map((r) => (
            <label key={r.ip} className="opcion">
              <input type="radio" name="red" value={r.ip} checked={eleccion === r.ip} onChange={() => setEleccion(r.ip)} />
              <span>
                {r.tipo === 'wifi' ? `Usar la Wi-Fi que ya hay (${r.interfaz})` : r.descripcion}
                <span className="ayuda"> · {r.ip}</span>
              </span>
            </label>
          ))}
          {redes.length === 0 && !punto.puede && (
            <Aviso>Esta computadora no está conectada a ninguna red. Conéctela a la Wi-Fi de la escuela o a un router.</Aviso>
          )}
        </fieldset>
      )}
      {(!redes || !punto) && !error && <p className="ayuda">Revisando las redes…</p>}
      <Botones>
        <button type="button" className="boton" onClick={alCerrar}>
          Cancelar
        </button>
        <button type="button" className="boton principal" onClick={abrir} disabled={!eleccion || abriendo}>
          {abriendo ? (eleccion === RED_PROPIA ? 'Creando la Wi-Fi…' : 'Abriendo…') : 'Abrir la clase'}
        </button>
      </Botones>
    </Dialogo>
  )
}
