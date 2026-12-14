import { useEffect, useRef, type ReactNode } from 'react'
import { Botones } from './Botones'

/** Diálogo modal del sistema (`<dialog>`): Esc lo cierra y el foco queda dentro. */
export function Dialogo({ titulo, children, alCerrar, ancho }: {
  titulo: string
  children: ReactNode
  alCerrar: () => void
  ancho?: 'normal' | 'ancho'
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    ref.current?.showModal()
    // Con el diálogo cerrado no se puede dar foco adentro: el campo marcado con data-foco lo recibe al abrirse.
    ref.current?.querySelector<HTMLElement>('[data-foco]')?.focus()
  }, [])
  return (
    <dialog ref={ref} className={`dialogo ${ancho === 'ancho' ? 'ancho' : ''}`} aria-label={titulo}
      onCancel={(e) => (e.preventDefault(), alCerrar())}>
      <h2>{titulo}</h2>
      {children}
    </dialog>
  )
}

/** Pregunta antes de algo que no se deshace fácil. */
export function Confirmar({ titulo, texto, accion, peligro, alAceptar, alCerrar }: {
  titulo: string
  texto: ReactNode
  accion: string
  peligro?: boolean
  alAceptar: () => void
  alCerrar: () => void
}) {
  return (
    <Dialogo titulo={titulo} alCerrar={alCerrar}>
      <div className="texto-dialogo">{texto}</div>
      <Botones>
        <button type="button" className="boton" onClick={alCerrar} data-foco>
          Cancelar
        </button>
        <button type="button" className={`boton ${peligro ? 'peligro-lleno' : 'principal'}`} onClick={alAceptar}>
          {accion}
        </button>
      </Botones>
    </Dialogo>
  )
}

export function Aviso({ error, children }: { error?: boolean; children: ReactNode }) {
  return (
    <p className={`aviso ${error ? 'error' : ''}`} role={error ? 'alert' : 'status'}>
      {children}
    </p>
  )
}
