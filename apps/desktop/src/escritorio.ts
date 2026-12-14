// Comportamiento de aplicación de escritorio, no de página web.

/** `<html data-os>`: los estilos ajustan letra, controles y orden de botones a Windows o a Linux. */
export function marcarSistema() {
  const agente = navigator.userAgent.toLowerCase()
  document.documentElement.dataset.os = agente.includes('windows') ? 'windows' : 'linux'
  // Sin el menú contextual del navegador, salvo en los campos de texto (copiar y pegar).
  document.addEventListener('contextmenu', (e) => {
    const t = e.target as HTMLElement
    if (!t.closest('input, textarea, [contenteditable="true"]')) e.preventDefault()
  })
}

export const enTauri = () => '__TAURI_INTERNALS__' in window

/** Abre la ventana del proyector (en Tauri, una ventana propia; en el navegador de desarrollo, otra pestaña). */
export async function abrirProyector() {
  if (enTauri()) {
    const { WebviewWindow } = await import('@tauri-apps/api/webviewWindow')
    const existente = await WebviewWindow.getByLabel('proyector')
    if (existente) {
      await existente.setFocus()
      return
    }
    new WebviewWindow('proyector', {
      url: `index.html${location.search}#proyector`,
      title: 'Proyector · Aula sin internet',
      width: 1024,
      height: 720,
    })
  } else {
    window.open(`${location.pathname}${location.search}#proyector`, 'proyector')
  }
}
