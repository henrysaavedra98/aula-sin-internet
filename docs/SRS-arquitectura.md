# Aula sin internet — Requisitos y arquitectura (SRS)

**Versión 0.2 · Borrador para revisión del autor · 13 de diciembre de 2026**

> **Novedad de la 0.2:** muchas escuelas no tienen Wi-Fi, así que el **punto de acceso de la computadora del
> docente es el camino principal**, no el respaldo. Cambian R-3 (reescrito), R-4, R-5, R-8, el orden de trabajo
> (se agrega una prueba en equipos reales antes del esqueleto) y la decisión D-7.
>
> **Decidido por el autor:** la app del docente funciona **solo en Linux y Windows**. macOS queda fuera (Apple no
> permite crear el punto de acceso sin internet de forma soportada). Los estudiantes con iPhone sí pueden entrar:
> eso es el navegador del teléfono, no la app.

> **Estado.** El esqueleto y los módulos 1, 2 y 3 están construidos y probados en el navegador y con el simulador. Falta
> probar la Wi-Fi del aula con equipos reales (R-3) y todo lo de Windows; el detalle, en «Dónde quedó el trabajo» de `AGENTS.md`. Las propuestas de la sección 9 se tomaron como aceptadas
> al empezar el desarrollo (13/12/2026); las marcas **[DECIDIR]** que quedan en el texto dicen qué se propuso.

> **Resumen.** Una aplicación de escritorio convierte la computadora del docente en el servidor del aula. Los
> estudiantes entran desde el navegador del teléfono, por la Wi-Fi del aula, sin internet y sin instalar nada.
> Escritorio en **Tauri 2 + React/TypeScript**; motor en **Python (FastAPI + SQLite)** como proceso aparte, con dos
> servidores: el del docente (solo 127.0.0.1, con token) y el de estudiantes (solo la red del aula, solo sus rutas,
> solo mientras la clase está abierta). Página del estudiante muy liviana (**Preact**, todo incluido, sin recursos
> externos). Tiempo real por **WebSocket** con respaldo por consultas periódicas. Nada sale de la computadora.

---

## 0. Glosario

| Término | Qué significa aquí |
|---|---|
| **Grupo** | Una lista de estudiantes de una asignatura en una institución (por ejemplo «Taller de Algoritmos · G1 · Inst. A»). |
| **Clase** | Una sesión abierta de un grupo en una fecha. Mientras está abierta, el servidor de estudiantes escucha en la red. |
| **Dispositivo** | Un teléfono (más exactamente, un navegador en un teléfono) que eligió un nombre de la lista y quedó recordado con un token. |
| **Red del aula** | La red local por la que los teléfonos llegan a la computadora. Lo normal es el **punto de acceso de la computadora** (muchas escuelas no tienen Wi-Fi); si la escuela tiene Wi-Fi o un router propio, también sirve. |
| **Proyector** | Ventana aparte de la app, pensada para la pantalla proyectada: letra grande, alto contraste, sin datos privados. |
| **Lanzamiento** | Una pregunta puesta en vivo durante una clase. La misma pregunta puede lanzarse en varias clases. |

---

## 1. Alcance y actores

- **Docente** (actor principal): crea grupos, abre y cierra clases, toma asistencia, lanza preguntas, ve resultados
  y exporta. Usa una laptop modesta (i5, 8 a 16 GB, gráfica integrada), a veces en varias instituciones.
- **Estudiante**: usa el navegador de su teléfono (Android barato en la mayoría; también iPhone). No instala nada,
  no tiene cuenta ni contraseña. Puede tener poco espacio, un navegador viejo y los datos móviles apagados.
- **Proyector**: pantalla que ve todo el aula. Nunca muestra nombres completos junto con resultados individuales
  salvo que el docente lo elija (por ejemplo el podio de un juego).
- **Asistente Docente** (sistema externo, opcional): de él se importan grupos y a él se exportan asistencia y notas.

### Equipo y navegadores de referencia

| | Mínimo que se prueba |
|---|---|
| Computadora | Windows 10 y 11, Linux (Ubuntu 22.04 o equivalente, Flatpak); 8 GB de RAM. **No macOS.** |
| Teléfono | Android 8 con Chrome 80 o Samsung Internet 12; iOS 14 con Safari. Pantalla de 360 × 640 px |
| Red | Punto de acceso de la laptop (camino principal) con 25 teléfonos; router de aula con 60 |

**[DECIDIR]** Los mínimos de navegador fijan hasta qué versión de JavaScript se compila la página del estudiante.
Chrome 80 cubre la gran mayoría de Android en uso; bajar a Chrome 61 (Android 7) es posible pero cuesta algo de
peso en la página.

---

## 2. Módulos

### Primera versión

#### M1 · Base

| ID | Requisito |
|---|---|
| RF-1.1 | Crear, renombrar y archivar grupos. Cada grupo tiene nombre, asignatura e institución (texto libre). |
| RF-1.2 | Importar la lista de un grupo desde **Excel (.xlsx)** o **CSV**: reconoce columnas de carné y nombre (o apellidos y nombres por separado), muestra la vista previa y avisa de filas vacías o repetidas antes de guardar. |
| RF-1.3 | Agregar, corregir, ordenar y retirar estudiantes a mano. Un estudiante retirado no aparece en la lista del teléfono. |
| RF-1.4 | **Abrir una clase**: elige el grupo y **dónde se conectan los estudiantes**. La opción ofrecida primero es «Crear la Wi-Fi del aula desde esta computadora» (punto de acceso, R-3); la otra, «Usar la Wi-Fi que ya hay». Luego arranca el servidor de estudiantes. **Cerrar la clase** lo apaga (RF-1.12). |
| RF-1.4b | Con el punto de acceso propio, el proyector muestra primero el **QR de la Wi-Fi** (nombre y clave), que Android e iPhone leen con la cámara para conectarse, y después el QR de la clase. Nombre y clave se generan una vez y se recuerdan, para que los teléfonos se conecten solos las clases siguientes. |
| RF-1.5 | **QR de entrada** en el proyector, con la dirección completa (`http://IP:puerto/`) escrita debajo en letra grande, para quien no pueda leer el QR. |
| RF-1.6 | El estudiante abre la página, ve la lista del grupo y elige su nombre **una vez por dispositivo**. El dispositivo queda recordado con un token (cookie de larga duración más copia en `localStorage`). |
| RF-1.7 | Si un nombre ya tiene un dispositivo, un segundo dispositivo que lo elige queda **pendiente**: el docente lo aprueba (cambió de teléfono) o lo rechaza. Nadie puede quitarle el nombre a otro sin el docente. |
| RF-1.8 | El docente puede **corregir** (este teléfono es de otro estudiante), **desvincular** (el teléfono vuelve a elegir) y **expulsar** (el teléfono no puede volver a entrar a ese grupo). |
| RF-1.9 | **Panel del docente**: cuántos teléfonos hay conectados, quién, desde cuándo, y quién se desconectó. Se actualiza en vivo. |
| RF-1.10 | El estudiante ve en su teléfono el estado de la clase (conectado, reconectando, clase cerrada) en palabras sencillas. |
| RF-1.11 | **Reconexión**: si el teléfono se bloquea o se cae la Wi-Fi, al volver ve la misma pantalla y no pierde respuestas (sección 4.8). |
| RF-1.12 | Al cerrar la clase se apaga el servidor de estudiantes y se cierra el punto de acceso si la app lo creó. No queda ningún puerto abierto en la red. Si la app se cierra de golpe, al volver a abrir no hay nada escuchando hasta que se abra otra clase. |
| RF-1.13 | Todo queda en una carpeta de datos del docente en su computadora. Respaldo de esa carpeta a un archivo (.zip) y restauración. |

#### M2 · Asistencia con QR que cambia

| ID | Requisito |
|---|---|
| RF-2.1 | El docente inicia la toma de asistencia. El proyector muestra un QR y un **código corto** (4 caracteres sin letras confusas: sin 0/O, 1/I/L) que cambian **cada 15 segundos**. |
| RF-2.2 | El código es `HMAC-SHA256(clave_de_la_clase, número_de_ventana)` recortado. La clave es aleatoria, se crea al abrir la clase y vive solo en memoria. Se acepta la ventana actual y la anterior, para quien escanea justo en el cambio. |
| RF-2.3 | El estudiante marca presente desde **la página de la clase que ya tiene abierta**, escribiendo el código, o escaneando el QR con la cámara (el QR lleva la misma página con el código; ver riesgo R-7). |
| RF-2.4 | Solo se acepta desde un dispositivo vinculado a un estudiante del grupo, conectado a la red del aula (el servidor solo escucha ahí) y con la clase abierta. Un dispositivo marca a un solo estudiante por clase. |
| RF-2.5 | El panel muestra presentes, ausentes y **dispositivos pendientes** en vivo, y el total de presentes en grande para compararlo con las personas que el docente ve en el aula. |
| RF-2.6 | El docente puede marcar a mano (presente, ausente, justificado, tarde) y queda anotado que fue a mano. |
| RF-2.7 | Hora límite opcional: después de ella, la marca queda como «tarde». Se fija en minutos desde que se empieza a pasar lista. |
| RF-2.8 | Exportar la asistencia de un grupo (una columna por clase) a **Excel y CSV**, y al formato de Asistente Docente (sección 7). |
| RF-2.9 | El manual dice con honestidad qué trampa no se impide (sección 5.2). |

#### M3 · Preguntas en vivo

| ID | Requisito |
|---|---|
| RF-3.1 | Bancos de preguntas por grupo o generales. Tipos: **opción múltiple** (2 a 6 opciones, una o varias correctas), **verdadero o falso** y **respuesta corta** (se compara sin mayúsculas, tildes ni espacios sobrantes, contra una o varias respuestas aceptadas). |
| RF-3.2 | Imagen opcional en el enunciado (se reduce al guardarla para no cargar la Wi-Fi). |
| RF-3.3 | **Modo juego** al estilo Kahoot: la pregunta en el proyector, cuenta regresiva, opciones con color **y forma y letra** (no solo color), cuántos respondieron, distribución de respuestas, tabla de los cinco primeros. Puntaje por acierto y rapidez. |
| RF-3.4 | **Modo sondeo**: una pregunta suelta, sin puntaje ni tiempo, para saber qué piensa el grupo. |
| RF-3.5 | En el teléfono el estudiante ve solo botones grandes (las opciones con su color, forma y letra; el enunciado completo también, para quien no ve bien el proyector). |
| RF-3.6 | Una respuesta por estudiante y lanzamiento. Llega aunque el teléfono se haya desconectado un momento, si llega antes del cierre de la pregunta (sección 4.8). |
| RF-3.7 | Botón **«No entendí»** siempre visible en el teléfono, anónimo. El docente ve un contador de los últimos 2 minutos, no quién. Un mismo teléfono no suma más de una vez cada 2 minutos. |
| RF-3.8 | **Preguntas anónimas al docente**: texto corto (hasta 280 caracteres). El docente las ve en su panel, las proyecta si quiere, las marca como respondidas u oculta. No se guarda quién la mandó. |
| RF-3.9 | Resultados por estudiante y por pregunta; exportar a Excel y CSV y, como nota, al formato de Asistente Docente. |
| RF-3.10 | Importar y exportar bancos de preguntas en un archivo propio (JSON) para compartir con colegas. |

**Anonimato, con honestidad.** «Anónimo» quiere decir que la app no guarda ni muestra quién mandó el «no entendí»
o la pregunta. El servidor sí sabe en ese instante qué teléfono la mandó (lo necesita para limitar abusos); eso
queda solo en memoria y se olvida. Así lo dice el manual.

**Referencia: ClassQuiz.** Es una alternativa abierta a Kahoot (SvelteKit + FastAPI). Se revisó al construir M3
para tomar ideas de flujo y del tablero. Su licencia es MPL-2.0 (compatible con GPL-3.0), pero no se copió código:
solo ideas.

*Cómo quedó (13/12/2026):* puntaje del juego `puntos × (1 − 0,5 × fracción del tiempo usado)` (por defecto 1000 y
20 s), 1,5 s de gracia al vencer, y la pregunta del juego se cierra sola cuando respondieron todos los conectados.
El sondeo no tiene tiempo: lo cierra el docente.

### Después, en este orden

Se detallan cuando les toque; aquí va lo que cada uno hace y lo que ya condiciona el diseño de la base.

| Módulo | Qué hace | Lo que la base debe prever desde ya |
|---|---|---|
| **M4 · Entregas** | Archivos o fotos del cuaderno con nombre y hora. Las fotos de cada estudiante se juntan en un PDF. | Subidas con límite de tamaño; las fotos se reducen **en el teléfono** antes de subir (canvas, funciona sin HTTPS); `<input type="file" accept="image/*" capture>` para la cámara. |
| **M5 · Material y biblioteca** | El docente comparte archivos y los estudiantes los bajan en clase. Kiwix (Wikipedia sin conexión) y Kolibri: la app los **lanza o enlaza** si están instalados; no los repite ni los incluye en el instalador. | Rutas de descarga con reanudación (`Range`); el servidor de estudiantes puede mostrar enlaces a otros servicios del mismo equipo. |
| **M6 · Examen en el teléfono** | Preguntas barajadas por estudiante, tiempo límite, aviso si sale de la página, corrección de lo cerrado. | Reutiliza los bancos de M3. Lista honesta de lo que no se puede impedir (sección 5.3). |
| **M7 · Laboratorio** | Repartir archivos a todas las computadoras y recoger entregas. | Las computadoras del laboratorio entran igual que un teléfono (navegador). **Veyon** (ver y bloquear pantallas) se evalúa aparte: exige instalar su servicio en cada computadora (existe para Windows y Linux). |
| **M8 · Pizarra en el teléfono** | Lo proyectado llega a los teléfonos; al final queda un PDF. | Mandar imágenes del lienzo, no video: cabe en la Wi-Fi del aula. |
| **M9 · Exposiciones** | El estudiante proyecta desde su teléfono y sus compañeros lo evalúan con una rúbrica. | Sin `getUserMedia` no hay captura de pantalla en el teléfono: el estudiante **sube sus diapositivas** (PDF o imágenes) y las pasa desde el teléfono. |
| **M10 · Grupos de trabajo** | Grupos al azar o equilibrados y un documento compartido por grupo. | Editor de texto sencillo con guardado por párrafos, no edición simultánea letra por letra. |

---

## 3. Qué queda fuera

- Cuentas, contraseñas, correo, nube, sincronización por internet, telemetría, anuncios.
- Una app para instalar en el teléfono del estudiante, o que la página funcione sin conexión en el teléfono (no
  hay HTTPS en la red local; ver R-1).
- Libro de notas completo, actas, planificación: eso es de Asistente Docente.
- Chat entre estudiantes, mensajes privados, redes sociales.
- Video o audio en vivo.
- Integración con Moodle, Classroom u otras plataformas en línea.
- IA de cualquier tipo.
- Acceso de padres, coordinadores o administradores.
- Varios docentes en la misma computadora o la misma clase.
- La app del docente en **macOS** (los estudiantes con iPhone sí entran desde Safari).

Si algo de esto hace falta, se le pregunta al autor antes.

---

## 4. Riesgos técnicos y su solución

### R-1 · Sin HTTPS en la red local

**Problema.** La página llega por `http://192.168.x.x`. Para el navegador no es un «contexto seguro»: no hay
cámara dentro de la página (`getUserMedia`), ni service workers, ni instalación como PWA, ni `crypto.subtle`.
Un certificado propio obligaría a cada estudiante a aceptar una advertencia de seguridad que asusta y que Chrome
recuerda poco tiempo.

**Solución.**
- Se acepta HTTP y se diseña sin esas funciones. Las fotos se toman con `<input type="file" accept="image/*"
  capture>`, que sí funciona. Los identificadores del cliente se generan con `Math.random` más la hora (no hace
  falta `crypto.randomUUID`, que pide contexto seguro); la seguridad la da el token que crea el servidor.
- No se promete que la página funcione sin conexión en el teléfono. Lo que el estudiante necesita llevarse a casa
  (material, apuntes) se **descarga como archivo**.
- Sin datos sensibles en la red: no hay contraseñas. El riesgo que queda (otro equipo en la misma Wi-Fi que espía
  o imita a un estudiante) se acepta y se documenta; el servidor solo vive mientras la clase está abierta.

### R-2 · Encontrar la computadora

**Problema.** Los nombres `.local` (mDNS) fallan en muchos Android. La computadora puede tener varias redes
(Wi-Fi, cable, VPN, máquinas virtuales, Docker).

**Solución.**
- El QR **siempre lleva la IP**, nunca un nombre.
- Al abrir la clase la app lista las redes con una IP privada, descarta las virtuales conocidas (VirtualBox,
  VMware, Hyper-V, Docker, WSL, VPN) y elige la del punto de acceso propio o la Wi-Fi. Si quedan dos o más, pregunta
  con palabras sencillas («¿Por cuál red se conectan sus estudiantes?») y recuerda la elección por red.
- El servidor de estudiantes **escucha solo en esa IP**, no en todas las interfaces.
- **Puerto fijo** **[DECIDIR]**: se propone el **8800** (con 8801–8809 si está ocupado). Debe ser fijo porque el
  navegador recuerda al estudiante por la combinación IP + puerto (R-9). No choca con el servidor del teléfono de
  Asistente Docente (47815–47824).

### R-3 · Crear el punto de acceso (hotspot) sin internet — el camino principal

Muchas escuelas no tienen Wi-Fi, así que la computadora del docente **crea la red del aula**. Es lo que más hay que
cuidar de todo el proyecto, porque cada sistema lo hace distinto (macOS no se soporta: Apple no ofrece una forma
soportada de hacerlo sin internet):

| Sistema | Qué se sabe | Plan |
|---|---|---|
| **Linux** | NetworkManager crea el punto de acceso sin internet (`nmcli device wifi hotspot`), con su propio DHCP. Probado en muchas distribuciones. | La app lo crea y lo apaga con un clic, por D-Bus (también desde Flatpak). |
| **Windows 10/11** | La «Zona con cobertura inalámbrica móvil» de Configuración **se niega a encender si la computadora no tiene una conexión que compartir**: es el caso del aula sin internet. Además, admite **8 dispositivos** como máximo. La red hospedada antigua (`netsh wlan hostednetwork`) ya no la soportan la mayoría de las tarjetas actuales. Windows tiene otra vía oficial: el **anunciador Wi-Fi Direct en modo «legacy»** (`WiFiDirectAdvertisementPublisher`), que crea un punto de acceso con nombre y clave al que se conectan teléfonos comunes, **sin necesitar internet**. Falta comprobar en equipos reales si da direcciones por DHCP, cuántos teléfonos aguanta y si se apaga solo. | **Prueba en equipos reales antes del esqueleto** (sección 11). Primera opción: Wi-Fi Direct en modo «legacy», manejado por el motor con un pequeño programa auxiliar. Segunda: la zona móvil de Windows con un adaptador de red falso (adaptador de bucle invertido de Microsoft), que exige permisos de administrador una vez. No se usan trucos que engañen la comprobación de internet de Windows. |

**En todos los sistemas:**
- Nombre de red y clave generados una vez por computadora (por ejemplo «Aula-7K3P»), con clave WPA2 de 10
  caracteres sin letras confusas. Se pueden cambiar.
- La computadora debe estar **enchufada**: el punto de acceso gasta batería y Windows apaga la zona móvil si nadie
  se conecta durante un rato. La app lo avisa y vuelve a encender la red si se apaga durante la clase.
- La tarjeta Wi-Fi no puede, en la mayoría de los equipos, estar conectada a otra red y dar punto de acceso a la
  vez. En una escuela sin Wi-Fi no importa; si la computadora estaba conectada a otra red, la app avisa que se va a
  desconectar.
- Para más teléfonos de los que aguanta el punto de acceso (R-8), la app recomienda un **router de viaje** barato
  (unos US$ 20 a 30), que funciona igual en los dos sistemas. Sin marcas en la app.
- Al cerrar la clase, la red se apaga (RF-1.12).

### R-4 · Teléfonos que se van a los datos móviles (riesgo nuevo, no estaba en la lista)

> Con el punto de acceso propio como camino principal, **este aviso sale en todas las clases**: la red del aula
> nunca tiene internet. Por eso es el segundo riesgo más importante después de R-3.

**Problema.** Cuando una Wi-Fi no tiene internet, Android avisa «Esta red no tiene acceso a internet» y, si el
teléfono tiene los datos móviles encendidos, **usa los datos para todo** aunque siga conectado a la Wi-Fi. La
página de la clase no carga. El iPhone hace algo parecido con «Asistencia para Wi-Fi».

**Solución.**
- En la página de entrada del proyector, una instrucción corta con imagen: «Si no abre: apague los datos
  móviles un momento, o toque *Mantener conexión* en el aviso de la Wi-Fi».
- El manual del docente lo explica con capturas para Android e iPhone.
- **[DECIDIR] para más adelante:** cuando la app crea el punto de acceso puede responder ella misma las
  comprobaciones de internet del teléfono como un *portal cautivo*, y el teléfono abriría solo la página de la clase
  al conectarse. Es atractivo pero frágil (la ventanita del portal cautivo tiene límites y se cierra sola) y hay
  que medirlo en teléfonos reales. No entra en la primera versión sin su aprobación.

### R-5 · Routers con aislamiento de clientes («AP isolation»)

**Problema.** Muchos routers de instituciones (y las redes de invitados) no dejan que los equipos se vean entre sí:
los teléfonos están en la Wi-Fi pero no llegan a la computadora. Desde la computadora no hay una forma segura de
detectarlo por adelantado.

**Solución.**
- **Prueba del docente con su propio teléfono** al abrir la clase: «Escanee el QR con su teléfono». Si la página
  abre, el panel lo muestra («Su teléfono llegó: la red funciona»). Es la prueba definitiva y tarda diez segundos.
- Señal automática: la clase lleva más de 2 minutos abierta, el docente proyectó el QR y no llegó ningún teléfono.
  Además, la app revisa si en la tabla de vecinos de red hay otros equipos aparte del router; si no hay ninguno en
  una red llena de teléfonos, es muy probable el aislamiento.
- Qué se le dice al docente, en orden: usar el punto de acceso de la computadora (R-3), usar un router propio, o
  pedir a soporte técnico que desactive el aislamiento para esa red.
- Con el punto de acceso propio este problema no existe: solo aparece al usar la Wi-Fi de la escuela.

### R-6 · Firewall

**Problema.** En Windows, el primer arranque del servidor abre el aviso del firewall. Si el docente toca «Cancelar»,
o deja marcada solo la red pública cuando la Wi-Fi del aula está como pública, los teléfonos no llegan. En Linux algunos sistemas tienen `ufw` o `firewalld` activo.

**Solución.**
- Antes de que salga el aviso, la app muestra una pantalla propia: «Ahora Windows le va a preguntar. Marque *Redes
  privadas* y toque *Permitir*», con imagen.
- Si la Wi-Fi del aula está marcada como **pública**, la app lo detecta y explica cómo pasarla a privada.
- Si ningún teléfono llega y el servidor no recibe nada, la ayuda de diagnóstico incluye el firewall.
- **[DECIDIR]**: el instalador de Windows podría agregar la regla del firewall él mismo, pero para eso tiene que
  pedir permisos de administrador al instalar (hoy los instaladores de Tauri instalan sin pedirlos). Se propone
  **no** pedirlos y guiar al docente.
- Linux: si `ufw`/`firewalld` está activo y bloquea el puerto, la app lo dice y muestra la orden exacta.

### R-7 · El QR de asistencia abre otro navegador

**Problema.** La cámara del teléfono abre el enlace en el navegador **predeterminado**. Si el estudiante eligió su
nombre en otro navegador (abrió la clase con Samsung Internet y la cámara abre Chrome), ese navegador no lo conoce y
le pediría elegir el nombre otra vez, con lo que el nombre quedaría pendiente (RF-1.7). Además, sin HTTPS la
página no puede leer QR con la cámara.

**Solución.** Lo principal es el **código corto escrito** dentro de la página que el estudiante ya tiene abierta.
El QR queda como atajo para quien entra desde el mismo navegador. La pantalla de entrada recomienda abrir siempre
con la cámara para que todo quede en el mismo navegador.

### R-8 · Capacidad

**Problema.** El punto de acceso de una laptop aguanta unos 20 a 30 teléfonos; el cuello de botella es la radio
Wi-Fi, no el servidor. **La zona móvil de Windows admite solo 8 dispositivos**, y no se sabe cuántos aguanta el
modo Wi-Fi Direct (R-3): se mide. Python con FastAPI atiende 60 conexiones de WebSocket sin problema en un i5.

**Solución.**
- **Simulador de estudiantes** (`tools/simulador`): un programa que imita N estudiantes (entrar, elegir nombre,
  marcar asistencia, responder preguntas, desconectarse y volver). Mide tiempos de respuesta, errores y
  reconexiones.
- Dos mediciones distintas, que no se mezclan:
  1. **Capacidad del motor**, en la misma computadora, con 40, 60 y 120 estudiantes simulados.
  2. **Capacidad de la red**: el simulador corre en *otra* computadora conectada por Wi-Fi al punto de acceso (y a
     un router), con 40 y 60 estudiantes. Medir por el loopback no dice nada de la Wi-Fi.
- Con lo medido, el manual dice cuándo hace falta un router, y la app avisa cuando hay más de 25 teléfonos en el
  punto de acceso propio.
- Para cuidar la red: página del estudiante de menos de **60 KB comprimida en total**, mensajes de tiempo real
  pequeños (solo lo que cambió), imágenes reducidas en el servidor y caché larga para los archivos de la página.

### R-9 · El navegador recuerda por IP y puerto

**Problema.** El navegador guarda la cookie por IP y el `localStorage` por IP + puerto. Si la semana siguiente la
computadora recibe otra IP (otro router, otra institución), el teléfono ya no recuerda al estudiante.

**Solución.**
- Con el punto de acceso propio la IP casi siempre es la misma (Windows 192.168.137.1, Linux 10.42.0.1).
- Cuando un teléfono desconocido elige un nombre que **no tiene ningún dispositivo activo en esa red**, se vincula
  directo. Si el nombre ya tiene dispositivo, queda pendiente (RF-1.7). Así un cambio de IP cuesta un toque por
  estudiante, no una aprobación por estudiante.
- El docente puede liberar todos los nombres de un grupo con un botón («Que todos vuelvan a elegir»).

### R-10 · Reconexión

**Problema.** Los teléfonos se bloquean, cambian de app, pierden la Wi-Fi un momento.

**Solución.**
- El **servidor manda**: el estado de la clase (qué pantalla, qué pregunta, cuánto tiempo queda) vive en el motor.
  Al reconectar, el teléfono pide una **instantánea** y vuelve exactamente a donde debe estar.
- Cada acción del teléfono lleva un **identificador propio** generado en el teléfono. El servidor la guarda una sola
  vez aunque llegue dos veces (reintentos sin duplicados).
- Lo que el estudiante hizo sin conexión queda en `localStorage` y se manda al reconectar. Si la pregunta ya se
  cerró, el teléfono lo dice: «Su respuesta llegó tarde: la pregunta ya se cerró».
- WebSocket con latido cada 20 s; si falla, el teléfono pasa a consultar cada 3 s (con variación aleatoria para que
  60 teléfonos no consulten al mismo tiempo) y vuelve al WebSocket cuando puede. Al volver a la pestaña
  (`visibilitychange`) reconecta de inmediato.
- El tiempo restante se manda como «quedan N segundos», no como hora del reloj: los relojes de los teléfonos no
  coinciden.

### R-11 · Cierre de la clase

**Problema.** Que quede un puerto abierto en la red después de la clase, o que la app se cierre de golpe.

**Solución.**
- El servidor de estudiantes solo existe entre «Abrir clase» y «Cerrar clase». Al cerrar: avisa a los teléfonos
  («La clase terminó»), cierra las conexiones, apaga el servidor y apaga el punto de acceso si la app lo creó.
- El motor es un proceso hijo de la app: si la app se cierra o se cae, el motor lo detecta (se cierra su entrada
  estándar) y se apaga. Al arrancar, ninguna clase queda abierta: las que quedaron así se marcan cerradas con la
  hora de la última actividad.
- Una prueba automática comprueba que después de cerrar la clase el puerto no responde.

### R-12 · Navegadores viejos y teléfonos con poca memoria

**Solución.** Preact compilado a ES2017 (**[DECIDIR]** según el mínimo de la sección 1), sin dependencias pesadas,
sin fuentes descargadas (letra del sistema), íconos en SVG dentro del código. Pruebas en la vista de teléfono a
360 px y con la red limitada a «3G lenta» en el navegador de desarrollo.

---

## 5. Lo que la app no puede impedir (dicho con honestidad)

### 5.1 En general
Cualquiera conectado a la Wi-Fi del aula puede abrir la página mientras la clase está abierta y ver la lista de
nombres del grupo. **[DECIDIR]** Se propone mostrar los nombres como en la lista oficial, porque los compañeros se
conocen; la alternativa es que el estudiante escriba su carné en vez de elegir su nombre (más seguro, más lento y
con más errores al escribir).

### 5.2 Asistencia
- Un estudiante presente con **dos teléfonos** puede marcar a un compañero ausente si ese compañero nunca vinculó
  su nombre. Se reduce con RF-1.7 (un segundo reclamo necesita al docente) y con el total de presentes en grande
  para contar cabezas.
- Alguien **justo afuera del aula**, dentro del alcance de la Wi-Fi, puede recibir el código por mensaje y marcar.
  El código que cambia cada 15 s solo impide que se reenvíe a quien está lejos.

### 5.3 Examen (M6)
Se documenta al construir M6; ya se sabe que la app **no** puede impedir: un segundo teléfono, fotos de la
pantalla, hablar con el vecino, la pantalla dividida o las ventanas flotantes de algunos Android (salir de la
página no siempre se detecta), ni que el estudiante cierre el navegador y diga que se le apagó.

---

## 6. Arquitectura

### 6.1 Discusión de lo propuesto

| Pieza | Propuesta | Opinión |
|---|---|---|
| Escritorio | Tauri 2 + React + TypeScript | **De acuerdo.** Liviano y ya probado en Asistente Docente. Se reutiliza su forma de verse nativo (`<html data-os>`, letra del sistema, orden de botones de Windows y de Linux). Solo Windows y Linux. |
| Motor | Python + FastAPI + SQLite como *sidecar* con PyInstaller | **De acuerdo**, con dos cuidados: (1) PyInstaller en modo **carpeta**, no un solo archivo, porque el modo un solo archivo dispara falsos positivos del antivirus de Windows con frecuencia; (2) medir el tamaño. La alternativa sería escribir el motor en Rust dentro de Tauri (un solo programa, más chico), pero se pierde pytest, lo que ya sabe de Asistente Docente y se tarda más. **Se recomienda Python.** |
| Dos servidores | API del docente en 127.0.0.1 con token; servidor de estudiantes en la red, otro puerto, solo sus rutas | **De acuerdo.** Dos aplicaciones FastAPI separadas en el mismo proceso y el mismo ciclo de eventos (dos `uvicorn.Server`), que comparten el estado de la clase en memoria. El de estudiantes no tiene ninguna ruta del docente ni siquiera registrada. |
| Página del estudiante | Preact o JavaScript sin framework, con Vite | **Preact** (~4 KB). Sin framework ahorra poco y complica M3, M6 y M10. Presupuesto: menos de 60 KB comprimido en total. |
| Proyector | (no estaba) | **Una segunda ventana de Tauri**, que el docente arrastra al proyector o pone en pantalla completa en la segunda pantalla. No sale por la red. |
| Tiempo real | WebSocket + consultas periódicas de respaldo | **De acuerdo** (R-10). Hacia el escritorio, el mismo WebSocket pero en el servidor del docente. |
| Instaladores | GitHub Actions para Windows y Linux; Flatpak | **De acuerdo.** El Flatpak necesita permiso de red y acceso a NetworkManager (para el punto de acceso) por D-Bus. |

### 6.2 Diagrama

```
┌──────────────────────── Computadora del docente ─────────────────────────┐
│                                                                          │
│  Ventana del docente (Tauri + React)      Ventana del proyector (Tauri)  │
│           │  HTTP + WebSocket, token               │                     │
│           ▼                                        ▼                     │
│  ┌────────────── Motor (Python, proceso aparte) ─────────────────┐       │
│  │ Servidor del docente   127.0.0.1:puerto libre  (todas las     │       │
│  │                                                 rutas, token) │       │
│  │ Estado de la clase en memoria (quién está, pregunta en curso, │       │
│  │   clave del QR de asistencia)                                 │       │
│  │ Servidor de estudiantes  IP del aula:8800  (solo /e/…, solo   │       │
│  │                                   mientras la clase está      │       │
│  │                                   abierta)                    │       │
│  │ SQLite  ·  carpeta de datos del docente                       │       │
│  └───────────────────────────────────────────────────────────────┘       │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   │ Wi-Fi del aula (router o punto de acceso)
              ┌────────────────────┼────────────────────┐
         Teléfono 1           Teléfono 2           Teléfono N
      (navegador, Preact)
```

### 6.3 Estructura del repositorio (propuesta)

```
apps/desktop/        Tauri 2 + React/TypeScript (docente y proyector)
apps/estudiante/     Página del estudiante: Preact + Vite; se compila y la sirve el motor
motor/               Python: paquete `aula_motor`, pruebas con pytest
  aula_motor/
    api_docente.py       Rutas del docente
    api_estudiante.py    Rutas del estudiante (nada más)
    clase.py             Estado en vivo de la clase, WebSocket, reconexión
    red.py               Elegir la red, IP, puerto, diagnóstico, firewall
    hotspot/             Punto de acceso por sistema (linux, windows)
    asistencia.py        Códigos HMAC por ventana, marcas, exportación
    preguntas.py         Bancos, lanzamientos, puntajes
    listas.py            Importar Excel/CSV
    intercambio.py       Formato de Asistente Docente
    db.py, migraciones/  SQLite y migraciones numeradas
  tests/
tools/simulador/     Simulador de estudiantes (carga y reconexión)
tests-e2e/           Pruebas de la página del estudiante con varios navegadores a la vez (Playwright)
docs/                SRS, manual del docente, imágenes
packaging/           PyInstaller, Flatpak
.github/             Plantillas de problemas, flujo de instaladores
README.md, CONTRIBUIR.md, LICENSE (GPL-3.0), AGENTS.md
```

**[DECIDIR]** Nombres en el código: Asistente Docente usa nombres de tablas y funciones en inglés con comentarios en
español. Aquí se propone **español también en el código** (tablas, módulos y funciones, sin tildes ni ñ) para que
un docente-programador de la región lo lea con facilidad. Si prefiere el estilo de Asistente Docente, se cambia
antes de empezar.

### 6.4 Seguridad del servidor de estudiantes

- Solo rutas `/e/…` y los archivos de la página. Ninguna ruta del docente existe en ese servidor.
- Token del dispositivo: 32 bytes aleatorios; en la base se guarda solo su **hash**. Cookie `HttpOnly`,
  `SameSite=Strict`.
- Límites: tamaño de cada pedido, de cada mensaje de WebSocket, de los textos; número de conexiones por IP;
  frecuencia de «no entendí» y preguntas anónimas por dispositivo.
- Todo texto que escribe un estudiante se muestra como texto, nunca como HTML (ni en el panel, ni en el proyector).
- Sin CORS. Cabeceras `Content-Security-Policy` estrictas (solo recursos del mismo servidor).
- El servidor no muestra listas de archivos ni sigue rutas fuera de su carpeta.
- Los registros (logs) no llevan nombres de estudiantes.

---

## 7. Relación con Asistente Docente

Asistente Docente guarda por grupo del período: estudiantes (carné, nombre completo, sexo, orden, retirado),
asistencia por día con códigos de su perfil (`1` presente, `0` ausente, `J` justificado…) y notas enteras por
actividad. Hoy lee listas en Excel/CSV con columnas de carné y nombre, y no tiene forma de importar asistencia ni
notas desde otro programa.

**[DECIDIR] Cómo se pasan los datos.** Se propone un **archivo de intercambio** sencillo y documentado
(`.aula.json`, versión 1) con:

```json
{
  "formato": "aula-sin-internet/intercambio",
  "version": 1,
  "grupo": {"nombre": "Taller de Algoritmos · G1", "institucion": "Inst. A"},
  "estudiantes": [{"carne": "2026-0001", "nombre": "Ana Ejemplo Pérez"}],
  "asistencia": [{"carne": "2026-0001", "fecha": "2027-02-03", "estado": "presente"}],
  "notas": [{"carne": "2026-0001", "actividad": "Sondeo unidad 1", "puntos": 8, "de": 10}]
}
```

- **De Asistente Docente hacia aquí:** el grupo se importa con la misma lista Excel/CSV que ya usa (funciona hoy),
  y más adelante con el archivo de intercambio.
- **De aquí hacia Asistente Docente:** hace falta **agregarle a Asistente Docente** «Importar asistencia y notas»
  que lea este archivo, empareje por carné y deje las diferencias para que el docente decida (como ya hace con el
  teléfono). Es un cambio en el otro proyecto; se hace cuando usted lo indique.
- La asistencia se pasa como estado (`presente`, `ausente`, `justificado`, `tarde`) y Asistente Docente la traduce a
  los códigos del perfil de cada institución.
- Nunca se lee ni se escribe directamente la base de datos de Asistente Docente.

---

## 8. Modelo de datos (SQLite)

Fechas en ISO 8601 UTC; identificadores de texto aleatorios; borrado lógico (`borrado_en`) en lo que el docente
puede deshacer. Migraciones numeradas, aplicadas al arrancar.

```sql
-- Grupos y estudiantes (M1)
grupo(id, nombre, asignatura, institucion, archivado, creado_en, actualizado_en, borrado_en)
estudiante(id, grupo_id → grupo, carne NULL, nombre, orden, retirado, creado_en, actualizado_en, borrado_en)

-- Teléfonos vinculados (M1)
dispositivo(id, grupo_id → grupo, estudiante_id → estudiante NULL,
            token_hash UNIQUE, estado CHECK IN ('activo','pendiente','expulsado','liberado'),
            descripcion,          -- «Android · Chrome», sacado del agente de usuario, sin modelo exacto
            creado_en, visto_en)

-- Clases (M1)
clase(id, grupo_id → grupo, fecha, abierta_en, cerrada_en NULL,
      ip, puerto, punto_de_acceso_propio)          -- la clave HMAC NO se guarda: vive en memoria
conexion(id, clase_id → clase, dispositivo_id → dispositivo, entro_en, salio_en NULL)
                                                   -- para el panel y para medir la red

-- Asistencia (M2)
asistencia(id, clase_id → clase, estudiante_id → estudiante,
           estado CHECK IN ('presente','tarde','ausente','justificado'),
           via CHECK IN ('codigo','qr','docente'), dispositivo_id NULL, marcada_en,
           UNIQUE(clase_id, estudiante_id))

-- Preguntas (M3)
banco(id, grupo_id NULL → grupo, titulo, creado_en, actualizado_en, borrado_en)
pregunta(id, banco_id → banco, orden, tipo CHECK IN ('opcion','verdadero_falso','corta'),
         enunciado, imagen NULL, opciones JSON, correctas JSON, segundos NULL, puntos)
lanzamiento(id, clase_id → clase, pregunta_id → pregunta, modo CHECK IN ('juego','sondeo'),
            abierto_en, cerrado_en NULL)
respuesta(id,                          -- identificador generado en el teléfono: reintentos sin duplicados
          lanzamiento_id → lanzamiento, estudiante_id → estudiante, valor JSON,
          correcta NULL, milisegundos, puntos, recibida_en,
          UNIQUE(lanzamiento_id, estudiante_id))

-- Anónimo (M3): sin estudiante ni dispositivo
no_entendi(id, clase_id → clase, momento)
pregunta_anonima(id, clase_id → clase, texto, recibida_en, estado CHECK IN ('nueva','respondida','oculta'))

-- Ajustes
ajuste(clave PRIMARY KEY, valor JSON)      -- red elegida por nombre de red, puerto, etc.
```

Lo que **no** se guarda: la clave HMAC de la asistencia, quién mandó algo anónimo, direcciones MAC, modelo exacto
del teléfono.

---

## 9. Decisiones para el autor

Aceptadas como se proponen al empezar el desarrollo (13/12/2026). Si el autor cambia alguna, se corrige aquí.

| # | Decisión | Propuesta |
|---|---|---|
| D-1 | Nombre y carpeta | «Aula sin internet», carpeta `aula-sin-internet` |
| D-2 | Motor en Python o en Rust | **Python**, PyInstaller en modo carpeta (6.1) |
| D-3 | Página del estudiante | **Preact**, menos de 60 KB comprimida |
| D-4 | Navegador mínimo | **Chrome 80 / Android 8, Safari iOS 14** (sección 1) |
| D-5 | Puerto de estudiantes | **8800** fijo, 8801–8809 de respaldo (R-2) |
| D-6 | Proyector | **Segunda ventana de Tauri** (6.1) |
| D-7 | Punto de acceso | **Camino principal.** Automático en Linux; en Windows, Wi-Fi Direct en modo «legacy» si la prueba en equipos reales sale bien; router de viaje para más teléfonos (R-3) |
| D-8 | Portal cautivo para que el teléfono abra solo la clase | **Más adelante**, después de medirlo (R-4) |
| D-9 | Asistencia | **Código corto escrito** como principal, QR como atajo (R-7) |
| D-10 | Firewall de Windows | **Guiar**, sin pedir permisos de administrador al instalar (R-6) |
| D-11 | Lista de nombres visible a quien entra | **Sí, solo con la clase abierta**; alternativa: escribir el carné (5.1) |
| D-12 | Nombres en el código | **Español** (alternativa: inglés como Asistente Docente) (6.3) |
| D-13 | Intercambio con Asistente Docente | **Archivo `.aula.json`** + agregar su importación en Asistente Docente cuando usted lo diga (sección 7) |

### Marcas [DECIDIR] que quedan en el texto

Estas marcas ya tienen respuesta en la tabla de arriba; se lista aquí para que no queden sueltas. Si el autor
cambia alguna decisión, se actualiza la marca y la tabla juntas.

| Marca (sección) | Qué pregunta | Respuesta |
|---|---|---|
| Sección 1, mínimos de navegador | ¿Hasta qué versión de JavaScript se compila la página del estudiante? | D-4 aceptada: Chrome 80 / Android 8, Safari iOS 14 |
| R-2, puerto fijo | ¿Qué puerto usa el servidor de estudiantes? | D-5 aceptada: 8800 fijo, 8801–8809 de respaldo |
| R-4, portal cautivo | ¿La app responde las comprobaciones de internet del teléfono? | D-8 aceptada: más adelante, después de medirlo en teléfonos reales |
| R-6, firewall de Windows | ¿El instalador pide permisos de administrador? | D-10 aceptada: no; se guía al docente |
| R-12, versión de JavaScript | ¿A qué se compila Preact (ES2017 propuesto)? | Depende de la marca de la sección 1; con D-4 aceptada queda fijada |
| 5.1, lista de nombres | ¿Se muestran los nombres a quien entra? | D-11 aceptada: sí, solo con la clase abierta |
| 6.3, nombres en el código | ¿Español o inglés en tablas y funciones? | D-12 aceptada: español, sin tildes ni ñ |
| Sección 7, formato de intercambio | ¿Cómo se pasan los datos con Asistente Docente? | D-13 aceptada: archivo `.aula.json` versión 1 |

---

## 10. Cómo se prueba

- **Motor:** pytest; una base en memoria por prueba; los dos servidores probados por separado. Pruebas de que el
  servidor de estudiantes no responde rutas del docente y de que el puerto queda cerrado al cerrar la clase.
- **Asistencia:** códigos por ventana con un reloj falso (ventana actual y anterior aceptadas, la siguiente y las
  viejas no).
- **Simulador de estudiantes** (R-8): N clientes que entran, eligen nombre, marcan, responden, se desconectan y
  vuelven; comprueba que no se pierde ni se duplica ninguna respuesta.
- **Página del estudiante:** Playwright con varios navegadores a la vez (vista de teléfono 360 × 640, Chromium y
  WebKit), red lenta simulada y desconexiones a mitad de una pregunta.
- **Accesibilidad:** revisión automática (axe) en la página del estudiante y en el escritorio; contraste AA;
  la página se puede ampliar al 200 % sin perder nada.
- **En el mundo real** (manual, antes de cada versión): el punto de acceso de una laptop con Linux y otra con
  Windows, sin internet, con teléfonos reales (Android viejo y nuevo, iPhone); un router con aislamiento de
  clientes; Windows con el firewall recién instalado.

## 11. Orden de trabajo

1. Este documento, revisado y con las decisiones de la sección 9 tomadas.
2. **Prueba del punto de acceso en equipos reales**, antes del esqueleto, porque todo depende de ella: un programa
   pequeño que crea la red en Linux y en Windows (Wi-Fi Direct en modo «legacy»), sirve una página de prueba y
   cuenta cuántos teléfonos llegan. En Windows la tiene que correr el autor en una laptop real: las computadoras
   de GitHub Actions no tienen Wi-Fi.
3. Esqueleto: escritorio, motor con sus dos servidores, página del estudiante, QR de entrada y un estudiante de prueba
   que entra desde el navegador. README, manual, guía para contribuir, plantillas de problemas, licencia, AGENTS.md.
4. M1, M2 y M3, cada uno probado con el simulador y en el navegador con vista de teléfono.
5. Después, M4 a M10 en el orden de la sección 2, preguntando antes de empezar cada uno.
