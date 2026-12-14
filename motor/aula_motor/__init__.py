"""Motor de Aula sin internet.

Corre como proceso aparte de la app de escritorio. Tiene dos servidores:

* el del docente, solo en 127.0.0.1 y con token (`api_docente`);
* el de estudiantes, en la red del aula, solo con sus rutas y solo mientras una clase está abierta
  (`api_estudiante`).
"""

VERSION = "0.1.0"
