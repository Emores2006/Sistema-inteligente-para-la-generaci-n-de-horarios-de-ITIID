"""Reprogramación (I4): ante un cambio, fijar lo que no se toca y mover lo menos posible.

Ejemplo del documento: "el docente A ya no puede los miércoles".
"""

from __future__ import annotations

import copy
import time

from easytimes.domain import Horario, Instancia, Preferencia
from easytimes.validator.validador import sesiones_movidas


def con_indisponibilidad(inst: Instancia, docente: str, dias: list[int], bloques: list[int] | None = None, origen: str = "") -> Instancia:
    """Copia de la instancia con una restricción dura nueva para el docente."""
    nueva = copy.deepcopy(inst)
    bl = bloques if bloques else list(range(inst.n_bloques))
    franjas = {inst.franja(d, b) for d in dias for b in bl}
    nueva.preferencias.append(Preferencia(docente, "no_disponible", franjas, 1, origen or "reprogramación"))
    return nueva


def reprogramar(inst: Instancia, base: Horario, escenario: str = "C", tiempo: float = 30.0, fijar_no_afectados: bool = True, peso_cambio: int = 1000, progreso=None) -> Horario:
    from easytimes.solvers import cpsat
    inicio = time.monotonic()
    h = cpsat.resolver(inst, escenario, tiempo * 0.6 if fijar_no_afectados else tiempo, base=base, peso_cambio=peso_cambio, fijar_no_afectados=fijar_no_afectados, progreso=progreso)
    modo = "fijando cursos no afectados" if fijar_no_afectados else "penalizando cambios"
    if not h.sesiones and fijar_no_afectados and tiempo - (time.monotonic()-inicio) >= 1:
        # si fijar hace el problema infactible, se permite mover cualquier curso
        h = cpsat.resolver(inst, escenario, tiempo - (time.monotonic()-inicio), base=base, peso_cambio=peso_cambio, fijar_no_afectados=False, progreso=progreso)
        modo = "penalizando cambios (sin solución en el primer intento)"
    h.segundos = time.monotonic()-inicio
    h.metodo = "CP-SAT (reprogramación)"
    h.meta["modo"] = modo
    h.meta["sesiones_movidas"] = sesiones_movidas(base, h) if h.sesiones else None
    return h
