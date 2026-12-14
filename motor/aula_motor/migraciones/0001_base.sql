-- Base (M1): grupos, estudiantes, teléfonos vinculados y clases.
-- Fechas en ISO 8601 UTC. Borrado lógico (borrado_en) en lo que el docente puede deshacer.

CREATE TABLE grupo (
  id              TEXT PRIMARY KEY,
  nombre          TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
  asignatura      TEXT NOT NULL DEFAULT '',
  institucion     TEXT NOT NULL DEFAULT '',
  archivado       INTEGER NOT NULL DEFAULT 0 CHECK (archivado IN (0,1)),
  creado_en       TEXT NOT NULL,
  actualizado_en  TEXT NOT NULL,
  borrado_en      TEXT
);

CREATE TABLE estudiante (
  id              TEXT PRIMARY KEY,
  grupo_id        TEXT NOT NULL REFERENCES grupo(id),
  carne           TEXT,
  nombre          TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
  orden           INTEGER NOT NULL DEFAULT 0,
  retirado        INTEGER NOT NULL DEFAULT 0 CHECK (retirado IN (0,1)),
  creado_en       TEXT NOT NULL,
  actualizado_en  TEXT NOT NULL,
  borrado_en      TEXT
);
CREATE INDEX idx_estudiante_grupo ON estudiante(grupo_id, orden);

-- Un teléfono (un navegador) en un grupo. Del token solo se guarda su hash.
-- activo: vinculado a un estudiante · pendiente: espera que el docente lo apruebe
-- liberado: tiene que volver a elegir · expulsado: no puede volver a entrar al grupo
CREATE TABLE dispositivo (
  id              TEXT PRIMARY KEY,
  grupo_id        TEXT NOT NULL REFERENCES grupo(id),
  estudiante_id   TEXT REFERENCES estudiante(id),
  token_hash      TEXT NOT NULL UNIQUE,
  estado          TEXT NOT NULL CHECK (estado IN ('activo','pendiente','liberado','expulsado')),
  descripcion     TEXT NOT NULL DEFAULT '',
  creado_en       TEXT NOT NULL,
  visto_en        TEXT NOT NULL
);
CREATE INDEX idx_dispositivo_estudiante ON dispositivo(estudiante_id, estado);

-- Una clase abierta de un grupo. La clave del QR de asistencia no se guarda: vive en memoria.
CREATE TABLE clase (
  id                      TEXT PRIMARY KEY,
  grupo_id                TEXT NOT NULL REFERENCES grupo(id),
  fecha                   TEXT NOT NULL,
  abierta_en              TEXT NOT NULL,
  cerrada_en              TEXT,
  ip                      TEXT NOT NULL,
  puerto                  INTEGER NOT NULL,
  punto_de_acceso_propio  INTEGER NOT NULL DEFAULT 0 CHECK (punto_de_acceso_propio IN (0,1))
);

-- Cada vez que un teléfono se conecta a una clase: para el panel y para medir la red.
CREATE TABLE conexion (
  id              TEXT PRIMARY KEY,
  clase_id        TEXT NOT NULL REFERENCES clase(id),
  dispositivo_id  TEXT NOT NULL REFERENCES dispositivo(id),
  entro_en        TEXT NOT NULL,
  salio_en        TEXT
);
CREATE INDEX idx_conexion_clase ON conexion(clase_id);

CREATE TABLE ajuste (
  clave  TEXT PRIMARY KEY,
  valor  TEXT NOT NULL CHECK (json_valid(valor))
);
