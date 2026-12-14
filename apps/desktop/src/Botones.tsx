import type { ReactNode } from 'react'

/** Fila de botones de un diálogo. El orden lo pone el sistema (`data-os`): en Windows el principal va primero; en
 *  Linux (GNOME), al final. Aquí se escriben siempre en el orden «cancelar, principal». */
export function Botones({ children }: { children: ReactNode }) {
  return <div className="botones-dialogo">{children}</div>
}
