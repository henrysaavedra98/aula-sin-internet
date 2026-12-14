import { useCallback, useEffect, useState } from 'react'
import { api, useClase, type Grupo } from './motor'
import { GrupoVista } from './GrupoVista'
import { NuevoGrupo } from './NuevoGrupo'
import { PanelClase } from './PanelClase'
import { Archivados, Respaldos, WifiAula } from './Ajustes'
import { Bancos } from './Bancos'

type Vista = 'grupo' | 'nuevo' | 'wifi' | 'respaldos' | 'archivados' | 'preguntas'

export function App() {
  const clase = useClase()
  const [grupos, setGrupos] = useState<Grupo[] | null>(null)
  const [elegido, setElegido] = useState<string | null>(null)
  const [vista, setVista] = useState<Vista>('grupo')
  const nuevo = vista === 'nuevo'
  const setNuevo = (si: boolean) => setVista(si ? 'nuevo' : 'grupo')
  const [error, setError] = useState<string | null>(null)

  const cargar = useCallback(async () => {
    try {
      const g = await api<Grupo[]>('/grupos')
      setGrupos(g)
      setElegido((actual) => actual ?? g[0]?.id ?? null)
      setError(null)
    } catch (e) {
      setError((e as Error).message)
    }
  }, [])

  useEffect(() => {
    void cargar()
  }, [cargar])

  // Con una clase abierta, la pantalla es el panel de la clase.
  if (clase?.abierta) return <PanelClase clase={clase} />

  return (
    <div className="ventana">
      <nav className="lateral" aria-label="Grupos">
        <div className="marca">Aula sin internet</div>
        <h2 className="titulo-lateral">Grupos</h2>
        <ul className="grupos">
          {grupos?.map((g) => (
            <li key={g.id}>
              <button
                className={g.id === elegido && vista === 'grupo' ? 'actual' : ''}
                aria-current={g.id === elegido && vista === 'grupo' ? 'page' : undefined}
                onClick={() => (setNuevo(false), setElegido(g.id))}
              >
                <span className="nombre">{g.nombre}</span>
                <span className="detalle">
                  {g.estudiantes} {g.estudiantes === 1 ? 'estudiante' : 'estudiantes'}
                  {g.institucion ? ` · ${g.institucion}` : ''}
                </span>
              </button>
            </li>
          ))}
        </ul>
        <button className="boton" onClick={() => setNuevo(true)}>
          Nuevo grupo
        </button>
        <ul className="grupos abajo" aria-label="Más">
          {([['preguntas', 'Preguntas'], ['archivados', 'Grupos archivados'], ['wifi', 'Wi-Fi del aula'], ['respaldos', 'Respaldos']] as const).map(([v, t]) => (
            <li key={v}>
              <button className={vista === v ? 'actual' : ''} aria-current={vista === v ? 'page' : undefined}
                onClick={() => setVista(v)}>
                <span className="nombre">{t}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main className="contenido">
        {error && (
          <p className="aviso error" role="alert">
            {error}
          </p>
        )}
        {vista === 'preguntas' ? (
          <Bancos grupos={grupos ?? []} />
        ) : vista === 'wifi' ? (
          <WifiAula />
        ) : vista === 'respaldos' ? (
          <Respaldos />
        ) : vista === 'archivados' ? (
          <Archivados alCambiar={cargar} />
        ) : nuevo ? (
          <NuevoGrupo
            alCancelar={() => setNuevo(false)}
            alCrear={(g) => {
              setNuevo(false)
              setElegido(g.id)
              void cargar()
            }}
          />
        ) : elegido ? (
          grupos?.some((g) => g.id === elegido) ? (
            <GrupoVista key={elegido} grupoId={elegido} alCambiar={cargar} />
          ) : (
            <section className="vacio">
              <p>Elija un grupo de la lista.</p>
            </section>
          )
        ) : (
          grupos && (
            <section className="vacio">
              <h1>Empiece por un grupo</h1>
              <p>Cree un grupo y pegue la lista de sus estudiantes. Después podrá abrir la clase.</p>
              <button className="boton principal" onClick={() => setNuevo(true)}>
                Nuevo grupo
              </button>
            </section>
          )
        )}
      </main>
    </div>
  )
}
