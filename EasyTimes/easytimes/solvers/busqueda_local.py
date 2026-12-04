"""Búsqueda local (R4): hill climbing con reinicios.

* Solución inicial: backtracking con heurística MRV + reparación.
* Vecindario: mover hora, intercambiar horas de un grupo, cambiar docente,
  cambiar/unificar aula.
* Aceptación: se acepta el vecino si no empeora el costo (permite movimientos
  laterales para salir de mesetas).
* Reinicio: tras ``paciencia`` iteraciones sin mejora se reinicia desde una
  perturbación de la mejor solución o, a veces, desde una construcción nueva.
"""

from __future__ import annotations

import random
import time

from easytimes.domain import Horario, Instancia
from easytimes.solvers.base import Contexto, Solucion
from easytimes.solvers.construccion import construir, reparar
from easytimes.solvers.vecindario import cursos_en_conflicto, vecino
from easytimes.validator import Validador


def inicial(cx: Contexto, val: Validador, rng: random.Random, intentos: int, limite: float, t0: float) -> tuple[Solucion, float]:
    """Mejor de varias construcciones MRV aleatorizadas (para en cuanto una es factible)."""
    mejor, costo = None, float("inf")
    for i in range(intentos):
        s = reparar(cx, construir(cx, rng, ruido=0.0 if i == 0 else 0.4), rng)
        c = val.costo(s.a_horario())
        if c < costo:
            mejor, costo = s, c
        if costo < val.peso_dura or time.time() - t0 > limite:
            break
    return mejor, costo


def resolver(
    inst: Instancia,
    escenario: str = "C",
    tiempo: float = 30.0,
    semilla: int = 0,
    paciencia: int = 1500,
    fuerza_perturbacion: int = 8,
    progreso=None,
) -> Horario:
    t0 = time.time()
    rng = random.Random(semilla)
    cx = Contexto.de(inst)
    val = Validador(inst, escenario)
    actual, costo_act = inicial(cx, val, rng, intentos=5, limite=tiempo * 0.2, t0=t0)
    mejor, costo_mejor = actual.copia(), costo_act
    iters = reinicios = sin_mejora = 0
    historia = [(0.0, costo_mejor)]
    conflicto = cursos_en_conflicto(cx, actual) if costo_act >= val.peso_dura else []
    while time.time() - t0 < tiempo:
        iters += 1
        cand = vecino(cx, actual, rng, conflicto)
        c = val.costo(cand.a_horario())
        if c <= costo_act:
            if c < costo_act:
                sin_mejora = 0
            else:
                sin_mejora += 1
            actual, costo_act = cand, c
            conflicto = cursos_en_conflicto(cx, actual) if c >= val.peso_dura else []
            if c < costo_mejor:
                mejor, costo_mejor = cand.copia(), c
                historia.append((round(time.time() - t0, 2), costo_mejor))
        else:
            sin_mejora += 1
        if sin_mejora >= paciencia:
            reinicios += 1
            sin_mejora = 0
            if rng.random() < 0.25:
                actual = reparar(cx, construir(cx, rng, ruido=0.6), rng)
            else:
                actual = mejor.copia()
                for _ in range(fuerza_perturbacion):
                    actual = vecino(cx, actual, rng)
                actual = reparar(cx, actual, rng, pasadas=1)
            costo_act = val.costo(actual.a_horario())
            conflicto = cursos_en_conflicto(cx, actual) if costo_act >= val.peso_dura else []
        if progreso and iters % 500 == 0:
            progreso(min(1.0, (time.time() - t0) / tiempo), costo_mejor)
    h = mejor.a_horario("Búsqueda local", escenario)
    h.segundos = time.time() - t0
    h.meta = {"iteraciones": iters, "reinicios": reinicios, "semilla": semilla, "historia": historia}
    return h
