"""Escenarios A, B y C: mismos criterios, distintos pesos."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from easytimes import rutas


@lru_cache(maxsize=4)
def _cargar(ruta: str) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def config(ruta: str | Path = rutas.CONFIG) -> dict:
    return _cargar(str(ruta))


def pesos(escenario: str, ruta: str | Path = rutas.CONFIG) -> dict[str, int]:
    return dict(config(ruta)["escenarios"][escenario]["pesos"])


def nombres(ruta: str | Path = rutas.CONFIG) -> dict[str, str]:
    return {k: v["nombre"] for k, v in config(ruta)["escenarios"].items()}


def descripcion_criterios(ruta: str | Path = rutas.CONFIG) -> dict[str, str]:
    return dict(config(ruta)["criterios"])
