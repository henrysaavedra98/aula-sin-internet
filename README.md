# Aula sin internet

**Su computadora es el servidor del aula.** Sus estudiantes entran desde el navegador del teléfono, por la Wi-Fi
que crea su propia computadora, **sin internet y sin instalar nada**.

> Nombre provisional. Proyecto en sus primeros pasos: todavía no hay una versión para usar en clase.

## Para qué sirve

1. Usted abre la clase en su computadora (Windows o Linux).
2. La computadora crea la Wi-Fi del aula y muestra un código QR en el proyector.
3. Cada estudiante lee el QR con la cámara del teléfono, elige su nombre de la lista una sola vez, y ya está dentro.
4. Todo lo que pasa en la clase queda guardado en su computadora. Nada se sube a internet.

### Lo que hará la primera versión

- **Grupos y listas** de estudiantes, importadas de Excel o CSV.
- **Asistencia con un código que cambia cada 15 segundos**: no sirve mandarlo por WhatsApp.
- **Preguntas en vivo** con un tablero en el proyector, botón anónimo de «no entendí» y preguntas anónimas.

Después: entregas de tareas con fotos del cuaderno, material para descargar, exámenes en el teléfono, laboratorio
de computación, pizarra en el teléfono, exposiciones y grupos de trabajo. El detalle está en
[docs/SRS-arquitectura.md](docs/SRS-arquitectura.md).

## Qué necesita

- Una computadora con **Windows 10 u 11 o Linux**, 8 GB de memoria, enchufada durante la clase.
- Que su tarjeta Wi-Fi pueda crear una red (casi todas las de los últimos años pueden).
- Estudiantes con un teléfono Android 8 o posterior, o un iPhone con iOS 14 o posterior. No necesitan saldo de
  datos.
- Para más de unos 25 estudiantes, un router de viaje barato (no necesita internet).

## Privacidad

- Sin cuentas, sin contraseñas, sin nube, sin publicidad y sin telemetría.
- Los datos de sus estudiantes no salen de su computadora.

## Documentos

- [Manual del docente](docs/manual-docente.md)
- [Requisitos y arquitectura](docs/SRS-arquitectura.md)
- [Cómo contribuir](CONTRIBUIR.md)
- [Guía para retomar el código](AGENTS.md)

## Licencia

Código abierto bajo la [Licencia Pública General de GNU, versión 3](LICENSE) (GPL-3.0). Puede usarlo, estudiarlo,
cambiarlo y compartirlo; si comparte una versión cambiada, debe compartirla con la misma licencia.
