# Guía para retomar el proyecto

Este archivo es para quien llega a trabajar en el código (una persona, un agente o cualquier modelo): qué es cada
parte, cómo se arranca, qué reglas no se rompen y dónde quedó el trabajo. Los requisitos, los riesgos y las
decisiones están en `docs/SRS-arquitectura.md`; cómo lo usa el docente, en `docs/manual-docente.md`.

**Para empezar de inmediato:** lea este archivo entero, corra `git status` y `git log -5`, arranque el motor y la
interfaz («Cómo se trabaja») y siga con «Lo que sigue».

## Qué es

**Aula sin internet** (nombre provisional): una suite de código abierto (GPL-3.0) para docentes que convierte la
computadora del docente (Linux o Windows) en el servidor del aula. Los estudiantes entran desde el navegador de su
teléfono por la Wi-Fi del aula, sin internet y sin instalar nada.

## Reglas que no se rompen

1. **Todo en español**: interfaz, mensajes de error, comentarios, documentación, commits y también los nombres del
   código (tablas, módulos, funciones; sin tildes ni ñ en los identificadores). Para un docente que no es
   programador: de usted, frases cortas, sin jerga técnica.
2. **Privacidad.** Ningún dato real de estudiantes ni de instituciones en el repositorio, las pruebas, las imágenes
   ni la documentación. Instituciones: «Inst. A», «Inst. B»…; estudiantes inventados («Ana Ejemplo Pérez»,
   `grupos.NOMBRES_DE_EJEMPLO`).
3. **Nada sale de la computadora del docente**: sin cuentas, sin nube, sin telemetría. Sin recursos externos en
   ninguna página (CDN, Google Fonts): todo va incluido.
4. **El servidor de estudiantes** (`api_estudiante.py`) es lo único que escucha en la red, solo con rutas `/e/…` y
   solo mientras hay una clase abierta. Nunca se le agrega una ruta del docente.
5. **Commits solo cuando el autor lo pide.** Mensaje en español y, al final, la línea `Co-Authored-By:` del modelo
   que ayudó.
6. **Preguntar antes de cada decisión grande.** No agregar funciones que no estén en el SRS sin preguntar.
7. Pruebas automáticas desde el principio: pytest para el motor; el simulador para varios estudiantes a la vez.

## Decisiones del autor

- **Solo Linux y Windows** (13/12/2026). macOS no se soporta: Apple no permite crear el punto de acceso sin
  internet. Los estudiantes con iPhone sí entran (es el navegador del teléfono).
- **El punto de acceso de la computadora es el camino principal** (13/12/2026): muchas escuelas no tienen Wi-Fi.
  En Linux con NetworkManager; en Windows se intentará Wi-Fi Direct en modo «legacy» (la «Zona móvil» no enciende
  sin internet y admite solo 8 dispositivos). SRS, R-3.
- **Las propuestas de la sección 9 del SRS se tomaron como aceptadas** al empezar el desarrollo (13/12/2026):
  Python como motor, Preact para el estudiante, puerto 8800, proyector en una segunda ventana, código corto para la
  asistencia, nombres del código en español, archivo `.aula.json` para Asistente Docente. Si el autor cambia
  alguna, se actualiza aquí y en el SRS.

## Mapa del repositorio

```
motor/                       Motor en Python (FastAPI + SQLite), corre como proceso aparte de la app
  aula_motor/
    __main__.py              Arranque: imprime {"event":"ready","port","token",…}; solo 127.0.0.1
    api_docente.py           Rutas del docente (token en X-Aula-Token) y WebSocket /eventos para el panel
    api_estudiante.py        Rutas del estudiante (/e/estado, /e/elegir, /e/ws) y su página. Cabeceras de seguridad
    clase.py                 La clase abierta: arranca y apaga el servidor de estudiantes, quién está conectado,
                             avisos en tiempo real. Una sola clase abierta a la vez
    identidad.py             Teléfono ↔ estudiante sin cuentas: token (solo su hash en la base), pendientes, expulsar
    grupos.py                Grupos y listas: editar, archivar, ordenar, retirar; datos de ejemplo inventados
    importar.py              Leer listas de Excel (.xlsx) y CSV: encabezados, apellidos + nombres, repetidos, pie
    punto_de_acceso.py       La Wi-Fi del aula: Linux con nmcli; en Windows, por ahora, solo explica qué hacer.
                             `PuntoDeAccesoDePrueba` (AULA_RED_DE_PRUEBA=1) finge la red en 127.0.0.1
    diagnostico.py           «¿No entran los teléfonos?»: firewall, perfil de red, aislamiento de clientes
    respaldo.py              Respaldos .zip de la base y volver a uno (con copia de lo que había)
    ajustes.py               Ajustes guardados en la base (nombre y clave de la Wi-Fi del aula)
    asistencia.py            M2: código HMAC que cambia cada 15 s, marcas, historial y exportar (xlsx, csv,
                             .aula.json). La clave del código vive en ClaseEnVivo.clave, nunca en la base
    preguntas.py             M3: bancos y preguntas (validar, ordenar), compartir bancos en .json
    en_vivo.py               M3: lanzar y cerrar preguntas, respuestas (id del teléfono, sin repetir), puntaje,
                             distribución, partidas, tabla, resultados y exportar; «no entendí» y anónimas sin quién
    red.py                   Redes de la computadora, cuál es la del aula, puerto 8800–8809
    db.py, migraciones/      SQLite y migraciones numeradas (PRAGMA user_version)
    config.py                Carpeta de datos por sistema
    estudiante_web/          La página del estudiante compilada (la genera apps/estudiante; no va en git)
  tests/                     pytest: base, grupos, importar, identidad, Wi-Fi del aula (nmcli falso), diagnóstico,
                             respaldos, asistencia (40 teléfonos marcando a la vez), preguntas (un juego con 40 teléfonos) y los dos
                             servidores por la red
apps/estudiante/             Página del estudiante: Preact + Vite + TypeScript. `npm run build` la deja en el motor
  src/conexion.ts            WebSocket con respaldo por consultas, reconexión, token de respaldo en localStorage
  src/app.tsx                Pantallas: elegir nombre, confirmar, esperar aprobación, dentro, sin acceso, terminó
  src/preguntas.tsx          M3: la pregunta en vivo (botones con color, forma y letra; respuesta corta), el
                             resultado, y la barra de abajo con «No entendí» y «Preguntar» (anónimas)
apps/desktop/                Escritorio: Tauri 2 + React + TypeScript (puerto de desarrollo 1430)
  src/motor.ts               Cliente del motor y los tipos de sus respuestas (si cambia el motor, cambia aquí)
  src/App.tsx                Grupos en la barra lateral, abajo archivados, Wi-Fi del aula y respaldos; con una
                             clase abierta, el panel de la clase
  src/NuevoGrupo.tsx         Crear grupo importando un archivo o pegando nombres
  src/GrupoVista.tsx         La lista del grupo: importar, agregar, editar, retirar, ordenar, archivar
  src/ImportarLista.tsx      Elegir el archivo y la vista previa antes de agregar
  src/AbrirClase.tsx         Crear la Wi-Fi del aula o usar una red que ya hay
  src/PanelClase.tsx         QR de la Wi-Fi y de la clase, teléfonos, aprobar, corregir, quitar el acceso, ayuda de
                             red, cerrar
  src/Proyector.tsx          Ventana del proyector (#proyector): muestra lo que diga `en_vivo.pantalla` (entrada con
                             uno o dos QR, asistencia, pregunta, tabla, pregunta anónima)
  src/Ajustes.tsx            Pantallas de Wi-Fi del aula, respaldos y grupos archivados
  src/Dialogo.tsx            Diálogo modal, confirmación y avisos
  src/Bancos.tsx             M3: bancos de preguntas (barra lateral «Preguntas»), editor de preguntas con imagen
                             (se achica a 800 px en el escritorio), importar y exportar bancos
  src/EnVivo.tsx             M3: pestañas «Preguntas» y «Anónimas» del panel, barras, tabla y resultados del grupo
  src/Asistencia.tsx         Pasar lista en el panel, cuenta regresiva del código, historial del grupo, exportar
  src/escritorio.ts          data-os (Windows/Linux), sin menú contextual, abrir la ventana del proyector
  src-tauri/src/lib.rs       Lanza el motor, le pasa puerto y token a la interfaz, lo apaga al cerrar
tools/simulador/simular.py   Simulador de N estudiantes (mide el motor aquí, o la Wi-Fi desde otra computadora);
                             `--asistencia` y `--preguntas` en la forma 1
tools/prueba-red/            Prueba del punto de acceso en equipos reales (Linux con nmcli; Windows con Wi-Fi Direct)
docs/                        SRS y manual del docente
.github/                     Plantillas de problemas y de solicitudes de cambio
```

## Cómo se trabaja

### Arrancar

```bash
cd motor && python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cd apps/estudiante && npm install && npm run build      # compila la página del estudiante dentro del motor
cd apps/desktop && npm install && npx tauri dev          # la app completa (arranca el motor con un grupo de ejemplo)
```

Solo la interfaz en el navegador, contra un motor de prueba:

```bash
cd motor && AULA_TOKEN=prueba-aula-token-0123456789abcdef .venv/bin/python -m aula_motor \
  --data-dir ../datos-prueba --port 8795 --ejemplo
cd apps/desktop && npm run dev
# abrir http://localhost:1430/?port=8795&token=prueba-aula-token-0123456789abcdef
```

`.claude/launch.json` trae esas dos configuraciones («motor-prueba» y «escritorio»). En desarrollo, «Abrir la
clase» ofrece además «Solo esta computadora (para probar)» (127.0.0.1): así no se abre nada en la red de la casa.
Con `AULA_RED_DE_PRUEBA=1` (ya puesto en «motor-prueba») «Crear la Wi-Fi del aula» es de mentira y usa 127.0.0.1:
sirve para ver el panel y el proyector con los dos QR sin desconectar la computadora. **Sin esa variable, crea la
red de verdad con nmcli y la computadora se desconecta de su Wi-Fi.**
Con la clase abierta, la página del estudiante está en `http://127.0.0.1:8800/` (en el navegador, vista de
teléfono). Para cambiar la página con recarga en vivo: `cd apps/estudiante && npm run dev` (puerto 5180; manda
`/e` al 8800).

### Comprobar

```bash
cd motor && .venv/bin/python -m pytest -q                         # ~2 s
cd apps/estudiante && npm run build && npm run tamano              # tope: 60 KB comprimida
cd apps/desktop && npx tsc --noEmit -p . && npx vite build
cd apps/desktop/src-tauri && cargo check
motor/.venv/bin/python tools/simulador/simular.py --docente 8795 \
  --token prueba-aula-token-0123456789abcdef --estudiantes 60 --asistencia   # con el motor de prueba arrancado
```

### Cambiar el esquema

Una migración nueva `motor/aula_motor/migraciones/NNNN_descripcion.sql` con el número siguiente; se aplica sola al
arrancar. Una migración ya publicada no se edita. `tests/test_db.py` comprueba la versión final: se sube al agregar
una.

## Tropiezos conocidos

- La página del estudiante compilada vive en `motor/aula_motor/estudiante_web/` y no va en git: sin
  `npm run build`, el servidor de estudiantes muestra «Falta la página del estudiante».
- El servidor de estudiantes corre en el mismo ciclo de eventos que el del docente (dos `uvicorn.Server`); el de
  estudiantes no toma las señales del sistema (`_ServidorSinSenales`). Todas las rutas son `async def` para que la
  base se use siempre desde el mismo hilo.
- El teléfono se reconoce por una cookie por grupo (`aula_<grupo_id>`) y, de respaldo, por la copia en
  `localStorage` que manda en `X-Aula-Token`. El navegador guarda ambas por IP (y `localStorage` también por
  puerto): si cambia la IP de la computadora, el estudiante vuelve a elegir (un toque, sin aprobación, si su nombre
  no tiene otro teléfono activo).
- El panel del docente y el proyector reciben el estado completo por el WebSocket `/eventos` en cada cambio. Las
  respuestas de una pregunta avisan al panel con 0,3 s de espera (`avisar_docentes_pronto`) para no mandar 40
  estados seguidos.
- Los diálogos son `<dialog>` con `showModal()`: `autoFocus` de React no sirve ahí (el diálogo aún está cerrado
  cuando React pone el foco). El campo que debe tener el foco lleva `data-foco`.
- Una pregunta lanzada guarda una copia de sí misma (`lanzamiento`): editar o borrar la pregunta del banco no
  cambia los resultados de lo ya jugado.

## Dónde quedó el trabajo

*Al día el 13 de diciembre de 2026.*

**Hecho y probado: el esqueleto y el módulo 1.**
- Motor: dos servidores, base de datos, identidad del estudiante, QR de entrada, cierre que apaga el puerto.
  Módulo 1: importar listas de Excel y CSV con vista previa, editar grupos y estudiantes (retirar, quitar,
  ordenar, archivar), crear la Wi-Fi del aula en Linux con su QR (y volver a encenderla si se cae, apagarla al
  cerrar), corregir de quién es un teléfono, «Que todos vuelvan a elegir», diagnóstico de red y respaldos.
- Página del estudiante: dice «Ya está en la clase» y el nombre completo (las listas oficiales ponen primero los
  apellidos).
- Escritorio: todo lo anterior tiene pantalla, probado en el navegador.
- La ayuda de red encontró que **en la laptop del autor ufw está encendido**: para la prueba con teléfonos reales
  hace falta `sudo ufw allow 8800/tcp` (y el puerto de `tools/prueba-red`).

**Hecho y probado: el módulo 2 (asistencia).**
- Motor: migración 0002 (columnas `asistencia_desde`, `asistencia_hasta`, `tarde_desde` en `clase` y la tabla
  `asistencia`). Código de 4 letras sin letras confusas, `HMAC-SHA256(clave, ventana de 15 s)`, vale la ventana
  actual y la anterior; 6 códigos equivocados por minuto y teléfono; un teléfono marca a un solo estudiante por
  clase; lo que marca el docente a mano no lo pisa el teléfono; hora límite opcional para «tarde» (en minutos desde
  que se empieza a pasar lista); sin marca cuenta como ausente. Exportar a Excel, CSV (punto y coma, BOM) y
  `.aula.json`. 52 pruebas con pytest (~3,5 s).
- Página del estudiante (10,7 KB): tarjeta «Pasar lista» con el código, y si llega por el QR del proyector
  (`/?c=CÓDIGO`) marca sola y limpia la dirección. Probado en vista de teléfono: código equivocado, código bueno,
  por el QR.
- Escritorio: pestaña «Asistencia» en el panel de la clase (total en grande, código con cuenta regresiva, marcar a
  mano, terminar y volver a abrir), proyector con el código enorme y su QR (cambia solo cada 15 s, probado), y
  pestaña «Asistencia» del grupo con el historial corregible y los tres botones de exportar. En Tauri se guarda con
  el diálogo «Guardar como» del sistema (`tauri-plugin-dialog`; `cargo check` pasa); en el navegador de desarrollo,
  se descarga.
- Simulador con `--asistencia`: 40 y 60 estudiantes pasan lista sin errores (marcar ~20 ms; el panel ve a todos).

**Hecho y probado: el módulo 3 (preguntas en vivo).**
- Motor: migración 0003 (`banco`, `pregunta`, `partida`, `lanzamiento`, `respuesta`, `no_entendi`,
  `pregunta_anonima`). Opción múltiple (2 a 6, una o varias correctas), verdadero o falso y respuesta corta
  (compara sin mayúsculas, tildes ni espacios). Imagen de hasta 300 KB, que el teléfono pide solo mientras la
  pregunta está en pantalla. Puntaje en el juego: `puntos × (1 − 0,5 × fracción del tiempo usado)`; 1,5 s de
  gracia al vencer. El juego cierra la pregunta solo cuando respondieron todos los conectados. La respuesta lleva
  un id que pone el teléfono: si se corta la red y reintenta, no cuenta dos veces. «No entendí»: una vez cada
  2 minutos por teléfono; anónimas: 3 cada 2 minutos; en la base no queda ni estudiante ni teléfono. Resultados
  por estudiante y pregunta, Excel y CSV, y los aciertos como nota en `.aula.json`. 62 pruebas con pytest (~5,5 s).
- Página del estudiante (11,7 KB): botones grandes con color, forma y letra; respuesta corta; la respuesta pendiente
  queda en `localStorage` y se reintenta al reconectar; resultado con puntos y puesto; barra fija con «No entendí» y
  «Preguntar».
- Escritorio: «Preguntas» en la barra lateral (bancos por grupo o para todos, editor, importar y exportar),
  pestañas «Preguntas» y «Anónimas» en el panel, contador de «No entendí» arriba, proyector con la pregunta, las
  barras, la tabla y la pregunta anónima, y pestaña «Preguntas» del grupo con los resultados y exportar. Probado en
  el navegador con un teléfono en vista móvil y dos simulados.
- Simulador con `--preguntas`: 40 y 60 estudiantes (con reconexiones) juegan 3 preguntas sin errores; responder
  ~5 ms de mediana, ~20 ms el p95; cada pregunta se cierra sola al responder todos.
- ClassQuiz (MPL-2.0) se miró solo como referencia de flujo; no se copió código.

**Sin probar todavía.**
- La Wi-Fi del aula de verdad (nmcli) y `tools/prueba-red`: desconectan la Wi-Fi de la computadora y necesitan
  teléfonos reales.
- Windows, nada: ni el motor, ni la app, ni Wi-Fi Direct. En Windows, «Crear la Wi-Fi del aula» hoy explica que
  use la Wi-Fi de la escuela o un router de viaje (decisión pendiente tras la prueba en equipos reales).
- La app de Tauri como ventana (`npx tauri dev`) y la ventana del proyector de Tauri.
- Respaldos: «Volver a este respaldo» se probó con pytest, no desde la pantalla.
- Exportar desde la app de Tauri (el diálogo «Guardar como»): solo se probó la ruta del motor, no la ventana.
- Asistente Docente todavía no lee `.aula.json`: hay que agregarle «Importar asistencia» (cambio en el otro
  proyecto, cuando el autor lo pida).

**Lo que sigue, en orden.** (M4 en adelante, solo cuando el autor lo pida.)
1. Prueba del punto de acceso en la laptop del autor (Linux) y en una con Windows, con teléfonos reales; anotar
   los resultados en el SRS (R-3, R-8).
2. Abrir la app de Tauri como ventana y revisar la ventana del proyector.
3. Pruebas de la página del estudiante con varios navegadores a la vez (Playwright) y revisión de accesibilidad.
