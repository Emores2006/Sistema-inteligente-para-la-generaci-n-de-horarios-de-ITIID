"""Modelo CP-SAT (R2): motor principal.

Variables
  a[c,p]      el curso c lo imparte el docente p                  (bool)
  x[c,p,t]    el curso c tiene clase en la franja t con p          (bool)
  y[c,t,r]    la clase de c en la franja t es en el aula r         (bool)
  o[c,t]      = Σ_p x[c,p,t]                                      (expresión 0/1)

Restricciones duras (las mismas que revisa el validador)
  Σ_p a[c,p] = 1                    un docente por curso
  x[c,p,t] ≤ a[c,p]                 solo el docente elegido da las horas
  Σ_t o[c,t] = horas(c)             se cubren las horas
  Σ_{c∈g} o[c,t] ≤ 1                un grupo no tiene dos clases a la vez
  Σ_c x[c,p,t] ≤ 1                  un docente no da dos clases a la vez
  Σ_c y[c,t,r] ≤ 1                  un aula no aloja dos grupos a la vez
  Σ_r y[c,t,r] = o[c,t]             cada clase tiene exactamente un aula
  Σ_{t∈día} o[c,t] ≤ máx_diario     máximo de horas de una materia por día
  disponibilidad, bloques de inglés, tipo/capacidad de aula: por construcción
  (solo existen variables para franjas y aulas válidas).

Objetivo: Σ peso_k · criterio_k del escenario (A, B o C).

Reprogramación (I4): con un horario base se añade
  peso_cambio · Σ_{(c,t)∈base} (1 - o[c,t]) y, si se pide, se fijan los cursos
  cuyo horario base sigue siendo válido.
"""

from __future__ import annotations

import time
from collections import defaultdict

from ortools.sat.python import cp_model

from easytimes import escenarios
from easytimes.domain import Horario, Instancia, Sesion


class _Progreso(cp_model.CpSolverSolutionCallback):
    def __init__(self, fn, tiempo: float):
        super().__init__()
        self.fn, self.tiempo, self.t0 = fn, tiempo, time.time()
        self.historia: list[tuple[float, float]] = []

    def on_solution_callback(self) -> None:
        t = time.time() - self.t0
        self.historia.append((round(t, 2), self.ObjectiveValue()))
        if self.fn:
            self.fn(min(1.0, t / self.tiempo), self.ObjectiveValue())


def resolver(
    inst: Instancia,
    escenario: str = "C",
    tiempo: float = 60.0,
    semilla: int = 0,
    base: Horario | None = None,
    peso_cambio: int = 1000,
    fijar_no_afectados: bool = False,
    trabajadores: int = 8,
    progreso=None,
) -> Horario:
    t0 = time.time()
    pesos = escenarios.pesos(escenario)
    m = cp_model.CpModel()
    nb, nd = inst.n_bloques, inst.n_dias
    maxd = int(inst.parametros.get("max_horas_materia_por_dia", 2))
    maxg = int(inst.parametros.get("max_horas_grupo_por_dia", 8))

    disp = {p: inst.disponibles_docente(p) for p in inst.docentes}
    bloq = {g: inst.bloqueadas_grupo(g) for g in inst.grupos}
    bloq_aula = {r: inst.bloqueadas_aula(r) for r in inst.aulas}

    a: dict[tuple[str, str], cp_model.IntVar] = {}
    x: dict[tuple[str, str, int], cp_model.IntVar] = {}
    o: dict[tuple[str, int], list] = defaultdict(list)
    x_doc: dict[tuple[str, int], list] = defaultdict(list)
    for c in inst.cursos.values():
        for p in c.docentes:
            a[c.id, p] = m.NewBoolVar(f"a[{c.id},{p}]")
            for t in sorted(disp[p] - bloq[c.grupo]):
                v = m.NewBoolVar(f"x[{c.id},{p},{t}]")
                m.AddImplication(v, a[c.id, p])
                x[c.id, p, t] = v
                o[c.id, t].append(v)
                x_doc[p, t].append(v)
        m.AddExactlyOne(a[c.id, p] for p in c.docentes)
        m.Add(sum(v for (cid, t), vs in o.items() if cid == c.id for v in vs) == c.horas)

    franjas_curso: dict[str, list[int]] = defaultdict(list)
    for (cid, t) in o:
        franjas_curso[cid].append(t)
    oexp = {k: sum(vs) for k, vs in o.items()}

    # grupo sin choques
    por_grupo_t: dict[tuple[str, int], list] = defaultdict(list)
    for (cid, t), e in oexp.items():
        por_grupo_t[inst.cursos[cid].grupo, t].append(e)
    for e in por_grupo_t.values():
        m.Add(sum(e) <= 1)
    # docente sin choques
    for vs in x_doc.values():
        if len(vs) > 1:
            m.AddAtMostOne(vs)
    # máximo diario por materia
    for cid, ts in franjas_curso.items():
        for d in range(nd):
            e = [oexp[cid, t] for t in ts if t // nb == d]
            if len(e) > maxd:
                m.Add(sum(e) <= maxd)

    # aulas
    y: dict[tuple[str, int, str], cp_model.IntVar] = {}
    y_aula: dict[tuple[str, int], list] = defaultdict(list)
    for c in inst.cursos.values():
        validas = inst.aulas_validas(c)
        for t in franjas_curso[c.id]:
            vs = []
            for r in validas:
                if t in bloq_aula[r]:
                    continue
                v = m.NewBoolVar(f"y[{c.id},{t},{r}]")
                y[c.id, t, r] = v
                y_aula[r, t].append(v)
                vs.append(v)
            m.Add(sum(vs) == oexp[c.id, t])
    for vs in y_aula.values():
        if len(vs) > 1:
            m.AddAtMostOne(vs)

    # ---------------- objetivo ---------------------------------------
    obj = []

    def huecos(ocupado: list) -> list:
        """ocupado[b] ∈ {0,1} (constante o BoolVar). Devuelve vars de hueco."""
        n = len(ocupado)
        antes = [0] * n
        despues = [0] * n
        for b in range(1, n):
            v = m.NewBoolVar("")
            m.AddMaxEquality(v, [antes[b - 1], ocupado[b - 1]])
            antes[b] = v
        for b in range(n - 2, -1, -1):
            v = m.NewBoolVar("")
            m.AddMaxEquality(v, [despues[b + 1], ocupado[b + 1]])
            despues[b] = v
        res = []
        for b in range(n):
            if isinstance(ocupado[b], int) and ocupado[b] == 1:
                continue
            h = m.NewBoolVar("")
            m.Add(h >= antes[b] + despues[b] - ocupado[b] - 1)
            res.append(h)
        return res

    def ocupado_bool(exprs: list):
        if not exprs:
            return 0
        v = m.NewBoolVar("")
        m.Add(v == sum(exprs))
        return v

    turno = {g.id: set(inst.turnos.get(g.turno, range(nb))) for g in inst.grupos.values()}
    for g in inst.grupos:
        for d in range(nd):
            ocup = []
            for b in range(nb):
                t = d * nb + b
                ocup.append(1 if t in bloq[g] else ocupado_bool(por_grupo_t.get((g, t), [])))
            if pesos.get("horas_muertas_grupo"):
                obj += [pesos["horas_muertas_grupo"] * h for h in huecos(ocup)]
            if pesos.get("jornada_excesiva_grupo"):
                ex = m.NewIntVar(0, nb, "")
                m.Add(ex >= sum(ocup) - maxg)
                obj.append(pesos["jornada_excesiva_grupo"] * ex)

    for c in inst.cursos.values():
        ts = franjas_curso[c.id]
        if pesos.get("fuera_de_turno"):
            obj += [pesos["fuera_de_turno"] * oexp[c.id, t] for t in ts if t % nb not in turno[c.grupo]]
        usados = []
        for d in range(nd):
            od = {t % nb: oexp[c.id, t] for t in ts if t // nb == d}
            if not od:
                continue
            u = m.NewBoolVar("")
            m.Add(u <= sum(od.values()))
            usados.append(u)
            if pesos.get("bloques_partidos") and c.horas > 1:
                inicios = []
                for b, e in od.items():
                    s = m.NewBoolVar("")
                    m.Add(s >= e - od.get(b - 1, 0))
                    inicios.append(s)
                obj.append(pesos["bloques_partidos"] * (sum(inicios) - u))
        if pesos.get("distribucion_semanal"):
            falta = m.NewIntVar(0, nd, "")
            m.Add(falta >= min(c.horas, nd) - sum(usados))
            obj.append(pesos["distribucion_semanal"] * falta)
        if pesos.get("prioridad_docente"):
            obj += [pesos["prioridad_docente"] * (pr - 1) * c.horas * a[c.id, p] for p, pr in c.docentes.items() if pr > 1]

    reales = sorted({p for c in inst.cursos.values() for p in c.docentes if not inst.docentes[p].virtual})
    horas_reales = sum(c.horas for c in inst.cursos.values() if any(not inst.docentes[p].virtual for p in c.docentes))
    media = round(horas_reales / len(reales)) if reales else 0
    for p in reales:
        carga = sum(v for (pp, t), vs in x_doc.items() if pp == p for v in vs)
        if pesos.get("carga_docente"):
            dev = m.NewIntVar(0, inst.n_franjas, "")
            m.Add(dev >= carga - media)
            m.Add(dev >= media - carga)
            obj.append(pesos["carga_docente"] * dev)
        if pesos.get("huecos_docente"):
            for d in range(nd):
                ocup = [ocupado_bool(x_doc.get((p, d * nb + b), [])) for b in range(nb)]
                if any(not isinstance(v, int) for v in ocup):
                    obj += [pesos["huecos_docente"] * h for h in huecos(ocup)]

    if pesos.get("preferencias_docente"):
        preferir = {}
        for pr in inst.preferencias:
            if pr.tipo == "evitar":
                obj += [pesos["preferencias_docente"] * pr.peso * v for t in pr.franjas for v in x_doc.get((pr.docente, t), [])]
            elif pr.tipo == "preferir":
                franjas, peso = preferir.get(pr.docente, (set(), 0))
                preferir[pr.docente] = (franjas | pr.franjas, max(peso, pr.peso))
        for docente, (franjas, peso) in preferir.items():
            obj += [pesos["preferencias_docente"] * peso * v for (pp,t),vs in x_doc.items() if pp == docente and t not in franjas for v in vs]

    if pesos.get("tipo_aula"):
        for (cid, t, r), v in y.items():
            c = inst.cursos[cid]
            if c.modo_aula == "preferido" and c.tipo_aula and inst.aulas[r].tipo != c.tipo_aula:
                obj.append(pesos["tipo_aula"] * v)

    if pesos.get("estabilidad_aula"):
        u: dict[tuple[str, str], cp_model.IntVar] = {}
        for (cid, t, r), v in y.items():
            g = inst.cursos[cid].grupo
            if (g, r) not in u:
                u[g, r] = m.NewBoolVar("")
            m.AddImplication(v, u[g, r])
        obj += [pesos["estabilidad_aula"] * v for v in u.values()]

    # ---------------- reprogramación (I4) ------------------------------
    fijados = 0
    if base is not None:
        base_ct = {(s.curso, s.franja) for s in base.sesiones}
        obj += [peso_cambio * (1 - oexp[k]) for k in base_ct if k in oexp]
        obj += [peso_cambio for k in base_ct if k not in oexp]
        por_curso: dict[str, list[Sesion]] = defaultdict(list)
        pistas: set = set()
        for s in base.sesiones:
            por_curso[s.curso].append(s)
            for clave_var, dic in (((s.curso, s.docente, s.franja), x), ((s.curso, s.docente), a), ((s.curso, s.franja, s.aula), y)):
                if clave_var in dic and clave_var not in pistas:
                    pistas.add(clave_var)
                    m.AddHint(dic[clave_var], 1)
        if fijar_no_afectados:
            for cid, ses in por_curso.items():
                if all((s.curso, s.docente, s.franja) in x and (s.curso,s.franja,s.aula) in y for s in ses):
                    for s in ses:
                        m.Add(x[s.curso, s.docente, s.franja] == 1)
                        m.Add(y[s.curso,s.franja,s.aula] == 1)
                    fijados += 1

    m.Minimize(sum(obj))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(1.0, tiempo)
    solver.parameters.num_search_workers = trabajadores
    solver.parameters.random_seed = semilla
    cb = _Progreso(progreso, tiempo)
    estado = solver.Solve(m, cb)
    nombre_estado = solver.StatusName(estado)

    sesiones: list[Sesion] = []
    if estado in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for (cid, p, t), v in x.items():
            if solver.Value(v):
                aula = next((r for r in inst.aulas if (cid, t, r) in y and solver.Value(y[cid, t, r])), None)
                sesiones.append(Sesion(cid, p, t, aula))
    h = Horario(sesiones, "CP-SAT", escenario, time.time() - t0)
    h.meta = {
        "estado": nombre_estado,
        "objetivo": solver.ObjectiveValue() if sesiones else None,
        "cota": solver.BestObjectiveBound() if sesiones else None,
        "variables": len(m.Proto().variables),
        "restricciones": len(m.Proto().constraints),
        "historia": cb.historia,
        "semilla": semilla,
        "cursos_fijados": fijados,
    }
    return h
