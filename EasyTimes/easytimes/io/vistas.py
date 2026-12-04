"""Vistas de un horario: rejillas por grupo, docente y aula, y la sábana general.

Las usan por igual la interfaz, la exportación a Excel y la exportación a PDF.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass

from easytimes.domain import Horario, Instancia

PALETA = [
    "#DCEBFA", "#E3F1E4", "#FBE8D3", "#EFE3F6", "#FCE1E4", "#E0F2F1", "#FFF3C9",
    "#E8EAF6", "#F1E9DD", "#DDF0F8", "#EAF4D9", "#F9E2EF", "#E6E6E6", "#FDEBD8",
]
COLOR_FIJO = "#ECEFF3"

VISTAS = {"grupo": "Grupo", "docente": "Docente", "aula": "Aula"}


def color(clave: str) -> str:
    h = int(hashlib.md5(clave.encode()).hexdigest(), 16)
    return PALETA[h % len(PALETA)]


@dataclass
class Celda:
    titulo: str
    linea1: str = ""
    linea2: str = ""
    color: str = "#FFFFFF"
    fijo: bool = False


def docente(inst: Instancia, d: str) -> str:
    return "Por asignar" if d in inst.docentes and inst.docentes[d].virtual else d


def corto(nombre: str, n: int = 28) -> str:
    t = nombre.title() if nombre.isupper() else nombre
    for a, b in ((" De ", " de "), (" Y ", " y "), (" La ", " la "), (" Las ", " las "), (" El ", " el "), (" En ", " en "), (" Para ", " para "), (" Del ", " del ")):
        t = t.replace(a, b)
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def entidades(inst: Instancia, horario: Horario, vista: str) -> list[str]:
    if vista == "grupo":
        return list(inst.grupos)
    if vista == "aula":
        return list(inst.aulas)
    usados = {s.docente for s in horario.sesiones}
    return sorted(usados, key=lambda d: (inst.docentes[d].virtual if d in inst.docentes else True, d))


def nombre_entidad(inst: Instancia, vista: str, e: str) -> str:
    if vista == "grupo":
        return inst.grupos[e].nombre
    if vista == "aula":
        a = inst.aulas[e]
        return f"Aula {a.id} · {a.tipo.replace('_', ' ')}"
    return e


def rejilla(inst: Instancia, horario: Horario, vista: str, entidad: str, completo: bool = False) -> dict[tuple[int, int], list[Celda]]:
    """(día, bloque) -> celdas de esa franja para la entidad."""
    nb = inst.n_bloques
    res: dict[tuple[int, int], list[Celda]] = defaultdict(list)
    for s in horario.sesiones:
        c = inst.cursos.get(s.curso)
        if c is None:
            continue
        g = inst.grupos[c.grupo].nombre
        if vista == "grupo" and c.grupo == entidad:
            celda = Celda(corto(c.materia, 1000 if completo else 28), docente(inst, s.docente), f"Aula {s.aula}" if s.aula else "Sin aula", color(c.materia_clave))
        elif vista == "docente" and s.docente == entidad:
            celda = Celda(corto(c.materia, 1000 if completo else 28), g, f"Aula {s.aula}" if s.aula else "Sin aula", color(c.materia_clave))
        elif vista == "aula" and s.aula == entidad:
            celda = Celda(corto(c.materia, 1000 if completo else 28), g, docente(inst, s.docente), color(c.materia_clave))
        else:
            continue
        res[divmod(s.franja, nb)].append(celda)
    for e in inst.eventos_fijos:
        if (vista == "grupo" and e.grupo == entidad) or (vista == "aula" and e.aula == entidad):
            linea2 = "Bloque fijo" if vista == "grupo" else inst.grupos[e.grupo].nombre
            res[divmod(e.franja, nb)].append(Celda(e.etiqueta.title(), e.docente or "", linea2, COLOR_FIJO, True))
    return res


def sabana(inst: Instancia, horario: Horario) -> dict[tuple[str, int, int], list[Celda]]:
    """(grupo, día, bloque) -> celdas. Sábana general del programa."""
    nb = inst.n_bloques
    res: dict[tuple[str, int, int], list[Celda]] = defaultdict(list)
    for s in horario.sesiones:
        c = inst.cursos.get(s.curso)
        if c is None:
            continue
        d, b = divmod(s.franja, nb)
        res[(c.grupo, d, b)].append(Celda(corto(c.materia, 22), docente(inst, s.docente), s.aula or "—", color(c.materia_clave)))
    for e in inst.eventos_fijos:
        d, b = divmod(e.franja, nb)
        res[(e.grupo, d, b)].append(Celda("Inglés", e.docente or "", "fijo", COLOR_FIJO, True))
    return res


def rango_bloques(inst: Instancia, horario: Horario) -> list[int]:
    """Bloques a mostrar: del primero al último con alguna clase en todo el horario."""
    nb = inst.n_bloques
    usados = {s.franja % nb for s in horario.sesiones} | {e.franja % nb for e in inst.eventos_fijos}
    if not usados:
        return list(range(nb))
    return list(range(min(usados), max(usados) + 1))


def receso_despues(inst: Instancia, b: int):
    """Receso que va justo después del bloque índice b (si hay)."""
    bid = inst.bloques[b].id
    return next((r for r in inst.recesos if r.despues_de_bloque == bid), None)


def listado(inst: Instancia, horario: Horario) -> list[dict]:
    filas = []
    nb = inst.n_bloques
    for s in sorted(horario.sesiones, key=lambda s: (inst.cursos[s.curso].grupo if s.curso in inst.cursos else "", s.franja)):
        c = inst.cursos.get(s.curso)
        d, b = divmod(s.franja, nb)
        valido = 0 <= s.franja < inst.n_franjas
        filas.append(
            {
                "Grupo": inst.grupos[c.grupo].nombre if c else "?",
                "Materia": c.materia if c else s.curso,
                "Docente": s.docente,
                "Día": inst.dias[d].nombre if valido else "INVÁLIDO",
                "Bloque": inst.bloques[b].id if valido else None,
                "Inicio": inst.bloques[b].inicio if valido else None,
                "Fin": inst.bloques[b].fin if valido else None,
                "Aula": s.aula,
            }
        )
    return filas
