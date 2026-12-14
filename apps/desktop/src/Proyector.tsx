import { useClase } from './motor'
import { CuentaRegresiva } from './Asistencia'
import { Barras, Restan, Tabla } from './EnVivo'
import { FORMAS, LETRAS } from './motor'

/** Lo que ve el aula: letra grande, alto contraste, sin datos de nadie (solo cuántos están conectados).
 *  Con la Wi-Fi del aula creada por la computadora, primero el QR de la Wi-Fi y después el de la clase. */
export function Proyector() {
  const clase = useClase()
  if (!clase) return <div className="proyector" />
  if (!clase.abierta) {
    return (
      <div className="proyector">
        <p className="proyector-texto">No hay ninguna clase abierta.</p>
      </div>
    )
  }
  const direccion = clase.url.replace(/^http:\/\//, '').replace(/\/$/, '')
  const cuenta = (
    <p className="proyector-cuenta" aria-live="polite">
      {clase.conectados} de {clase.grupo.estudiantes} conectados
    </p>
  )
  const v = clase.en_vivo
  const l = v.lanzamiento
  if (v.pantalla === 'pregunta' && l) {
    return (
      <div className="proyector proyector-pregunta">
        <div className="proyector-pregunta-cabeza">
          <span>{l.modo === 'juego' && v.partida ? `Pregunta ${v.partida.hechas} de ${v.partida.total}` : 'Sondeo'}</span>
          {l.abierta && l.restan_ms != null && <Restan key={l.id} ms={l.restan_ms} clase="restan-grande" />}
          <span aria-live="polite">{l.respondieron} {l.respondieron === 1 ? 'respuesta' : 'respuestas'}</span>
        </div>
        <h1 className="enunciado-proyector">{l.enunciado}</h1>
        {l.imagen && <img className="imagen-proyector" src={l.imagen} alt="Imagen de la pregunta" />}
        {l.abierta ? (
          l.tipo === 'corta' ? (
            <p className="proyector-dato">Escriba su respuesta en el teléfono.</p>
          ) : (
            <div className={`opciones-proyector n${l.opciones.length}`}>
              {l.opciones.map((o, i) => (
                <div key={i} className={`opcion-proyector c${i}`}>
                  <span className="forma" aria-hidden="true">{l.tipo === 'verdadero_falso' ? (i === 0 ? '✓' : '✗') : FORMAS[i]}</span>
                  {l.tipo !== 'verdadero_falso' && <span className="letra">{LETRAS[i]}</span>}
                  <span>{o}</span>
                </div>
              ))}
            </div>
          )
        ) : (
          <div className="resultado-proyector">
            <Barras l={l} mostrarCorrecta grande />
            {l.tipo === 'corta' && l.correctas.length > 0 && (
              <p className="proyector-dato">Se aceptaba: <strong>{(l.correctas as string[]).join(', ')}</strong></p>
            )}
            {l.tipo !== 'corta' && l.correctas.length > 0 && (
              <p className="proyector-dato">
                Correcta: <strong>{(l.correctas as number[]).map((i) =>
                  l.tipo === 'verdadero_falso' ? l.opciones[i] : `${LETRAS[i]} · ${l.opciones[i]}`).join(', ')}</strong>
              </p>
            )}
          </div>
        )}
      </div>
    )
  }
  if (v.pantalla === 'tabla' && v.tabla && v.partida) {
    return (
      <div className="proyector">
        <h1>{v.partida.terminada ? `Fin de «${v.partida.titulo}»` : 'Los primeros'}</h1>
        <Tabla puestos={v.tabla} grande />
      </div>
    )
  }
  const proyectada = v.pantalla === 'anonima' ? v.anonimas.find((x) => x.id === v.proyectada) : null
  if (proyectada) {
    return (
      <div className="proyector">
        <h1>Pregunta de la clase</h1>
        <blockquote className="anonima-proyector">{proyectada.texto}</blockquote>
      </div>
    )
  }

  const a = clase.asistencia
  if (a?.abierta && a.codigo && v.pantalla === 'asistencia') {
    return (
      <div className="proyector">
        <h1>Pasar lista</h1>
        <div className="proyector-asistencia">
          <div>
            <p className="proyector-dato">Escriba este código en la página de la clase:</p>
            <p className="codigo-proyector" aria-label={`Código: ${a.codigo.split('').join(' ')}`}>{a.codigo}</p>
            <CuentaRegresiva cambiaEn={a.cambia_en!} segundos={a.segundos!} grande />
          </div>
          <div className="proyector-qr-asistencia">
            <img className="qr" src={a.qr} alt="Código QR para marcar asistencia" />
            <p>O léalo con la cámara</p>
          </div>
        </div>
        <p className="proyector-nota">
          ¿Todavía no entró? {clase.wifi ? `Wi-Fi «${clase.wifi.ssid}», clave ${clase.wifi.clave} · ` : ''}
          {direccion}
        </p>
        <p className="proyector-cuenta" aria-live="polite">
          {a.resumen.en_clase} de {clase.grupo.estudiantes} presentes
        </p>
      </div>
    )
  }

  const nota = <p className="proyector-nota">¿Dice «Sin internet»? Toque «Mantener conexión» o apague los datos móviles.</p>

  if (clase.wifi) {
    return (
      <div className="proyector">
        <h1>{clase.grupo.nombre}</h1>
        <div className="proyector-dos">
          <section>
            <h2>1. Conéctese a la Wi-Fi</h2>
            <img className="qr" src={clase.wifi.qr} alt={`Código QR de la Wi-Fi: red ${clase.wifi.ssid}, clave ${clase.wifi.clave}`} />
            <p className="proyector-dato">Red <strong>{clase.wifi.ssid}</strong></p>
            <p className="proyector-dato">Clave <strong>{clase.wifi.clave}</strong></p>
          </section>
          <section>
            <h2>2. Abra la clase</h2>
            <img className="qr" src={clase.qr} alt={`Código QR para entrar a la clase: ${direccion}`} />
            <p className="proyector-dato"><strong>{direccion}</strong></p>
            <p className="proyector-dato">Busque su nombre y tóquelo.</p>
          </section>
        </div>
        {nota}
        {cuenta}
      </div>
    )
  }

  return (
    <div className="proyector">
      <h1>{clase.grupo.nombre}</h1>
      <div className="proyector-centro">
        <img className="qr" src={clase.qr} alt={`Código QR para entrar a la clase: ${direccion}`} />
        <div className="proyector-pasos">
          <ol>
            <li>Conéctese a la Wi-Fi del aula.</li>
            <li>Lea este código con la cámara.</li>
            <li>Busque su nombre y tóquelo.</li>
          </ol>
          <p className="proyector-direccion">
            O escriba en el navegador:
            <strong>{direccion}</strong>
          </p>
          {nota}
        </div>
      </div>
      {cuenta}
    </div>
  )
}
