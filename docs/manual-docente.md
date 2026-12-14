# Manual del docente

> La app está en sus primeros pasos. Este manual crece con ella: hoy explica lo que ya funciona.

## Antes de la primera clase

1. **Cree su grupo.** Toque «Nuevo grupo» y escriba el nombre. Para la lista de estudiantes tiene dos caminos:
   - **«Importar de Excel o CSV»**: elija el archivo de su lista. La app busca sola las columnas de carné, nombre o
     apellidos y nombres, y le muestra la lista antes de agregarla: quién se agrega, quién está repetido y qué
     filas no entendió. Los archivos `.xls` antiguos no se leen: ábralo en Excel o LibreOffice y guárdelo como
     `.xlsx`.
   - **Pegar los nombres**, uno por línea.
2. **Pruebe con su propio teléfono.** Abra la clase y lea el código QR con la cámara de su teléfono. Si la página
   abre, sus estudiantes también podrán entrar.

## Su lista

En la pantalla del grupo puede:

- **Importar** más estudiantes de un archivo o **agregar** uno a mano. Los que ya están no se repiten.
- **Editar** el nombre o el carné de un estudiante.
- Marcar a un estudiante como **retirado** si dejó el curso: deja de aparecer en la lista del teléfono, pero se
  conserva lo que hizo. Lo encuentra abajo, en «Retirados», y lo puede devolver a la lista.
- **Quitar de la lista** a alguien que no era de ese grupo.
- Cambiar el orden con las flechas ↑ ↓.
- **Archivar el grupo** cuando termine el curso. No se borra nada: lo encuentra en «Grupos archivados».

## La Wi-Fi del aula

Si su escuela no tiene Wi-Fi, la computadora puede crear la red del aula. En «Wi-Fi del aula» (abajo, en la barra
lateral) ve y cambia su nombre y su clave. La red se crea al abrir la clase y se apaga al cerrarla. Los teléfonos
que se conectaron una vez se conectan solos las clases siguientes, mientras no cambie el nombre ni la clave.

- La computadora **se desconecta de su Wi-Fi** mientras la clase está abierta. Al abrir la clase, la app le avisa.
- Aguanta unos **25 teléfonos**. Para grupos más grandes conviene un router de viaje.
- **En Windows**, por ahora, la app no crea la red: use la Wi-Fi de la escuela o un router de viaje. Estamos
  probando cómo hacerlo.

## Abrir la clase

1. Elija el grupo y toque **«Abrir la clase»**.
2. Elija cómo se conectan sus estudiantes: **«Crear la Wi-Fi del aula desde esta computadora»** o la Wi-Fi que ya
   hay.
3. Toque **«Mostrar en el proyector»**. Con la Wi-Fi del aula, el proyector muestra dos códigos: primero el de la
   Wi-Fi (con el nombre y la clave en grande) y después el de la clase. Abajo dice cuántos estudiantes están
   conectados.

## Cómo entran sus estudiantes

1. Se conectan a la Wi-Fi del aula (con el primer código QR, o escribiendo el nombre y la clave).
2. Leen el código QR de la clase con la cámara del teléfono (o escriben la dirección en el navegador).
3. Buscan su nombre en la lista, lo tocan y confirman «Sí, soy yo».

Solo la primera vez: después, el teléfono los recuerda.

**Si el teléfono dice «Sin internet» y no abre la página:** que toque «Mantener conexión» en el aviso de la Wi-Fi o
que apague los datos móviles un momento. La Wi-Fi del aula no tiene internet, y algunos teléfonos se van a los
datos móviles sin avisar.

## Durante la clase

En el panel ve cada teléfono que entró, con su nombre y si sigue conectado.

- **«Un teléfono nuevo dice ser…»**: alguien eligió un nombre que ya había entrado desde otro teléfono. Si el
  estudiante cambió de teléfono, toque **«Sí, cambió de teléfono»**. Si no es esa persona, toque **«No es esa
  persona»**: ese teléfono vuelve a la lista.
- **«Es de otro estudiante»**: el teléfono entró con un nombre equivocado. Elija a quién pertenece y queda
  corregido sin que el estudiante haga nada.
- **«Que vuelva a elegir»**: el teléfono olvida el nombre y el estudiante elige otra vez.
- **«Quitar el acceso»**: ese teléfono no puede volver a entrar al grupo. Se puede deshacer con «Devolver el
  acceso».
- **«Que todos vuelvan a elegir»** (en la pantalla del grupo): todos los teléfonos del grupo olvidan el nombre. Sirve
  si hubo muchas confusiones.

### ¿No entran los teléfonos?

Toque **«¿No entran los teléfonos?»** en el panel. La app revisa su computadora y le dice qué puede estar pasando:
el firewall, la red marcada como «pública» en Windows, o una Wi-Fi que no deja que los teléfonos vean a la
computadora. Si pasan dos minutos y no llega ningún teléfono, el panel se lo ofrece solo.

## Pasar lista

1. Con la clase abierta, en la pestaña **«Asistencia»** del panel, toque **«Pasar lista»**. Si quiere, marque
   «Contar como tarde a quien marque después de … minutos».
2. Toque **«Mostrar en el proyector»**. El proyector muestra un código de 4 letras que **cambia cada 15 segundos**,
   y su código QR.
3. En la página de la clase que ya tienen abierta, sus estudiantes escriben el código y tocan **«Estoy
   presente»**. También pueden leer el QR con la cámara: si lo abre el mismo navegador, marca solo.
4. En el panel ve en grande cuántos están en clase. **Cuente las personas en el aula**: si son menos, alguien marcó
   por otro.
5. Toque **«Terminar de pasar lista»**. Quien no marcó queda como ausente.

Puede cambiar cualquier marca a mano (presente, tarde, ausente o justificado), también después de terminar.
Lo que marca a mano no lo cambia el teléfono del estudiante. Si hace falta, toque «Volver a abrir».

### Lo que la asistencia no puede impedir

- Un estudiante con **dos teléfonos** puede marcar a un compañero que nunca eligió su nombre en esta app. Por eso
  conviene contar las personas y compararlas con el número grande del panel.
- Alguien **justo afuera del aula**, al alcance de la Wi-Fi, puede recibir el código por mensaje y marcar. Que el
  código cambie cada 15 segundos solo impide que se mande a alguien lejos.

### Ver y exportar la asistencia

En la pantalla del grupo, pestaña **«Asistencia»**, está cada clase en que pasó lista, con una columna por clase.
Ahí puede corregir marcas y exportar:

- **«Exportar a Excel»** o **«Exportar a CSV»**: una fila por estudiante, una columna por clase y los totales.
- **«Archivo para Asistente Docente»**: un archivo `.aula.json` con la lista y la asistencia, para pasarla a
  Asistente Docente (que todavía no lo lee: está pendiente).

## Preguntas en vivo

### Preparar las preguntas

En **«Preguntas»** (abajo, en la barra lateral) arme bancos de preguntas. Un banco puede ser de un grupo o servir
para todos. Hay tres tipos:

- **Opción múltiple**: de 2 a 6 opciones. Marque la correcta; si hay varias, marque todas (el estudiante tiene que
  elegirlas todas para acertar).
- **Verdadero o falso.**
- **Respuesta corta**: escriba las respuestas que acepta, una por línea. No importan mayúsculas, tildes ni espacios
  de más: «PUSH» vale igual que «push».

Puede agregar una imagen al enunciado. La app la achica para no cargar la Wi-Fi.

Para compartir un banco con un colega, use **«Exportar para compartir»** y mándele el archivo; él lo abre con
**«Importar un banco»**.

### En clase

En el panel, pestaña **«Preguntas»**:

- **«Jugar con este banco»**: un juego con todas las preguntas, en orden. Cada pregunta tiene tiempo; acertar suma
  más puntos cuanto antes se responde. Cuando responden todos los conectados, la pregunta se cierra sola. El
  proyector muestra la pregunta con colores, formas y letras, y al cerrar, cuántos eligieron cada opción y cuál era
  la correcta. Entre preguntas puede **«Mostrar la tabla»** con los cinco primeros. Al terminar, el proyector
  muestra la tabla final.
- **«Sondeo»** junto a una pregunta, o **«Sondeo rápido…»** para escribir una en el momento: una sola pregunta, sin
  tiempo ni puntos, para saber qué piensa el grupo. Usted la cierra.

En el teléfono, el estudiante ve el enunciado y botones grandes. Si la red se corta justo al responder, el
teléfono vuelve a mandar la respuesta solo, sin contarla dos veces.

**«Quitar del proyector»**, arriba en el panel, vuelve a mostrar cómo entrar a la clase.

### «No entendí» y preguntas anónimas

Abajo, en el teléfono, siempre están **«No entendí»** y **«Preguntar»**.

- Arriba en el panel ve cuántos tocaron «No entendí» en los últimos 2 minutos. Cada teléfono suma una vez cada
  2 minutos.
- Las preguntas llegan a la pestaña **«Anónimas»**. Puede **proyectarlas**, marcarlas como **respondidas** u
  **ocultarlas**. Cada teléfono puede mandar hasta 3 cada 2 minutos.

**Qué quiere decir «anónimo».** La app no guarda ni le muestra quién mandó el «no entendí» o la pregunta. En el
momento de recibirla, la app sí sabe de qué teléfono vino (lo necesita para poner el límite); eso queda solo en la
memoria y se olvida. Igual, como en cualquier aula, alguien puede ver la pantalla del compañero.

### Resultados

En la pantalla del grupo, pestaña **«Preguntas»**, están los juegos y sondeos. En un juego ve, por estudiante,
qué preguntas acertó, sus aciertos y sus puntos, y puede exportarlo a Excel o CSV. El archivo para Asistente
Docente (pestaña «Asistencia») incluye cada juego como nota: aciertos sobre el total de preguntas.

## Cerrar la clase

Toque **«Cerrar la clase»**. Los teléfonos ven «La clase terminó» y su computadora deja de estar abierta a la red:
nadie puede entrar hasta que abra otra clase. Si estaba pasando lista, la lista se termina. Si la app creó la
Wi-Fi del aula, la apaga. Si cierra la app sin
cerrar la clase, la clase se cierra sola.

## Respaldos

En «Respaldos» toque **«Hacer un respaldo ahora»**: se guarda una copia de todos sus grupos y de lo que pasó en sus
clases. La pantalla le dice en qué carpeta queda; cópiela también a una memoria USB.

Para volver a un respaldo, toque **«Volver a este respaldo»**. Lo que hizo después de esa fecha se pierde, pero antes
la app guarda una copia de lo que hay ahora, por si se equivocó.

## Privacidad

Todo queda en su computadora. La app no tiene cuentas, no usa internet y no manda datos a nadie.

## Lo que todavía no hace

- Crear la Wi-Fi del aula en Windows.
- Entregas, material, examen en el teléfono y lo demás de la lista del proyecto.
- Asistente Docente todavía no lee el archivo de asistencia.
