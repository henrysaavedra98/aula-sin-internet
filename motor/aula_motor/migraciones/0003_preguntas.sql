-- Preguntas en vivo (M3): bancos, lanzamientos, respuestas y lo anónimo.

-- Banco de preguntas: de un grupo o general (grupo_id NULL).
CREATE TABLE banco (
  id              TEXT PRIMARY KEY,
  grupo_id        TEXT REFERENCES grupo(id),
  titulo          TEXT NOT NULL CHECK (length(trim(titulo)) > 0),
  creado_en       TEXT NOT NULL,
  actualizado_en  TEXT NOT NULL,
  borrado_en      TEXT
);

-- opciones y correctas en JSON. opcion: opciones = textos, correctas = índices.
-- verdadero_falso: opciones = ["Verdadero","Falso"], correctas = [0] o [1].
-- corta: opciones = [], correctas = respuestas aceptadas (textos).
CREATE TABLE pregunta (
  id              TEXT PRIMARY KEY,
  banco_id        TEXT NOT NULL REFERENCES banco(id),
  orden           INTEGER NOT NULL DEFAULT 0,
  tipo            TEXT NOT NULL CHECK (tipo IN ('opcion','verdadero_falso','corta')),
  enunciado       TEXT NOT NULL CHECK (length(trim(enunciado)) > 0),
  imagen          TEXT,                       -- data:image/… ya reducida por la app
  opciones        TEXT NOT NULL CHECK (json_valid(opciones)),
  correctas       TEXT NOT NULL CHECK (json_valid(correctas)),
  segundos        INTEGER,
  puntos          INTEGER NOT NULL DEFAULT 1000,
  creado_en       TEXT NOT NULL,
  actualizado_en  TEXT NOT NULL,
  borrado_en      TEXT
);
CREATE INDEX idx_pregunta_banco ON pregunta(banco_id, orden);

-- Un juego: varias preguntas de un banco seguidas, con puntaje acumulado.
CREATE TABLE partida (
  id              TEXT PRIMARY KEY,
  clase_id        TEXT NOT NULL REFERENCES clase(id),
  banco_id        TEXT NOT NULL REFERENCES banco(id),
  titulo          TEXT NOT NULL,
  empezada_en     TEXT NOT NULL,
  terminada_en    TEXT
);

-- Cada vez que una pregunta sale al aula. Guarda una copia de la pregunta: si después se edita, los resultados
-- no cambian. pregunta_id es NULL en un sondeo rápido escrito en el momento.
CREATE TABLE lanzamiento (
  id              TEXT PRIMARY KEY,
  clase_id        TEXT NOT NULL REFERENCES clase(id),
  partida_id      TEXT REFERENCES partida(id),
  pregunta_id     TEXT REFERENCES pregunta(id),
  modo            TEXT NOT NULL CHECK (modo IN ('juego','sondeo')),
  tipo            TEXT NOT NULL,
  enunciado       TEXT NOT NULL,
  imagen          TEXT,
  opciones        TEXT NOT NULL,
  correctas       TEXT NOT NULL,
  segundos        INTEGER,
  puntos          INTEGER NOT NULL,
  abierto_en      TEXT NOT NULL,
  cerrado_en      TEXT
);
CREATE INDEX idx_lanzamiento_clase ON lanzamiento(clase_id, abierto_en);

-- El id lo genera el teléfono: si reintenta después de una desconexión, no se duplica.
CREATE TABLE respuesta (
  id              TEXT PRIMARY KEY,
  lanzamiento_id  TEXT NOT NULL REFERENCES lanzamiento(id),
  estudiante_id   TEXT NOT NULL REFERENCES estudiante(id),
  valor           TEXT NOT NULL CHECK (json_valid(valor)),
  correcta        INTEGER,
  milisegundos    INTEGER NOT NULL,
  puntos          INTEGER NOT NULL DEFAULT 0,
  recibida_en     TEXT NOT NULL,
  UNIQUE (lanzamiento_id, estudiante_id)
);

-- Anónimo: sin estudiante ni teléfono.
CREATE TABLE no_entendi (
  id              TEXT PRIMARY KEY,
  clase_id        TEXT NOT NULL REFERENCES clase(id),
  momento         TEXT NOT NULL
);
CREATE INDEX idx_no_entendi_clase ON no_entendi(clase_id, momento);

CREATE TABLE pregunta_anonima (
  id              TEXT PRIMARY KEY,
  clase_id        TEXT NOT NULL REFERENCES clase(id),
  texto           TEXT NOT NULL CHECK (length(texto) BETWEEN 1 AND 280),
  recibida_en     TEXT NOT NULL,
  estado          TEXT NOT NULL DEFAULT 'nueva' CHECK (estado IN ('nueva','respondida','oculta'))
);
