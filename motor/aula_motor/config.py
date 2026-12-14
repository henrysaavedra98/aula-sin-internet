"""Dónde se guardan los datos del docente en cada sistema."""

from __future__ import annotations

import os
import sys
from pathlib import Path

NOMBRE = "aula-sin-internet"


def carpeta_de_datos(elegida: str | None = None) -> Path:
    """La carpeta de datos: la que se pide (`--data-dir` o `AULA_DATA_DIR`) o la del sistema."""
    elegida = elegida or os.environ.get("AULA_DATA_DIR")
    if elegida:
        carpeta = Path(elegida)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        carpeta = Path(base) / "AulaSinInternet"
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        carpeta = Path(base) / NOMBRE
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta
