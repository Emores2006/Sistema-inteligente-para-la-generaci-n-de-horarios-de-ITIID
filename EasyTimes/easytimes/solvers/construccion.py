"""Construcción de soluciones iniciales (R4).

1. Elección de docente por curso: menor dominio primero (cursos con menos
   docentes posibles), prefiriendo prioridad alta y capacidad restante.
2. Colocación de horas con backtracking y heurística de menor dominio (MRV):
   siempre se coloca la hora con menos franjas válidas restantes; los valores se
   prueban del más prometedor al menos. Si se agota el límite de nodos, lo que
   falta se completa con mínimo conflicto y se deja a la reparación.
"""

from __future__ import annotations

import random

from easytimes.solvers.base import Contexto, Ocupacion, Solucion, puntaje_local


def elegir_docentes(cx: Contexto, rng: random.Random, ruido: float = 0.0) -> dict[str, str]:
    inst = cx.inst
    usada: dict[str, int] = {d: 0 for d in inst.docentes}
    cursos = sorted(inst.cursos.values(), key=lambda c: (len(c.docentes), -c.horas, rng.random()))
    elegido: dict[str, str] = {}
    for c in cursos:
        def valor(d: str) -> float:
            libres = len(cx.franjas(c.id, d)) - usada[d]
            falta = max(0, c.horas - libres)
            return c.docentes[d] + 10 * falta + 3 * usada[d] / max(1, len(cx.disp[d])) + ruido * rng.random() * 3
        d = min(c.docentes, key=valor)
        elegido[c.id] = d
        usada[d] += c.horas
    return elegido


def construir(cx: Contexto, rng: random.Random, limite_nodos: int = 1_500, ruido: float = 0.0, docentes: dict[str, str] | None = None) -> Solucion:
    inst = cx.inst
    doc = docentes or elegir_docentes(cx, rng, ruido)
    oc = Ocupacion(cx)
    sol = Solucion(doc, {c: [] for c in inst.cursos})
    pendientes: list[str] = [c.id for c in inst.cursos.values() for _ in range(c.horas)]
    dominios = {c: cx.franjas(c, doc[c]) for c in inst.cursos}
    nodos = 0

    def dominio(curso: str) -> list[int]:
        return [t for t in dominios[curso] if oc.libre(curso, doc[curso], t) and oc.aula_libre(curso, t) is not None]

    def bt() -> bool:
        nonlocal nodos
        if not pendientes:
            return True
        nodos += 1
        if nodos > limite_nodos:
            return False
        # MRV: la hora con menos franjas válidas
        mejor_i, mejor_dom = -1, None
        vistos: dict[str, list[int]] = {}
        for i, c in enumerate(pendientes):
            if c not in vistos:
                vistos[c] = dominio(c)
            dom = vistos[c]
            if mejor_dom is None or len(dom) < len(mejor_dom):
                mejor_i, mejor_dom = i, dom
                if not dom:
                    break
        if not mejor_dom:
            return False
        curso = pendientes.pop(mejor_i)
        valores = sorted(mejor_dom, key=lambda t: puntaje_local(cx, oc, curso, doc[curso], t) + ruido * rng.random())
        for t in valores[:6]:
            aula = oc.aula_libre(curso, t, rng if ruido else None, _aula_habitual(sol, inst, curso))
            oc.poner(curso, doc[curso], t, aula)
            sol.horas[curso].append([t, aula])
            if bt():
                return True
            sol.horas[curso].pop()
            oc.quitar(curso, doc[curso], t, aula)
            if nodos > limite_nodos:
                break
        pendientes.insert(mejor_i, curso)
        return False

    if not bt():
        # completar con mínimo conflicto
        for curso in sorted(pendientes, key=lambda c: len(dominios[c])):
            cand = dominios[curso] or set(range(inst.n_franjas))
            t = min(cand, key=lambda t: (oc.conflictos(curso, doc[curso], t), puntaje_local(cx, oc, curso, doc[curso], t) + ruido * rng.random()))
            aula = oc.aula_libre(curso, t, rng) or rng.choice(cx.aulas[curso] or list(inst.aulas))
            oc.poner(curso, doc[curso], t, aula)
            sol.horas[curso].append([t, aula])
    return sol


def _aula_habitual(sol: Solucion, inst, curso: str) -> str | None:
    """Aula más usada por el grupo del curso (para estabilidad de aula)."""
    g = inst.cursos[curso].grupo
    cuenta: dict[str, int] = {}
    for c, us in sol.horas.items():
        if inst.cursos[c].grupo == g:
            for _, a in us:
                if a:
                    cuenta[a] = cuenta.get(a, 0) + 1
    return max(cuenta, key=cuenta.get) if cuenta else None


def reparar(cx: Contexto, sol: Solucion, rng: random.Random, pasadas: int = 2) -> Solucion:
    """Operador de reparación: reubica horas en conflicto a franjas libres."""
    inst = cx.inst
    oc = Ocupacion(cx).cargar(sol)
    for _ in range(pasadas):
        cambios = 0
        for curso, us in sol.horas.items():
            d = sol.docente[curso]
            for u in us:
                t, a = u
                oc.quitar(curso, d, t, a)
                ok_t = t in cx.disp[d] and oc.libre(curso, d, t)
                ok_a = a is not None and a in cx.aulas[curso] and t not in oc.aula[a]
                if ok_t and ok_a:
                    oc.poner(curso, d, t, a)
                    continue
                if ok_t:
                    a2 = oc.aula_libre(curso, t, rng, a)
                    if a2:
                        u[1] = a2
                        oc.poner(curso, d, t, a2)
                        cambios += 1
                        continue
                cand = [x for x in cx.franjas(curso, d) if oc.libre(curso, d, x) and oc.aula_libre(curso, x) is not None]
                if cand:
                    t2 = min(cand, key=lambda x: puntaje_local(cx, oc, curso, d, x) + 0.3 * rng.random())
                    a2 = oc.aula_libre(curso, t2, rng, a)
                    u[0], u[1] = t2, a2
                    oc.poner(curso, d, t2, a2)
                    cambios += 1
                else:
                    oc.poner(curso, d, t, a)
        if not cambios:
            break
    return sol
