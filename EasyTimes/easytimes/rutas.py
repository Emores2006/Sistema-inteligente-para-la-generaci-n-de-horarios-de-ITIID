"""Rutas por defecto del proyecto."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RESTRICCIONES = RAIZ / "restrictions"
CONFIG = RAIZ / "config" / "escenarios.json"
EXCEL_EJEMPLO = RAIZ / "requirements" / "datos_entrada.xlsx"
INSTANCIAS = RAIZ / "data" / "instancias"
SALIDAS = RAIZ / "data" / "salidas"
