import { defineConfig } from 'vite'
import preact from '@preact/preset-vite'

// La página la sirve el motor desde aula_motor/estudiante_web. Se compila para los navegadores más viejos que se
// prueban (Android 8 con Chrome 80, iOS 14): ver la sección 1 del SRS.
export default defineConfig({
  plugins: [preact()],
  build: {
    target: ['es2017', 'chrome80', 'safari14'],
    outDir: '../../motor/aula_motor/estudiante_web',
    emptyOutDir: true,
    modulePreload: { polyfill: false },
    cssCodeSplit: false,
    reportCompressedSize: true,
  },
  server: {
    port: 5180,
    // En desarrollo, las rutas /e/ van al servidor de estudiantes de una clase abierta en esta computadora.
    proxy: { '/e': { target: 'http://127.0.0.1:8800', ws: true } },
  },
})
