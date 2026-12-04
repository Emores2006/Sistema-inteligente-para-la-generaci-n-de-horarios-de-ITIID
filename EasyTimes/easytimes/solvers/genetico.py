"""Algoritmo genético (R3).

* Representación: por curso, el docente y la lista de horas [franja, aula].
* Población inicial: construcciones aleatorizadas (MRV con ruido) + reparación.
* Aptitud: costo del validador común = violaciones duras × peso + penalización blanda.
* Selección: torneo de tamaño k.
* Cruce por grupo: el hijo hereda todos los cursos de cada grupo de uno de los
  padres; así se conserva la coherencia interna de cada grupo.
* Mutación: movimientos del vecindario (mover, intercambiar, docente, aula).
* Reparación tras cruce/mutación y elitismo.
"""

from __future__ import annotations

import random
import time

from easytimes.domain import Horario, Instancia
from easytimes.solvers.base import Contexto, Solucion
from easytimes.solvers.construccion import construir, reparar
from easytimes.solvers.vecindario import cursos_en_conflicto, vecino
from easytimes.validator import Validador

PARAMETROS = {
    "poblacion": 30,
    "torneo": 3,
    "prob_cruce": 0.9,
    "prob_mutacion": 0.4,
    "mutaciones_max": 3,
    "elite": 2,
    "prob_reparacion": 0.7,
}


def cruzar(inst: Instancia, a: Solucion, b: Solucion, rng: random.Random) -> Solucion:
    hijo = Solucion({}, {})
    origen = {g: (a if rng.random() < 0.5 else b) for g in inst.grupos}
    for c, curso in inst.cursos.items():
        p = origen[curso.grupo]
        hijo.docente[c] = p.docente[c]
        hijo.horas[c] = [list(u) for u in p.horas[c]]
    return hijo


def resolver(
    inst: Instancia,
    escenario: str = "C",
    tiempo: float = 30.0,
    semilla: int = 0,
    parametros: dict | None = None,
    progreso=None,
) -> Horario:
    t0 = time.time()
    P = {**PARAMETROS, **(parametros or {})}
    rng = random.Random(semilla)
    cx = Contexto.de(inst)
    val = Validador(inst, escenario)

    def evaluar(s: Solucion) -> float:
        return val.costo(s.a_horario())

    pob = []
    for i in range(P["poblacion"]):
        s = reparar(cx, construir(cx, rng, ruido=0.2 if i == 0 else 0.8), rng)
        pob.append((evaluar(s), s))
        if time.time() - t0 > tiempo * 0.3:
            break
    pob.sort(key=lambda x: x[0])
    generacion = 0
    historia = [(0.0, pob[0][0])]

    def torneo() -> Solucion:
        return min(rng.sample(pob, min(P["torneo"], len(pob))), key=lambda x: x[0])[1]

    while time.time() - t0 < tiempo:
        generacion += 1
        nueva = pob[: P["elite"]]
        while len(nueva) < P["poblacion"] and time.time() - t0 < tiempo:
            a, b = torneo(), torneo()
            hijo = cruzar(inst, a, b, rng) if rng.random() < P["prob_cruce"] else a.copia()
            if rng.random() < P["prob_mutacion"]:
                for _ in range(rng.randint(1, P["mutaciones_max"])):
                    hijo = vecino(cx, hijo, rng, cursos_en_conflicto(cx, hijo) if rng.random() < 0.3 else None)
            if rng.random() < P["prob_reparacion"]:
                hijo = reparar(cx, hijo, rng, pasadas=1)
            nueva.append((evaluar(hijo), hijo))
        nueva.sort(key=lambda x: x[0])
        pob = nueva
        if pob[0][0] < historia[-1][1]:
            historia.append((round(time.time() - t0, 2), pob[0][0]))
        if progreso:
            progreso(min(1.0, (time.time() - t0) / tiempo), pob[0][0])
    h = pob[0][1].a_horario("Algoritmo genético", escenario)
    h.segundos = time.time() - t0
    h.meta = {"generaciones": generacion, "semilla": semilla, "parametros": P, "historia": historia}
    return h
