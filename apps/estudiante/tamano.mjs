// Revisa que la página del estudiante compilada pese menos de 60 KB comprimida (SRS, R-8).
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { gzipSync } from 'node:zlib'

const LIMITE = 60 * 1024
const raiz = new URL('../../motor/aula_motor/estudiante_web/', import.meta.url).pathname
let total = 0
const recorrer = (d) => {
  for (const n of readdirSync(d)) {
    const p = join(d, n)
    if (statSync(p).isDirectory()) recorrer(p)
    else total += gzipSync(readFileSync(p), { level: 9 }).length
  }
}
recorrer(raiz)
const kb = (total / 1024).toFixed(1)
if (total > LIMITE) {
  console.error(`La página del estudiante pesa ${kb} KB comprimida: el límite es 60 KB.`)
  process.exit(1)
}
console.log(`Página del estudiante: ${kb} KB comprimida (límite 60 KB).`)
