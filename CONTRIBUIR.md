# Cómo contribuir

Gracias por querer ayudar. Este proyecto es para docentes de Centroamérica que trabajan en aulas sin internet, con
computadoras modestas y estudiantes con teléfonos baratos. Todo lo que se agrega se piensa para ese caso.

## Reglas

- **Todo en español**: la interfaz, los mensajes de error, los comentarios del código, la documentación y los
  mensajes de commit. Se escribe para un docente que no es programador: de usted, frases cortas, sin jerga.
- **Nunca datos reales.** Ni nombres de estudiantes, ni carnés, ni notas, ni nombres de instituciones reales: en el
  código, las pruebas, las imágenes o la documentación. Use datos inventados («Ana Ejemplo Pérez», «Inst. A»).
- **Nada sale de la computadora del docente.** Sin cuentas, sin nube, sin telemetría, sin recursos de internet
  (CDN, fuentes de Google) en ninguna página.
- **Liviano.** La página del estudiante debe pesar menos de 60 KB comprimida y funcionar en un Android 8.
- **Accesible.** Nombres accesibles en todos los controles, contraste WCAG AA y letra que se pueda ampliar.
- **Con pruebas.** Todo cambio del motor lleva su prueba con pytest.
- **Funciones nuevas: primero se conversan** en un problema («issue»), antes de escribir el código.

## Cómo se arranca

Lo explica [AGENTS.md](AGENTS.md), sección «Cómo se trabaja».

Versiones verificadas (28/12/2026, Linux): el motor con Python 3.14 y las 62 pruebas en verde; la página del
estudiante y el escritorio con Node 26; el lado Rust con cargo 1.101. El motor pide Python 3.12 o posterior;
las pruebas automáticas (`.github/workflows/ci.yml`) corren el motor con Python 3.12, 3.13 y 3.14 y las apps
con Node 22, para probar los extremos.

## Cómo proponer un cambio

1. Abra un problema que describa qué quiere cambiar y por qué.
2. Haga su cambio en una rama propia.
3. Corra las pruebas (`AGENTS.md`, «Comprobar»).
4. Abra la solicitud de cambios («pull request») y diga cómo lo probó.

Al contribuir, acepta que su aporte se publique con la licencia GPL-3.0 del proyecto.
