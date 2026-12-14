import { useState, type FormEvent } from 'react'
import { api, type Grupo } from './motor'
import { Botones } from './Botones'
import { Aviso } from './Dialogo'
import { ImportarLista } from './ImportarLista'

type Fila = { nombre: string; carne: string | null }

/** Crear un grupo: con la lista de un archivo de Excel o CSV, o pegando los nombres (uno por línea). */
export function NuevoGrupo({ alCancelar, alCrear }: { alCancelar: () => void; alCrear: (g: Grupo) => void }) {
  const [nombre, setNombre] = useState('')
  const [asignatura, setAsignatura] = useState('')
  const [institucion, setInstitucion] = useState('')
  const [lista, setLista] = useState('')
  const [importados, setImportados] = useState<Fila[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)
  const estudiantes: Fila[] = importados ?? lista.split('\n').map((l) => l.trim()).filter(Boolean).map((n) => ({ nombre: n, carne: null }))

  const guardar = async (e: FormEvent) => {
    e.preventDefault()
    setGuardando(true)
    try {
      alCrear(await api<Grupo>('/grupos', 'POST', { nombre, asignatura, institucion, estudiantes }))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setGuardando(false)
    }
  }

  return (
    <form className="hoja" onSubmit={guardar} aria-labelledby="t-nuevo">
      <h1 id="t-nuevo">Nuevo grupo</h1>
      {error && <Aviso error>{error}</Aviso>}
      <label className="campo">
        <span>Nombre del grupo</span>
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} required maxLength={120}
          placeholder="Por ejemplo: Taller de Algoritmos · G2" autoFocus />
      </label>
      <div className="dos">
        <label className="campo">
          <span>Asignatura</span>
          <input value={asignatura} onChange={(e) => setAsignatura(e.target.value)} maxLength={120} />
        </label>
        <label className="campo">
          <span>Institución</span>
          <input value={institucion} onChange={(e) => setInstitucion(e.target.value)} maxLength={120} />
        </label>
      </div>

      <fieldset className="campo sin-borde">
        <legend>Estudiantes</legend>
        {importados ? (
          <div className="importados">
            <p>
              {importados.length} {importados.length === 1 ? 'estudiante leído' : 'estudiantes leídos'} del archivo:{' '}
              {importados.slice(0, 3).map((e) => e.nombre).join(', ')}
              {importados.length > 3 ? '…' : ''}
            </p>
            <button type="button" className="boton" onClick={() => setImportados(null)}>
              Quitar y escribir a mano
            </button>
          </div>
        ) : (
          <>
            <div className="botones-fila">
              <ImportarLista alImportar={(e) => setImportados(e)} />
            </div>
            <label className="campo">
              <span className="ayuda">O pegue los nombres aquí, uno por línea:</span>
              <textarea value={lista} onChange={(e) => setLista(e.target.value)} rows={8} />
            </label>
          </>
        )}
      </fieldset>
      <p className="ayuda" aria-live="polite">
        {estudiantes.length === 0 ? 'Todavía no hay estudiantes.' : `${estudiantes.length} ${estudiantes.length === 1 ? 'estudiante' : 'estudiantes'}.`}
      </p>
      <Botones>
        <button type="button" className="boton" onClick={alCancelar}>
          Cancelar
        </button>
        <button type="submit" className="boton principal" disabled={guardando || !nombre.trim()}>
          {guardando ? 'Guardando…' : 'Crear grupo'}
        </button>
      </Botones>
    </form>
  )
}
