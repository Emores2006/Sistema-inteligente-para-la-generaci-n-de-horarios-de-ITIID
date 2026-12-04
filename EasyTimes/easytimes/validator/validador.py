"""Validador común: el árbitro de todos los métodos.

Todo horario, venga de donde venga (CP-SAT, AG, búsqueda local, LLM o manual),
pasa por aquí antes de reportarse. Primero cuenta violaciones duras por tipo;
entre horarios sin violaciones duras gana la menor penalización blanda.

Formulación en lógica proposicional. Sea x(c,p,t,a) la proposición
"el curso c lo imparte el docente p en la franja t y el aula a". Entonces:
  * choque_docente : ¬( x(c1,p,t,·) ∧ x(c2,p,t,·) )        para c1 ≠ c2
  * choque_grupo   : ¬( x(c1,·,t,·) ∧ x(c2,·,t,·) )        si grupo(c1) = grupo(c2), incluye inglés
  * choque_aula    : ¬( x(c1,·,t,a) ∧ x(c2,·,t,a) )        para c1 ≠ c2
  * disponibilidad : x(c,p,t,·) → disponible(p,t)
  * horas          : |{ t : x(c,·,t,·) }| = horas(c)        (cobertura exacta)
  * habilitación   : x(c,p,·,·) → puede_impartir(p, materia(c))
  * consistencia   : x(c,p1,·,·) ∧ x(c,p2,·,·) → p1 = p2
  * aula           : x(c,·,·,a) → tipo y capacidad compatibles (si son requeridos)
  * máximo diario  : |{ t ∈ día d : x(c,·,t,·) }| ≤ max_horas_materia_por_dia
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from easytimes import escenarios
from easytimes.domain import Horario, Instancia, Sesion

DURAS = {
    "choque_docente": "Docente con dos clases a la vez",
    "choque_grupo": "Grupo con dos clases a la vez (incluye inglés)",
    "choque_aula": "Aula con dos grupos a la vez",
    "disponibilidad_docente": "Clase fuera de la disponibilidad del docente",
    "horas_no_cubiertas": "Horas de materia sin programar",
    "horas_excedentes": "Horas de materia de más",
    "docente_no_habilitado": "Docente que no puede impartir la materia",
    "docente_inconsistente": "Materia de un grupo repartida entre varios docentes",
    "aula_invalida": "Sin aula o aula de tipo/capacidad no permitido",
    "max_horas_materia_dia": "Más horas de una materia en un día de las permitidas",
    "franja_invalida": "Sesión con curso o franja inexistente",
}

BLANDAS = [
    "horas_muertas_grupo",
    "jornada_excesiva_grupo",
    "fuera_de_turno",
    "distribucion_semanal",
    "bloques_partidos",
    "huecos_docente",
    "carga_docente",
    "prioridad_docente",
    "preferencias_docente",
    "tipo_aula",
    "estabilidad_aula",
]


@dataclass
class Reporte:
    duras: dict[str, int]
    blandas: dict[str, float]
    pesos: dict[str, int]
    penalizacion: float
    metricas: dict = field(default_factory=dict)
    detalles: list[dict] = field(default_factory=list)

    @property
    def total_duras(self) -> int:
        return sum(self.duras.values())

    @property
    def factible(self) -> bool:
        return self.total_duras == 0

    def costo(self, peso_dura: int = 100_000) -> float:
        return self.total_duras * peso_dura + self.penalizacion

    def resumen(self) -> dict:
        return {
            "factible": self.factible,
            "violaciones_duras": self.total_duras,
            "penalizacion_blanda": round(self.penalizacion, 2),
            **{f"dura:{k}": v for k, v in self.duras.items()},
            **{f"blanda:{k}": round(v, 2) for k, v in self.blandas.items()},
            **self.metricas,
        }


def _huecos(bloques: list[int]) -> int:
    """Franjas vacías entre la primera y la última clase de un día."""
    if not bloques:
        return 0
    s = set(bloques)
    return max(s) - min(s) + 1 - len(s)


def _tramos(bloques: list[int]) -> int:
    """Número de tramos consecutivos (1 = todo junto)."""
    s = sorted(set(bloques))
    return sum(1 for i, b in enumerate(s) if i == 0 or b != s[i - 1] + 1)


class Validador:
    """Precalcula índices de la instancia para evaluar muchos horarios rápido."""

    def __init__(self, inst: Instancia, escenario: str = "C", pesos: dict[str, int] | None = None):
        self.inst = inst
        self.escenario = escenario
        self.pesos = pesos or escenarios.pesos(escenario)
        p = inst.parametros
        self.max_materia_dia = int(p.get("max_horas_materia_por_dia", 2))
        self.max_grupo_dia = int(p.get("max_horas_grupo_por_dia", 8))
        self.peso_dura = int(p.get("peso_violacion_dura", 100_000))
        nb = inst.n_bloques
        self.nb = nb
        self.disp = {d: inst.disponibles_docente(d) for d in inst.docentes}
        self.fijos_grupo: dict[str, list[int]] = defaultdict(list)
        self.fijos_aula: dict[str, list[int]] = defaultdict(list)
        for e in inst.eventos_fijos:
            self.fijos_grupo[e.grupo].append(e.franja)
            if e.aula:
                self.fijos_aula[e.aula].append(e.franja)
        self.aulas_ok = {c.id: set(inst.aulas_validas(c)) for c in inst.cursos.values()}
        self.turno = {g.id: set(inst.turnos.get(g.turno, range(nb))) for g in inst.grupos.values()}
        self.evitar: dict[str, dict[int, int]] = defaultdict(dict)
        self.preferir: dict[str, tuple[set[int], int]] = {}
        for pr in inst.preferencias:
            if pr.tipo == "evitar":
                for t in pr.franjas:
                    self.evitar[pr.docente][t] = self.evitar[pr.docente].get(t, 0) + pr.peso
            elif pr.tipo == "preferir":
                prev = self.preferir.get(pr.docente, (set(), 0))
                self.preferir[pr.docente] = (prev[0] | pr.franjas, max(prev[1], pr.peso))
        elegibles = {d for c in inst.cursos.values() for d in c.docentes if not inst.docentes[d].virtual}
        self.docentes_elegibles = sorted(elegibles)
        horas_reales = sum(
            c.horas for c in inst.cursos.values() if any(not inst.docentes[d].virtual for d in c.docentes)
        )
        self.carga_media = round(horas_reales / len(elegibles)) if elegibles else 0

    # ------------------------------------------------------------------
    def evaluar(self, horario: Horario | list[Sesion], detalle: bool = False) -> Reporte:
        inst = self.inst
        sesiones = horario.sesiones if isinstance(horario, Horario) else horario
        nb = self.nb
        duras = dict.fromkeys(DURAS, 0)
        det: list[dict] = []

        def falta(tipo: str, msg: str, n: int = 1) -> None:
            duras[tipo] += n
            if detalle:
                det.append({"tipo": tipo, "descripcion": DURAS[tipo], "detalle": msg, "cantidad": n})

        por_docente: dict[tuple[str, int], list[Sesion]] = defaultdict(list)
        por_grupo: dict[tuple[str, int], list[str]] = defaultdict(list)
        por_aula: dict[tuple[str, int], list[str]] = defaultdict(list)
        horas_curso: Counter = Counter()
        docentes_curso: dict[str, set[str]] = defaultdict(set)
        dia_curso: dict[tuple[str, int], list[int]] = defaultdict(list)
        aulas_grupo: dict[str, set[str]] = defaultdict(set)
        carga: Counter = Counter()

        validas = []
        for s in sesiones:
            c = inst.cursos.get(s.curso)
            if c is None or not (0 <= s.franja < inst.n_franjas) or s.docente not in inst.docentes:
                falta("franja_invalida", f"{s.curso} / {s.docente} / franja {s.franja}")
                continue
            validas.append(s)
            et = inst.etiqueta_franja(s.franja) if detalle else ""
            gname = inst.grupos[c.grupo].nombre if detalle else ""
            por_docente[(s.docente, s.franja)].append(s)
            por_grupo[(c.grupo, s.franja)].append(c.materia)
            horas_curso[c.id] += 1
            docentes_curso[c.id].add(s.docente)
            dia_curso[(c.id, s.franja // nb)].append(s.franja % nb)
            if not inst.docentes[s.docente].virtual:
                carga[s.docente] += 1
            if s.franja not in self.disp[s.docente]:
                falta("disponibilidad_docente", f"{s.docente} no está disponible el {et} ({c.materia}, {gname})")
            if s.docente not in c.docentes:
                falta("docente_no_habilitado", f"{s.docente} no puede impartir {c.materia} ({gname})")
            if s.aula is None or s.aula not in self.aulas_ok[c.id]:
                falta("aula_invalida", f"{c.materia} ({gname}) el {et}: aula {s.aula!r} no permitida")
            else:
                por_aula[(s.aula, s.franja)].append(c.materia)
                aulas_grupo[c.grupo].add(s.aula)

        for g, frs in self.fijos_grupo.items():
            for t in frs:
                por_grupo[(g, t)].append("INGLÉS")
        for a, frs in self.fijos_aula.items():
            for t in frs:
                por_aula[(a, t)].append("bloque fijo")

        for (d, t), lst in por_docente.items():
            if len(lst) > 1:
                falta("choque_docente", f"{d} tiene {len(lst)} clases el {inst.etiqueta_franja(t) if detalle else t}", len(lst) - 1)
        for (g, t), lst in por_grupo.items():
            if len(lst) > 1:
                falta("choque_grupo", f"{inst.grupos[g].nombre if detalle else g}: {', '.join(lst)} el {inst.etiqueta_franja(t) if detalle else t}", len(lst) - 1)
        for (a, t), lst in por_aula.items():
            if len(lst) > 1:
                falta("choque_aula", f"Aula {a}: {', '.join(lst)} el {inst.etiqueta_franja(t) if detalle else t}", len(lst) - 1)
        for c in inst.cursos.values():
            n = horas_curso[c.id]
            gname = inst.grupos[c.grupo].nombre
            if n < c.horas:
                falta("horas_no_cubiertas", f"{c.materia} ({gname}): {n} de {c.horas} h", c.horas - n)
            elif n > c.horas:
                falta("horas_excedentes", f"{c.materia} ({gname}): {n} de {c.horas} h", n - c.horas)
            if len(docentes_curso[c.id]) > 1:
                falta("docente_inconsistente", f"{c.materia} ({gname}): {', '.join(sorted(docentes_curso[c.id]))}", len(docentes_curso[c.id]) - 1)
        for (cid, d), bl in dia_curso.items():
            if len(bl) > self.max_materia_dia:
                c = inst.cursos[cid]
                falta("max_horas_materia_dia", f"{c.materia} ({inst.grupos[c.grupo].nombre}) tiene {len(bl)} h el {inst.dias[d].nombre}", len(bl) - self.max_materia_dia)

        # ---------------- criterios blandos ----------------------------
        b = dict.fromkeys(BLANDAS, 0.0)
        dia_grupo: dict[tuple[str, int], list[int]] = defaultdict(list)
        for (g, t) in por_grupo:
            dia_grupo[(g, t // nb)].append(t % nb)
        muertas_por_grupo: Counter = Counter()
        for (g, d), bl in dia_grupo.items():
            h = _huecos(bl)
            muertas_por_grupo[g] += h
            b["horas_muertas_grupo"] += h
            b["jornada_excesiva_grupo"] += max(0, len(set(bl)) - self.max_grupo_dia)
        dias_curso: dict[str, int] = Counter(cid for (cid, _d) in dia_curso)
        for (cid, _d), bl in dia_curso.items():
            b["bloques_partidos"] += _tramos(bl) - 1
        for c in inst.cursos.values():
            b["distribucion_semanal"] += max(0, min(c.horas, inst.n_dias) - dias_curso.get(c.id, 0))
        dia_docente: dict[tuple[str, int], list[int]] = defaultdict(list)
        for (d, t) in por_docente:
            if not inst.docentes[d].virtual:
                dia_docente[(d, t // nb)].append(t % nb)
        huecos_por_docente: Counter = Counter()
        for (d, _dia), bl in dia_docente.items():
            h = _huecos(bl)
            huecos_por_docente[d] += h
            b["huecos_docente"] += h
        for d in self.docentes_elegibles:
            b["carga_docente"] += abs(carga[d] - self.carga_media)
        pref_total = pref_ok = 0
        prio_sum = 0
        for s in validas:
            c = inst.cursos[s.curso]
            prio = c.docentes.get(s.docente)
            if prio is not None:
                b["prioridad_docente"] += prio - 1
                prio_sum += prio
            if self.turno and s.franja % nb not in self.turno[c.grupo]:
                b["fuera_de_turno"] += 1
            ev = self.evitar.get(s.docente)
            pf = self.preferir.get(s.docente)
            if ev is not None or pf is not None:
                pref_total += 1
                viol = 0
                if ev and s.franja in ev:
                    viol += ev[s.franja]
                if pf and s.franja not in pf[0]:
                    viol += pf[1]
                b["preferencias_docente"] += viol
                pref_ok += viol == 0
            if c.modo_aula == "preferido" and c.tipo_aula and s.aula in inst.aulas and inst.aulas[s.aula].tipo != c.tipo_aula:
                b["tipo_aula"] += 1
        for g, aset in aulas_grupo.items():
            b["estabilidad_aula"] += max(0, len(aset) - 1)

        penal = sum(self.pesos.get(k, 0) * v for k, v in b.items())
        metricas = {
            "sesiones": len(sesiones),
            "horas_muertas_total": int(b["horas_muertas_grupo"]),
            "huecos_docente_total": int(b["huecos_docente"]),
            "pct_preferencias_cumplidas": round(100 * pref_ok / pref_total, 1) if pref_total else None,
            "prioridad_media": round(prio_sum / len(validas), 2) if validas else None,
            "docentes_usados": len(carga),
        }
        if detalle:
            metricas["horas_muertas_por_grupo"] = {inst.grupos[g].nombre: muertas_por_grupo.get(g, 0) for g in inst.grupos}
            metricas["huecos_por_docente"] = dict(sorted(huecos_por_docente.items()))
            metricas["carga_por_docente"] = {d: carga.get(d, 0) for d in self.docentes_elegibles}
        return Reporte(duras, b, self.pesos, penal, metricas, det)

    def costo(self, horario: Horario | list[Sesion]) -> float:
        return self.evaluar(horario).costo(self.peso_dura)


def sesiones_movidas(original: Horario, nuevo: Horario) -> int:
    """Estabilidad (I4): sesiones del original que ya no están igual (curso, franja)."""
    a = Counter((s.curso, s.franja) for s in original.sesiones)
    b = Counter((s.curso, s.franja) for s in nuevo.sesiones)
    return sum((a - b).values())
