-- Asistencia (M2). Se pasa lista dentro de una clase abierta; la clave del código vive solo en memoria.

-- asistencia_desde: cuándo se empezó a pasar lista (NULL: en esta clase no se pasó lista)
-- asistencia_hasta: cuándo se terminó (NULL mientras se está pasando)
-- tarde_desde: desde cuándo una marca cuenta como «tarde» (NULL: no hay hora límite)
ALTER TABLE clase ADD COLUMN asistencia_desde TEXT;
ALTER TABLE clase ADD COLUMN asistencia_hasta TEXT;
ALTER TABLE clase ADD COLUMN tarde_desde TEXT;

-- Una fila por estudiante marcado. Sin fila, en una clase en la que se pasó lista, el estudiante está ausente.
CREATE TABLE asistencia (
  id              TEXT PRIMARY KEY,
  clase_id        TEXT NOT NULL REFERENCES clase(id),
  estudiante_id   TEXT NOT NULL REFERENCES estudiante(id),
  estado          TEXT NOT NULL CHECK (estado IN ('presente','tarde','ausente','justificado')),
  via             TEXT NOT NULL CHECK (via IN ('codigo','qr','docente')),
  dispositivo_id  TEXT REFERENCES dispositivo(id),
  marcada_en      TEXT NOT NULL,
  UNIQUE (clase_id, estudiante_id)
);
CREATE INDEX idx_asistencia_dispositivo ON asistencia(clase_id, dispositivo_id);
