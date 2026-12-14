import { useRef, useState } from 'react'
import { api, leerArchivo, type VistaPrevia } from './motor'
import { Dialogo, Aviso } from './Dialogo'
import { Botones } from './Botones'

const COLUMNA: Record<string, string> = { carne: 'carné', nombre: 'nombre', apellidos: 'apellidos', nombres: 'nombres' }
const ESTADO = { nuevo: 'Se agrega', repetido: 'Repetido en el archivo', ya_esta: 'Ya está en el grupo' }

/** Botón «Importar de Excel o CSV»: elige el archivo, muestra la vista previa y devuelve los nuevos. */
export function ImportarLista({ grupoId, alImportar, texto = 'Importar de Excel o CSV' }: {
  grupoId?: string
  alImportar: (estudiantes: { nombre: string; carne: string | null }[]) => Promise<void> | void
  texto?: string
}) {
  const entrada = useRef<HTMLInputElement>(null)
  const [vista, setVista] = useState<(VistaPrevia & { archivo: string }) | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)

  const elegido = async (archivo: File | undefined) => {
    if (!archivo) return
    setError(null)
    try {
      const contenido = await leerArchivo(archivo)
      const v = await api<VistaPrevia>('/importar/vista-previa', 'POST', {
        nombre_archivo: archivo.name, contenido, grupo_id: grupoId,
      })
      setVista({ ...v, archivo: archivo.name })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      if (entrada.current) entrada.current.value = ''
    }
  }

  const aceptar = async () => {
    if (!vista) return
    setGuardando(true)
    try {
      await alImportar(vista.estudiantes.filter((e) => e.estado === 'nuevo').map(({ nombre, carne }) => ({ nombre, carne })))
      setVista(null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setGuardando(false)
    }
  }

  return (
    <>
      <button type="button" className="boton" onClick={() => entrada.current?.click()}>
        {texto}
      </button>
      <input ref={entrada} type="file" hidden accept=".xlsx,.csv,.txt,.tsv,.xls"
        onChange={(e) => void elegido(e.target.files?.[0])} />
      {error && !vista && <Aviso error>{error}</Aviso>}
      {vista && (
        <Dialogo titulo={`Lista de «${vista.archivo}»`} ancho="ancho" alCerrar={() => setVista(null)}>
          <p className="ayuda">
            Se leyó de las columnas: {Object.entries(vista.columnas).map(([k, v]) => `«${v}» como ${COLUMNA[k] ?? k}`).join(', ')}.
          </p>
          {vista.avisos.map((a) => (
            <Aviso key={a}>{a}</Aviso>
          ))}
          {error && <Aviso error>{error}</Aviso>}
          <div className="tabla-desplazable">
            <table className="tabla">
              <caption className="sr">Estudiantes del archivo</caption>
              <thead>
                <tr>
                  <th scope="col" className="num">N.º</th>
                  <th scope="col">Carné</th>
                  <th scope="col">Nombre</th>
                  <th scope="col">Qué pasa</th>
                </tr>
              </thead>
              <tbody>
                {vista.estudiantes.map((e, i) => (
                  <tr key={i} className={e.estado === 'nuevo' ? '' : 'apagado'}>
                    <td className="num">{i + 1}</td>
                    <td>{e.carne ?? '—'}</td>
                    <td>{e.nombre}</td>
                    <td>{ESTADO[e.estado]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Botones>
            <button type="button" className="boton" onClick={() => setVista(null)}>
              Cancelar
            </button>
            <button type="button" className="boton principal" onClick={aceptar} disabled={guardando || vista.nuevos === 0}>
              {vista.nuevos === 0 ? 'No hay nadie nuevo' : `Agregar ${vista.nuevos} ${vista.nuevos === 1 ? 'estudiante' : 'estudiantes'}`}
            </button>
          </Botones>
        </Dialogo>
      )}
    </>
  )
}
