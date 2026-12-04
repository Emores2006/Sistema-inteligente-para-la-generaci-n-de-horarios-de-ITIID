"""Formato de datos común (JSON) para instancias y horarios.

Es el único formato que comparten todos los componentes: se genera desde las
plantillas Excel y lo leen el validador, los motores y la exportación. Las
franjas se guardan legibles (día + id de bloque), no como enteros internos.
"""

from __future__ import annotations

import json
from pathlib import Path

from easytimes.domain import (
    Aula,
    Bloque,
    Curso,
    Dia,
    Docente,
    EventoFijo,
    Grupo,
    Horario,
    Instancia,
    Preferencia,
    Problema,
    Receso,
    Sesion,
)

ESQUEMA_INSTANCIA = "easytimes/instancia"
ESQUEMA_HORARIO = "easytimes/horario"
VERSION = "1.0"


def _fr(inst: Instancia, t: int) -> dict:
    return {"dia": inst.dias[inst.dia_de(t)].id, "bloque": inst.bloques[inst.bloque_de(t)].id}


def _t(inst: Instancia, fr: dict) -> int:
    d = next(i for i, x in enumerate(inst.dias) if x.id == fr["dia"])
    b = next(i for i, x in enumerate(inst.bloques) if x.id == fr["bloque"])
    return inst.franja(d, b)


def instancia_a_dict(inst: Instancia) -> dict:
    return {
        "schema": ESQUEMA_INSTANCIA,
        "version": VERSION,
        "nombre": inst.nombre,
        "dias": [{"id": d.id, "nombre": d.nombre} for d in inst.dias],
        "bloques": [{"id": b.id, "inicio": b.inicio, "fin": b.fin} for b in inst.bloques],
        "recesos": [{"despues_de_bloque": r.despues_de_bloque, "inicio": r.inicio, "fin": r.fin} for r in inst.recesos],
        "turnos": {k: [inst.bloques[i].id for i in v] for k, v in inst.turnos.items()},
        "aulas": [{"id": a.id, "tipo": a.tipo, "capacidad": a.capacidad, "edificio": a.edificio} for a in inst.aulas.values()],
        "docentes": [
            {
                "id": d.id,
                "virtual": d.virtual,
                "materias": d.materias,
                "disponibilidad": [_fr(inst, t) for t in sorted(d.disponibles)],
            }
            for d in inst.docentes.values()
        ],
        "grupos": [{"id": g.id, "nombre": g.nombre, "alumnos": g.alumnos, "turno": g.turno, "nota": g.nota} for g in inst.grupos.values()],
        "cursos": [
            {
                "id": c.id,
                "grupo": c.grupo,
                "materia": c.materia,
                "materia_clave": c.materia_clave,
                "horas": c.horas,
                "docentes": c.docentes,
                "tipo_aula": c.tipo_aula,
                "modo_aula": c.modo_aula,
            }
            for c in inst.cursos.values()
        ],
        "eventos_fijos": [
            {"grupo": e.grupo, **_fr(inst, e.franja), "etiqueta": e.etiqueta, "docente": e.docente, "aula": e.aula, "origen": e.origen}
            for e in inst.eventos_fijos
        ],
        "preferencias": [
            {"docente": p.docente, "tipo": p.tipo, "franjas": [_fr(inst, t) for t in sorted(p.franjas)], "peso": p.peso, "origen": p.origen}
            for p in inst.preferencias
        ],
        "parametros": inst.parametros,
        "problemas": [{"nivel": p.nivel, "tema": p.tema, "mensaje": p.mensaje} for p in inst.problemas],
    }


def instancia_desde_dict(d: dict) -> Instancia:
    if d.get("schema") != ESQUEMA_INSTANCIA:
        raise ValueError("El JSON no es una instancia de EasyTimes")
    dias = [Dia(x["id"], x["nombre"]) for x in d["dias"]]
    bloques = [Bloque(x["id"], x["inicio"], x["fin"]) for x in d["bloques"]]
    idx_b = {b.id: i for i, b in enumerate(bloques)}
    inst = Instancia(
        nombre=d["nombre"],
        dias=dias,
        bloques=bloques,
        recesos=[Receso(**r) for r in d.get("recesos", [])],
        turnos={k: [idx_b[b] for b in v] for k, v in d.get("turnos", {}).items()},
        aulas={a["id"]: Aula(a["id"], a["tipo"], a.get("capacidad"), a.get("edificio")) for a in d["aulas"]},
        docentes={},
        grupos={g["id"]: Grupo(g["id"], g["nombre"], g.get("alumnos"), g.get("turno", "matutino"), g.get("nota", "")) for g in d["grupos"]},
        cursos={
            c["id"]: Curso(c["id"], c["grupo"], c["materia"], c["materia_clave"], c["horas"], dict(c["docentes"]), c.get("tipo_aula"), c.get("modo_aula", "preferido"))
            for c in d["cursos"]
        },
        parametros=d.get("parametros", {}),
        problemas=[Problema(**p) for p in d.get("problemas", [])],
    )
    for x in d["docentes"]:
        inst.docentes[x["id"]] = Docente(x["id"], {_t(inst, f) for f in x["disponibilidad"]}, dict(x.get("materias", {})), x.get("virtual", False))
    inst.eventos_fijos = [
        EventoFijo(e["grupo"], _t(inst, e), e["etiqueta"], e.get("docente"), e.get("aula"), e.get("origen", "")) for e in d.get("eventos_fijos", [])
    ]
    inst.preferencias = [
        Preferencia(p["docente"], p["tipo"], {_t(inst, f) for f in p["franjas"]}, p.get("peso", 1), p.get("origen", "")) for p in d.get("preferencias", [])
    ]
    return inst


def horario_a_dict(inst: Instancia, h: Horario) -> dict:
    return {
        "schema": ESQUEMA_HORARIO,
        "version": VERSION,
        "instancia": inst.nombre,
        "metodo": h.metodo,
        "escenario": h.escenario,
        "segundos": round(h.segundos, 3),
        "meta": h.meta,
        "sesiones": [
            {
                "curso": s.curso,
                "grupo": inst.cursos[s.curso].grupo if s.curso in inst.cursos else None,
                "materia": inst.cursos[s.curso].materia if s.curso in inst.cursos else None,
                "docente": s.docente,
                **_fr(inst, s.franja),
                "aula": s.aula,
            }
            for s in sorted(h.sesiones, key=lambda s: (s.curso, s.franja))
        ],
    }


def horario_desde_dict(inst: Instancia, d: dict) -> Horario:
    if d.get("schema") != ESQUEMA_HORARIO:
        raise ValueError("El JSON no es un horario de EasyTimes")
    ses = [Sesion(s["curso"], s["docente"], _t(inst, s), s.get("aula")) for s in d["sesiones"]]
    return Horario(ses, d.get("metodo", "importado"), d.get("escenario", "C"), d.get("segundos", 0.0), d.get("meta", {}))


def horario_desde_excel(inst: Instancia, archivo) -> Horario:
    """Lee un horario en formato 'Listado' (Grupo, Materia, Docente, Día, Bloque, Aula).

    Sirve para validar horarios hechos a mano o pedidos directamente a un LLM.
    Las filas que no se puedan interpretar se convierten en sesiones inválidas
    para que el validador las cuente.
    """
    import openpyxl

    from easytimes.textutil import clave, empatar

    wb = openpyxl.load_workbook(archivo, data_only=True)
    ws = wb["Listado"] if "Listado" in wb.sheetnames else wb.worksheets[0]
    filas = list(ws.iter_rows(values_only=True))
    enc = [clave(x) for x in filas[0]]
    col = {k: enc.index(k) for k in ("GRUPO", "MATERIA", "DOCENTE", "DIA", "BLOQUE", "AULA") if k in enc}
    faltan = {"GRUPO", "MATERIA", "DOCENTE", "DIA", "BLOQUE"} - set(col)
    if faltan:
        raise ValueError(f"Faltan columnas: {', '.join(sorted(faltan))}")
    grupos = {clave(g.nombre): g.id for g in inst.grupos.values()} | {clave(g.id): g.id for g in inst.grupos.values()}
    dias = {clave(d.nombre): i for i, d in enumerate(inst.dias)} | {clave(d.id): i for i, d in enumerate(inst.dias)}
    bloques = {b.id: i for i, b in enumerate(inst.bloques)}
    docentes = {clave(d): d for d in inst.docentes}
    ses = []
    for f in filas[1:]:
        if not f or f[col["GRUPO"]] is None:
            continue
        g = grupos.get(clave(f[col["GRUPO"]]))
        cursos = {c.materia_clave: c.id for c in inst.cursos.values() if c.grupo == g}
        cid, _ = empatar(str(f[col["MATERIA"]]), cursos) if g else (None, "")
        doc, _ = empatar(str(f[col["DOCENTE"]]), docentes, umbral=0.8)
        d = dias.get(clave(f[col["DIA"]]))
        try:
            b = bloques.get(int(f[col["BLOQUE"]]))
        except (TypeError, ValueError):
            b = None
        t = inst.franja(d, b) if d is not None and b is not None else -1
        aula = str(f[col["AULA"]]).strip() if "AULA" in col and f[col["AULA"]] else None
        ses.append(Sesion(cid or f"?{f[col['MATERIA']]}", doc or str(f[col["DOCENTE"]]), t, aula))
    return Horario(ses, "Importado (Excel)")


def guardar_json(datos: dict, ruta: str | Path) -> None:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)


def leer_json(ruta: str | Path) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)
