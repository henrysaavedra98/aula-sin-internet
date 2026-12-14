import { useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { Conexion, type Estado, type Marca, type Red } from './conexion'
import { BarraAnonima, PreguntaEnVivo } from './preguntas'

/** El QR de asistencia del proyector abre la página con ?c=CÓDIGO. Se lee una vez y se quita de la dirección. */
const codigoDelQr = (() => {
  const c = new URLSearchParams(location.search).get('c')
  if (c) history.replaceState(null, '', location.pathname)
  return c && /^[A-Za-z0-9]{4}$/.test(c) ? c : null
})()

/** Para buscar sin tildes ni mayúsculas: «perez» encuentra «Pérez». */
function plano(texto: string): string {
  return texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
}

export function App() {
  const [estado, setEstado] = useState<Estado | null>(null)
  const [red, setRed] = useState<Red>('conectado')
  const conexion = useRef<Conexion | null>(null)

  useEffect(() => {
    const c = new Conexion(setEstado, setRed)
    conexion.current = c
    void c.revisar(true)
  }, [])

  if (!estado) {
    return red === 'sin-red' ? <SinRed /> : <p class="cargando">Cargando la clase…</p>
  }
  if (!estado.clase) return <Terminada />

  const yo = estado.yo?.estado ?? 'nuevo'
  return (
    <>
      <header class="barra">
        <span class="grupo">{estado.clase.grupo}</span>
        <EstadoRed red={red} />
      </header>
      <main>
        {yo === 'nuevo' && <Elegir lista={estado.lista ?? []} conexion={conexion.current!} />}
        {yo === 'pendiente' && <Pendiente nombre={estado.yo?.nombre} />}
        {yo === 'activo' && (
          <>
            {estado.pregunta && <PreguntaEnVivo p={estado.pregunta} conexion={conexion.current!} />}
            {estado.asistencia && <Asistencia {...estado.asistencia} conexion={conexion.current!} />}
            <Dentro nombre={estado.yo?.nombre ?? ''} enPregunta={Boolean(estado.pregunta)} />
            <BarraAnonima conexion={conexion.current!} />
          </>
        )}
        {yo === 'expulsado' && <Expulsado />}
      </main>
    </>
  )
}

function EstadoRed({ red }: { red: Red }) {
  const texto = red === 'conectado' ? 'Conectado' : 'Reconectando…'
  return (
    <span class={`red red-${red}`} role="status" aria-live="polite">
      <span class="punto" aria-hidden="true" />
      {texto}
    </span>
  )
}

function Elegir({ lista, conexion }: { lista: { id: string; nombre: string }[]; conexion: Conexion }) {
  const [busca, setBusca] = useState('')
  const [elegido, setElegido] = useState<{ id: string; nombre: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const visibles = useMemo(() => {
    const b = plano(busca.trim())
    return b ? lista.filter((e) => plano(e.nombre).includes(b)) : lista
  }, [busca, lista])

  if (elegido) {
    const confirmar = async () => {
      setEnviando(true)
      const e = await conexion.elegir(elegido.id)
      setEnviando(false)
      if (e) {
        setError(e)
        setElegido(null)
      }
    }
    return (
      <section class="hoja" aria-labelledby="t-confirmar">
        <h1 id="t-confirmar">¿Usted es {elegido.nombre}?</h1>
        <p>Este teléfono quedará guardado con su nombre. Elija solo el suyo.</p>
        <div class="botones">
          <button class="principal" onClick={confirmar} disabled={enviando}>
            {enviando ? 'Guardando…' : 'Sí, soy yo'}
          </button>
          <button class="secundario" onClick={() => setElegido(null)} disabled={enviando}>
            No, volver a la lista
          </button>
        </div>
      </section>
    )
  }

  return (
    <section aria-labelledby="t-elegir">
      <h1 id="t-elegir">Busque su nombre</h1>
      <p class="ayuda">Tóquelo una sola vez. Este teléfono quedará guardado con su nombre.</p>
      {error && (
        <p class="aviso" role="alert">
          {error}
        </p>
      )}
      <label class="buscar">
        <span>Buscar</span>
        <input
          type="search"
          value={busca}
          onInput={(e) => setBusca((e.target as HTMLInputElement).value)}
          autocomplete="off"
          autocapitalize="words"
          enterKeyHint="search"
          placeholder="Escriba parte de su nombre"
        />
      </label>
      <ul class="lista">
        {visibles.map((e) => (
          <li key={e.id}>
            <button onClick={() => (setError(null), setElegido(e))}>{e.nombre}</button>
          </li>
        ))}
      </ul>
      {visibles.length === 0 && <p class="ayuda">No hay ningún nombre así en la lista. Si no aparece, avísele a su docente.</p>}
    </section>
  )
}

const NOMBRE_MARCA: Record<Marca['estado'], string> = {
  presente: 'Presente',
  tarde: 'Llegó tarde',
  ausente: 'Ausente',
  justificado: 'Justificado',
}

function hora(iso: string): string {
  return new Date(iso).toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' })
}

let qrUsado = false

function Asistencia({ abierta, marca, conexion }: { abierta: boolean; marca: Marca | null; conexion: Conexion }) {
  const [codigo, setCodigo] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  const enviar = async (texto: string, qr = false) => {
    setEnviando(true)
    setError(null)
    const e = await conexion.marcar(texto, qr)
    setEnviando(false)
    if (e) {
      setError(qr ? 'El código del QR ya cambió. Escriba el que está ahora en el proyector.' : e)
      if (!qr) setCodigo('')
    }
  }

  // Si llegó por el QR de asistencia, marca solo, una vez.
  useEffect(() => {
    if (abierta && !marca && codigoDelQr && !qrUsado) {
      qrUsado = true
      void enviar(codigoDelQr, true)
    }
  }, [abierta, marca])

  if (marca) {
    return (
      <section class={`hoja asistencia marcada marca-${marca.estado}`} aria-labelledby="t-asis" role="status">
        <h1 id="t-asis">
          <span aria-hidden="true">✓ </span>
          {NOMBRE_MARCA[marca.estado]}
        </h1>
        <p>Asistencia anotada a las {hora(marca.marcada_en)}.</p>
      </section>
    )
  }
  if (!abierta) return null
  const listo = codigo.replace(/[^A-Za-z0-9]/g, '').length === 4
  return (
    <section class="hoja asistencia" aria-labelledby="t-asis">
      <h1 id="t-asis">Pasar lista</h1>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (listo) void enviar(codigo)
        }}
      >
        <label class="campo-codigo">
          <span>Escriba el código que está en el proyector</span>
          <input
            value={codigo}
            onInput={(e) => setCodigo((e.target as HTMLInputElement).value.toUpperCase().slice(0, 6))}
            autocomplete="off"
            autocapitalize="characters"
            autocorrect="off"
            spellcheck={false}
            enterKeyHint="send"
            maxLength={6}
            aria-describedby={error ? 'e-asis' : undefined}
            aria-invalid={error ? true : undefined}
          />
        </label>
        {error && (
          <p class="aviso" id="e-asis" role="alert">
            {error}
          </p>
        )}
        <button class="principal" type="submit" disabled={!listo || enviando}>
          {enviando ? 'Enviando…' : 'Estoy presente'}
        </button>
      </form>
    </section>
  )
}

function Pendiente({ nombre }: { nombre?: string }) {
  return (
    <section class="hoja" aria-labelledby="t-pendiente">
      <h1 id="t-pendiente">Espere un momento</h1>
      <p>
        {nombre ? `«${nombre}» ya entró desde otro teléfono.` : 'Ese nombre ya entró desde otro teléfono.'} Su docente tiene
        que confirmar que este teléfono es suyo.
      </p>
      <p class="ayuda">No cierre esta página.</p>
    </section>
  )
}

function Dentro({ nombre, enPregunta }: { nombre: string; enPregunta: boolean }) {
  // Sin «Hola, …»: las listas oficiales suelen poner primero los apellidos.
  if (enPregunta) return <p class="quien-chico">En la clase como {nombre}</p>
  return (
    <section class="hoja" aria-labelledby="t-dentro">
      <h1 id="t-dentro">Ya está en la clase</h1>
      <p class="quien">{nombre}</p>
      <p>Deje esta página abierta: aquí aparecerá lo que su docente comparta.</p>
      <p class="ayuda">Si este no es su nombre, avísele a su docente.</p>
    </section>
  )
}

function Expulsado() {
  return (
    <section class="hoja" aria-labelledby="t-expulsado">
      <h1 id="t-expulsado">Este teléfono no tiene acceso</h1>
      <p>Su docente le quitó el acceso a esta clase. Hable con su docente.</p>
    </section>
  )
}

function Terminada() {
  return (
    <main>
      <section class="hoja" aria-labelledby="t-fin">
        <h1 id="t-fin">La clase terminó</h1>
        <p>Ya puede cerrar esta página.</p>
      </section>
    </main>
  )
}

function SinRed() {
  return (
    <main>
      <section class="hoja" aria-labelledby="t-sinred">
        <h1 id="t-sinred">No se pudo llegar a la clase</h1>
        <ul class="pasos">
          <li>Revise que está conectado a la Wi-Fi del aula.</li>
          <li>
            Si el teléfono dice «Sin internet», toque <strong>Mantener conexión</strong>, o apague los datos móviles un
            momento.
          </li>
        </ul>
        <button class="principal" onClick={() => location.reload()}>
          Intentar otra vez
        </button>
      </section>
    </main>
  )
}
