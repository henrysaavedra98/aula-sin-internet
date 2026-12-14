import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Puerto 1430 (no el 1420 de siempre) para poder tener abierto Asistente Docente en desarrollo al mismo tiempo.
export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: { port: 1430, strictPort: true },
  build: { target: ['es2022', 'chrome105', 'safari15'] },
})
