"""Registro de métodos de solución. Todos devuelven un ``Horario`` que luego
revisa el validador común."""

from __future__ import annotations

from easytimes.domain import Horario, Instancia

METODOS = {
    "cpsat": "CP-SAT",
    "ag": "Algoritmo genético",
    "bl": "Búsqueda local",
}


def resolver(metodo: str, inst: Instancia, escenario: str = "C", tiempo: float = 30.0, semilla: int = 0, progreso=None, **kw) -> Horario:
    if metodo == "cpsat":
        from easytimes.solvers import cpsat

        return cpsat.resolver(inst, escenario, tiempo, semilla, progreso=progreso, **kw)
    if metodo == "ag":
        from easytimes.solvers import genetico

        return genetico.resolver(inst, escenario, tiempo, semilla, progreso=progreso, **kw)
    if metodo == "bl":
        from easytimes.solvers import busqueda_local

        return busqueda_local.resolver(inst, escenario, tiempo, semilla, progreso=progreso, **kw)
    raise ValueError(f"Método desconocido: {metodo}")
