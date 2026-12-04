"""Representación compartida por los métodos heurísticos (AG y búsqueda local).

Una *solución* guarda, por curso, el docente elegido y la lista de sus horas
como pares [franja, aula]. Se convierte a ``Horario`` para validarla.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from easytimes.domain import Horario, Instancia, Sesion


@dataclass
class Solucion:
    docente: dict[str, str]
    horas: dict[str, list[list]]  # curso -> [[franja, aula], ...]

    def copia(self) -> "Solucion":
        return Solucion(dict(self.docente), {c: [list(u) for u in us] for c, us in self.horas.items()})

    def a_horario(self, metodo: str = "", escenario: str = "C") -> Horario:
        ses = [Sesion(c, self.docente[c], t, a) for c, us in self.horas.items() for t, a in us]
        return Horario(ses, metodo, escenario)

    @staticmethod
    def desde_horario(inst: Instancia, h: Horario) -> "Solucion":
        doc: dict[str, str] = {}
        horas: dict[str, list[list]] = {c: [] for c in inst.cursos}
        for s in h.sesiones:
            if s.curso in inst.cursos:
                doc.setdefault(s.curso, s.docente)
                horas[s.curso].append([s.franja, s.aula])
        for c in inst.cursos.values():
            doc.setdefault(c.id, min(c.docentes, key=c.docentes.get))
        return Solucion(doc, horas)


@dataclass
class Contexto:
    """Datos precalculados de la instancia que usan las heurísticas."""

    inst: Instancia
    disp: dict[str, set[int]] = field(default_factory=dict)
    bloq_grupo: dict[str, set[int]] = field(default_factory=dict)
    bloq_aula: dict[str, set[int]] = field(default_factory=dict)
    aulas: dict[str, list[str]] = field(default_factory=dict)
    aulas_pref: dict[str, list[str]] = field(default_factory=dict)
    turno: dict[str, set[int]] = field(default_factory=dict)
    max_dia: int = 2

    @staticmethod
    def de(inst: Instancia) -> "Contexto":
        cx = Contexto(inst)
        cx.disp = {d: inst.disponibles_docente(d) for d in inst.docentes}
        cx.bloq_grupo = {g: inst.bloqueadas_grupo(g) for g in inst.grupos}
        cx.bloq_aula = {a: inst.bloqueadas_aula(a) for a in inst.aulas}
        for c in inst.cursos.values():
            validas = inst.aulas_validas(c)
            cx.aulas[c.id] = validas
            cx.aulas_pref[c.id] = [a for a in validas if inst.aulas[a].tipo == c.tipo_aula] or validas
        cx.turno = {g.id: {inst.franja(d, b) for d in range(inst.n_dias) for b in inst.turnos.get(g.turno, range(inst.n_bloques))} for g in inst.grupos.values()}
        cx.max_dia = int(inst.parametros.get("max_horas_materia_por_dia", 2))
        return cx

    def franjas(self, curso: str, docente: str) -> set[int]:
        c = self.inst.cursos[curso]
        return self.disp[docente] - self.bloq_grupo[c.grupo]


class Ocupacion:
    """Índices de ocupación para construir y reparar soluciones rápidamente."""

    def __init__(self, cx: Contexto):
        self.cx = cx
        self.grupo: dict[str, dict[int, int]] = {g: {} for g in cx.inst.grupos}
        self.docente: dict[str, dict[int, int]] = {d: {} for d in cx.inst.docentes}
        self.aula: dict[str, dict[int, int]] = {a: {} for a in cx.inst.aulas}
        self.dia: dict[tuple[str, int], int] = {}
        for g, frs in cx.bloq_grupo.items():
            for t in frs:
                self.grupo[g][t] = self.grupo[g].get(t, 0) + 1
        for a, frs in cx.bloq_aula.items():
            for t in frs:
                self.aula[a][t] = self.aula[a].get(t, 0) + 1

    @staticmethod
    def _inc(d: dict[int, int], t: int, k: int) -> None:
        v = d.get(t, 0) + k
        if v:
            d[t] = v
        else:
            d.pop(t, None)

    def poner(self, curso: str, docente: str, t: int, aula: str | None, k: int = 1) -> None:
        inst = self.cx.inst
        self._inc(self.grupo[inst.cursos[curso].grupo], t, k)
        self._inc(self.docente[docente], t, k)
        if aula is not None:
            self._inc(self.aula[aula], t, k)
        key = (curso, t // inst.n_bloques)
        self.dia[key] = self.dia.get(key, 0) + k

    def quitar(self, curso: str, docente: str, t: int, aula: str | None) -> None:
        self.poner(curso, docente, t, aula, -1)

    def cargar(self, sol: Solucion) -> "Ocupacion":
        for c, us in sol.horas.items():
            for t, a in us:
                self.poner(c, sol.docente[c], t, a)
        return self

    def libre(self, curso: str, docente: str, t: int) -> bool:
        inst = self.cx.inst
        return (
            t not in self.grupo[inst.cursos[curso].grupo]
            and t not in self.docente[docente]
            and self.dia.get((curso, t // inst.n_bloques), 0) < self.cx.max_dia
        )

    def conflictos(self, curso: str, docente: str, t: int) -> int:
        inst = self.cx.inst
        n = self.grupo[inst.cursos[curso].grupo].get(t, 0) + self.docente[docente].get(t, 0)
        n += max(0, self.dia.get((curso, t // inst.n_bloques), 0) + 1 - self.cx.max_dia)
        return n

    def aula_libre(self, curso: str, t: int, rng: random.Random | None = None, preferida: str | None = None) -> str | None:
        """Aula libre en t: primero la preferida, luego las del tipo preferido."""
        if preferida and preferida in self.cx.aulas[curso] and t not in self.aula[preferida]:
            return preferida
        for lista in (self.cx.aulas_pref[curso], self.cx.aulas[curso]):
            libres = [a for a in lista if t not in self.aula[a]]
            if libres:
                return rng.choice(libres) if rng else libres[0]
        return None


def puntaje_local(cx: Contexto, oc: Ocupacion, curso: str, docente: str, t: int) -> float:
    """Costo blando aproximado de colocar una hora en t (para ordenar valores)."""
    inst = cx.inst
    c = inst.cursos[curso]
    nb = inst.n_bloques
    d, b = divmod(t, nb)
    p = 0.0
    if t not in cx.turno[c.grupo]:
        p += 3
    if oc.dia.get((curso, d), 0) > 0:
        # mismo día: mejor si queda pegada a otra hora de la misma materia
        p += 0.5
    ocup = oc.grupo[c.grupo]
    vecinos = (t - 1 in ocup and (t - 1) // nb == d) + (t + 1 in ocup and (t + 1) // nb == d)
    p -= 0.8 * vecinos
    dia_ocup = [x for x in ocup if x // nb == d]
    if dia_ocup:
        p += 0.3 * min(abs(b - x % nb) for x in dia_ocup)
    p += 0.05 * b
    return p
