"""Movimientos de vecindario compartidos por la búsqueda local y la mutación del AG."""

from __future__ import annotations

import random

from easytimes.solvers.base import Contexto, Solucion


def mover_hora(cx: Contexto, sol: Solucion, rng: random.Random, curso: str | None = None) -> None:
    """Cambia una hora de un curso a otra franja válida del docente (y quizá de aula)."""
    curso = curso or rng.choice(list(sol.horas))
    us = sol.horas[curso]
    if not us:
        return
    u = rng.choice(us)
    cand = list(cx.franjas(curso, sol.docente[curso]))
    if not cand:
        return
    u[0] = rng.choice(cand)
    if rng.random() < 0.3 or u[1] not in cx.aulas[curso]:
        u[1] = rng.choice(cx.aulas_pref[curso] if rng.random() < 0.8 else cx.aulas[curso])


def intercambiar(cx: Contexto, sol: Solucion, rng: random.Random) -> None:
    """Intercambia las franjas de dos horas del mismo grupo."""
    inst = cx.inst
    g = rng.choice(list(inst.grupos))
    cursos = [c for c in sol.horas if inst.cursos[c].grupo == g and sol.horas[c]]
    if len(cursos) < 2:
        return
    c1, c2 = rng.sample(cursos, 2)
    u1, u2 = rng.choice(sol.horas[c1]), rng.choice(sol.horas[c2])
    u1[0], u2[0] = u2[0], u1[0]


def cambiar_docente(cx: Contexto, sol: Solucion, rng: random.Random) -> None:
    inst = cx.inst
    opciones = [c for c in sol.horas if len(inst.cursos[c].docentes) > 1]
    if not opciones:
        return
    c = rng.choice(opciones)
    otros = [d for d in inst.cursos[c].docentes if d != sol.docente[c]]
    sol.docente[c] = rng.choice(otros)


def cambiar_aula(cx: Contexto, sol: Solucion, rng: random.Random) -> None:
    c = rng.choice(list(sol.horas))
    if sol.horas[c] and cx.aulas[c]:
        rng.choice(sol.horas[c])[1] = rng.choice(cx.aulas[c])


def unificar_aula(cx: Contexto, sol: Solucion, rng: random.Random) -> None:
    """Pone todas las horas de un curso en la misma aula (estabilidad)."""
    c = rng.choice(list(sol.horas))
    if sol.horas[c] and cx.aulas_pref[c]:
        a = rng.choice([u[1] for u in sol.horas[c] if u[1]] or cx.aulas_pref[c])
        for u in sol.horas[c]:
            u[1] = a


MOVIMIENTOS = [
    (mover_hora, 0.45),
    (intercambiar, 0.25),
    (cambiar_docente, 0.12),
    (cambiar_aula, 0.10),
    (unificar_aula, 0.08),
]


def cursos_en_conflicto(cx: Contexto, sol: Solucion) -> list[str]:
    """Cursos con alguna hora en choque (grupo/docente/aula) o fuera de disponibilidad."""
    inst = cx.inst
    grupo: dict[tuple[str, int], int] = {}
    docente: dict[tuple[str, int], int] = {}
    aula: dict[tuple[str, int], int] = {}
    for g, frs in cx.bloq_grupo.items():
        for t in frs:
            grupo[(g, t)] = grupo.get((g, t), 0) + 1
    for c, us in sol.horas.items():
        g, d = inst.cursos[c].grupo, sol.docente[c]
        for t, a in us:
            grupo[(g, t)] = grupo.get((g, t), 0) + 1
            docente[(d, t)] = docente.get((d, t), 0) + 1
            aula[(a, t)] = aula.get((a, t), 0) + 1
    malos = []
    for c, us in sol.horas.items():
        g, d = inst.cursos[c].grupo, sol.docente[c]
        disp = cx.disp[d]
        if any(grupo[(g, t)] > 1 or docente[(d, t)] > 1 or aula[(a, t)] > 1 or t not in disp for t, a in us):
            malos.append(c)
    return malos


def intercambiar_conflicto(cx: Contexto, sol: Solucion, rng: random.Random, curso: str) -> None:
    """Lleva una hora en conflicto a la franja de otra hora del mismo grupo y viceversa."""
    inst = cx.inst
    g = inst.cursos[curso].grupo
    otros = [c for c in sol.horas if c != curso and inst.cursos[c].grupo == g and sol.horas[c]]
    if not otros or not sol.horas[curso]:
        return
    u1 = rng.choice(sol.horas[curso])
    validas = cx.franjas(curso, sol.docente[curso])
    cand = [(c, u) for c in otros for u in sol.horas[c] if u[0] in validas]
    if not cand:
        return
    _, u2 = rng.choice(cand)
    u1[0], u2[0] = u2[0], u1[0]


def vecino(cx: Contexto, sol: Solucion, rng: random.Random, conflicto: list[str] | None = None) -> Solucion:
    nuevo = sol.copia()
    if conflicto and rng.random() < 0.7:
        c = rng.choice(conflicto)
        if rng.random() < 0.5:
            mover_hora(cx, nuevo, rng, c)
        else:
            intercambiar_conflicto(cx, nuevo, rng, c)
        return nuevo
    r = rng.random()
    acum = 0.0
    for f, p in MOVIMIENTOS:
        acum += p
        if r <= acum:
            f(cx, nuevo, rng)
            break
    return nuevo
