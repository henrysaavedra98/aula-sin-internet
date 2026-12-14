import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { Proyector } from './Proyector'
import { marcarSistema } from './escritorio'
import './estilos.css'

marcarSistema()
const esProyector = location.hash === '#proyector'
createRoot(document.getElementById('raiz')!).render(<StrictMode>{esProyector ? <Proyector /> : <App />}</StrictMode>)
