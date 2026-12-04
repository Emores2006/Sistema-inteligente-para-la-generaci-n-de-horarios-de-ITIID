"""Carga de datos (R1): Excel de entrada + carpeta restrictions/ -> Instancia.

El Excel de entrada tiene tres hojas:
  * Matriz: grupos, materias, alumnos estimados y horas por semana.
  * FormatoDispProfesores: una fila por (docente, día, hora) disponible.
  * AsignaturasXDocente: materias que puede impartir cada docente y su prioridad.

Todo lo que falta o no cuadra se registra en ``instancia.problemas`` en lugar de
detener la carga, para que la coordinación pueda revisarlo.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import IO

import openpyxl

from easytimes import rutas
from easytimes.domain import (
    Aula,
    Bloque,
    Curso,
    Dia,
    Docente,
    EventoFijo,
    Grupo,
    Instancia,
    Preferencia,
    Problema,
    Receso,
)
from easytimes.textutil import clave, empatar, hora, rango_horas

DIAS_TEXTO = {"LUNES": "LU", "MARTES": "MA", "MIERCOLES": "MI", "JUEVES": "JU", "VIERNES": "VI", "SABADO": "SA"}


def _leer_json(ruta: Path) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def clave_grupo(nombre: str) -> tuple[str, str]:
    """'ITIID 1-1 (Sin Inglés)' -> ('1-1', 'Sin Inglés'); 'Inmersión' -> ('INMERSION', '')."""
    nota = ""
    m = re.search(r"\(([^)]*)\)", nombre)
    if m:
        nota = m.group(1).strip()
        nombre = nombre[: m.start()] + nombre[m.end() :]
    k = clave(nombre)
    k = re.sub(r"^(ITIID|ITI)\s+", "", k).strip()
    return k, nota


def nombre_grupo(k: str) -> str:
    return "ITIID Inmersión" if k == "INMERSION" else f"ITIID {k}"


def _hoja(wb, *palabras: str):
    for ws in wb.worksheets:
        k = clave(ws.title)
        if all(p in k for p in palabras):
            return ws
    raise ValueError(f"No se encontró la hoja con {palabras} (hojas: {wb.sheetnames})")


def _encabezados(ws, requeridos: list[str], max_filas: int = 15) -> tuple[int, dict[str, int]]:
    """Encuentra la fila de encabezados y el índice de columna de cada uno."""
    for fila in ws.iter_rows(min_row=1, max_row=max_filas):
        cols = {clave(c.value): c.column - 1 for c in fila if c.value is not None}
        encontrados = {}
        for req in requeridos:
            for k, idx in cols.items():
                if k.startswith(req):
                    encontrados[req] = idx
                    break
        if len(encontrados) == len(requeridos):
            return fila[0].row, encontrados
    raise ValueError(f"No se encontraron los encabezados {requeridos} en la hoja '{ws.title}'")


def cargar_instancia(
    excel: str | Path | IO[bytes] = rutas.EXCEL_EJEMPLO,
    restricciones: str | Path = rutas.RESTRICCIONES,
    config: str | Path = rutas.CONFIG,
    nombre: str = "ITIID",
) -> Instancia:
    restricciones = Path(restricciones)
    problemas: list[Problema] = []

    def aviso(nivel: str, tema: str, msg: str) -> None:
        problemas.append(Problema(nivel, tema, msg))

    # ---- rejilla de bloques ------------------------------------------
    rej = _leer_json(restricciones / "bloques_horarios.json")
    dias = [Dia(d["id"], d["nombre"]) for d in rej["dias"]]
    bloques = [Bloque(b["id"], hora(b["inicio"]), hora(b["fin"])) for b in rej["bloques"]]
    recesos = [Receso(r["despues_de_bloque"], hora(r["inicio"]), hora(r["fin"])) for r in rej.get("recesos", [])]
    idx_bloque_id = {b.id: i for i, b in enumerate(bloques)}
    idx_bloque_inicio = {b.inicio: i for i, b in enumerate(bloques)}
    idx_dia = {d.id: i for i, d in enumerate(dias)}
    nb = len(bloques)
    turnos = {t: [idx_bloque_id[b] for b in v["bloques"]] for t, v in rej.get("turnos", {}).items()}
    turno_def = rej.get("turno_por_defecto", next(iter(turnos), "matutino"))

    def franja(dia_id: str, bloque_idx: int) -> int:
        return idx_dia[dia_id] * nb + bloque_idx

    # ---- aulas ---------------------------------------------------------
    aulas: dict[str, Aula] = {}
    for a in _leer_json(restricciones / "aulas.json")["aulas"]:
        aulas[a["id"]] = Aula(a["id"], a["tipo"], a.get("capacidad"), a.get("edificio"))
    if all(a.capacidad is None for a in aulas.values()):
        aviso("aviso", "Aulas", "Ninguna aula tiene capacidad registrada; no se verifica cupo aula vs. alumnos.")

    # ---- configuración ------------------------------------------------
    cfg = _leer_json(Path(config))
    parametros = dict(cfg.get("parametros", {}))
    prio_def = int(parametros.get("prioridad_por_defecto", 3))

    # ---- Excel -----------------------------------------------------------
    wb = openpyxl.load_workbook(excel, data_only=True)

    # Matriz: grupos y materias
    ws = _hoja(wb, "MATRIZ")
    fila_enc, cols = _encabezados(ws, ["ALUMNOS", "HORAS X SEMANA"])
    col_alumnos, col_horas = cols["ALUMNOS"], cols["HORAS X SEMANA"]
    grupos: dict[str, Grupo] = {}
    materias_grupo: dict[str, list[tuple[str, int]]] = defaultdict(list)
    actual: str | None = None
    for fila in ws.iter_rows(min_row=fila_enc + 1, values_only=True):
        texto = fila[0]
        if texto is None or not str(texto).strip():
            continue
        horas_val = fila[col_horas] if col_horas < len(fila) else None
        if isinstance(horas_val, (int, float)) and horas_val > 0:
            if actual is None:
                aviso("error", "Matriz", f"Materia '{texto}' sin grupo; se ignora.")
                continue
            materias_grupo[actual].append((str(texto).strip(), int(horas_val)))
            alumnos = fila[col_alumnos] if col_alumnos < len(fila) else None
            if isinstance(alumnos, (int, float)):
                g = grupos[actual]
                g.alumnos = max(g.alumnos or 0, int(alumnos))
        elif clave(texto).startswith("HORAS ASIGNADAS"):
            continue
        else:
            k, nota = clave_grupo(str(texto))
            if k in grupos:
                aviso("aviso", "Matriz", f"Grupo repetido '{texto}'; se combinan sus materias.")
            else:
                grupos[k] = Grupo(k, nombre_grupo(k), None, turno_def, nota)
            actual = k
    for g in grupos.values():
        if g.alumnos is None:
            aviso("aviso", "Matriz", f"{g.nombre}: sin número de alumnos estimados.")

    # Disponibilidad docente
    ws = _hoja(wb, "DISP")
    fila_enc, cols = _encabezados(ws, ["DOCENTE", "DIA", "HORA"])
    disp: dict[str, set[int]] = defaultdict(set)
    nombres_disp: dict[str, str] = {}
    horas_desconocidas: set[str] = set()
    for fila in ws.iter_rows(min_row=fila_enc + 1, values_only=True):
        doc, dia, rango = fila[cols["DOCENTE"]], fila[cols["DIA"]], fila[cols["HORA"]]
        if not doc or not dia or not rango:
            continue
        kd = clave(doc)
        nombres_disp.setdefault(kd, str(doc).strip())
        dia_id = DIAS_TEXTO.get(clave(dia))
        try:
            inicio, _ = rango_horas(str(rango))
        except ValueError:
            horas_desconocidas.add(str(rango))
            continue
        if dia_id not in idx_dia or inicio not in idx_bloque_inicio:
            horas_desconocidas.add(f"{dia} {rango}")
            continue
        disp[kd].add(franja(dia_id, idx_bloque_inicio[inicio]))
    if horas_desconocidas:
        aviso("aviso", "Disponibilidad", f"Horas que no coinciden con la rejilla y se ignoran: {sorted(horas_desconocidas)}")

    # Asignaturas por docente
    ws = _hoja(wb, "ASIGNATURAS")
    fila_enc, cols = _encabezados(ws, ["DOCENTE", "PRIORIDAD", "ASIGNATURA"])
    habil: dict[str, dict[str, int]] = defaultdict(dict)  # docente clave -> materia (texto) -> prioridad
    nombres_asig: dict[str, str] = {}
    for fila in ws.iter_rows(min_row=fila_enc + 1, values_only=True):
        doc, prio, mat = fila[cols["DOCENTE"]], fila[cols["PRIORIDAD"]], fila[cols["ASIGNATURA"]]
        if not doc or not mat:
            continue
        kd = clave(doc)
        nombres_asig.setdefault(kd, str(doc).strip())
        p = int(prio) if isinstance(prio, (int, float)) else prio_def
        previa = habil[kd].get(str(mat).strip())
        habil[kd][str(mat).strip()] = min(p, previa) if previa else p

    # ---- unificar nombres de docentes entre hojas -------------------------
    alias_disp: dict[str, str] = {}  # clave en disponibilidad -> clave canónica (hoja asignaturas)
    cand = {k: k for k in nombres_asig}
    for kd in nombres_disp:
        destino, modo = empatar(kd, cand, umbral=0.8)
        if destino is None:
            continue
        alias_disp[kd] = destino
        if modo == "aproximado":
            aviso("info", "Docentes", f"'{nombres_disp[kd]}' (disponibilidad) se tomó como '{nombres_asig[destino]}' (asignaturas).")
    docentes: dict[str, Docente] = {}
    for kd, nombre_doc in nombres_asig.items():
        franjas = set()
        for kdisp, destino in alias_disp.items():
            if destino == kd:
                franjas |= disp[kdisp]
        docentes[nombre_doc] = Docente(nombre_doc, franjas, {})
    sin_materias = [nombres_disp[k] for k in nombres_disp if k not in alias_disp]
    if sin_materias:
        aviso("aviso", "Docentes", f"Con disponibilidad pero sin asignaturas registradas (se ignoran): {', '.join(sin_materias)}")
    politica = parametros.get("docentes_sin_disponibilidad", "excluir")
    sin_disp = [d.id for d in docentes.values() if not d.disponibles]
    if sin_disp:
        if politica == "disponible_todo":
            for nd in sin_disp:
                docentes[nd].disponibles = set(range(len(dias) * nb))
            aviso("aviso", "Docentes", f"Sin disponibilidad registrada; se asumen disponibles toda la semana: {', '.join(sin_disp)}")
        else:
            aviso("aviso", "Docentes", f"Sin disponibilidad registrada; no se les asignan clases: {', '.join(sin_disp)}")

    # ---- materias: emparejar nombres de AsignaturasXDocente con la Matriz -----
    materias_matriz = {clave(m): m for lista in materias_grupo.values() for m, _ in lista}
    ruta_alias = restricciones / "alias_materias.json"
    alias = {clave(k): clave(v) for k, v in _leer_json(ruta_alias).get("alias", {}).items()} if ruta_alias.exists() else {}
    no_ofertadas: set[str] = set()
    for kd, mats in habil.items():
        d = docentes[nombres_asig[kd]]
        for mat, p in mats.items():
            if clave(mat) in alias and alias[clave(mat)] in materias_matriz:
                destino, modo = alias[clave(mat)], "alias"
            else:
                destino, modo = empatar(mat, {k: k for k in materias_matriz})
            if destino is None:
                no_ofertadas.add(mat)
                continue
            if modo == "aproximado":
                aviso("info", "Materias", f"'{mat}' ({d.id}) se tomó como '{materias_matriz[destino]}'.")
            d.materias[destino] = min(p, d.materias.get(destino, p))
    if no_ofertadas:
        aviso("info", "Materias", f"Asignaturas de docentes que no están en la Matriz de este periodo (si alguna es la misma materia con otro nombre, agréguela a alias_materias.json): {', '.join(sorted(no_ofertadas))}")

    # ---- inglés y otros bloques fijos -----------------------------------
    eventos: list[EventoFijo] = []
    horas_ingles: dict[str, int] = defaultdict(int)
    ruta_ingles = restricciones / "franjas_ingles.json"
    franjas_ingles = _leer_json(ruta_ingles) if ruta_ingles.exists() else {"grupos": []}
    for gi in franjas_ingles.get("grupos", []):
        k, _ = clave_grupo(gi["grupo"])
        if k not in grupos:
            aviso("aviso", "Inglés", f"'{gi['grupo']}' tiene franja de inglés pero no aparece en la Matriz; se ignora.")
            continue
        if gi.get("turno"):
            grupos[k].turno = gi["turno"]
        for fr in gi.get("franjas_ingles", []):
            b = idx_bloque_inicio.get(hora(fr["inicio"]))
            if b is None:
                aviso("error", "Inglés", f"{gi['grupo']}: hora {fr['inicio']} fuera de la rejilla.")
                continue
            for dia_id in fr["dias"]:
                eventos.append(EventoFijo(k, franja(dia_id, b), "INGLÉS", fr.get("docente"), fr.get("aula"), "franjas_ingles.json"))
                horas_ingles[k] += 1
    sin_turno = [g.nombre for g in grupos.values() if not any(clave_grupo(x["grupo"])[0] == g.id for x in franjas_ingles.get("grupos", []))]
    if sin_turno:
        aviso("aviso", "Turnos", f"Sin turno definido; se usa '{turno_def}': {', '.join(sin_turno)}")

    # ---- requerimientos de aula ---------------------------------------
    req = _leer_json(restricciones / "requerimientos_aula.json") if (restricciones / "requerimientos_aula.json").exists() else {"reglas": []}

    def tipo_aula(mclave: str) -> tuple[str | None, str]:
        for r in req.get("reglas", []):
            if any(clave(p) in mclave for p in r["contiene"]):
                return r["tipo"], r.get("modo", "preferido")
        pd = req.get("por_defecto") or {}
        return pd.get("tipo"), pd.get("modo", "preferido")

    # ---- cursos ----------------------------------------------------------
    cursos: dict[str, Curso] = {}
    for gk, lista in materias_grupo.items():
        g = grupos[gk]
        for mat, horas in lista:
            mk = clave(mat)
            if mk.startswith("INGLES"):
                h = horas_ingles.get(gk, 0)
                if h == 0:
                    aviso("aviso", "Inglés", f"{g.nombre}: la Matriz lista {mat} ({horas} h) pero no hay franja de inglés; no se programa (lo gestiona Idiomas).")
                elif h != horas:
                    aviso("aviso", "Inglés", f"{g.nombre}: {mat} pide {horas} h y la franja bloquea {h} h.")
                if h and "SIN INGLES" in clave(g.nota):
                    aviso("aviso", "Inglés", f"{g.nombre}: la Matriz dice '{g.nota}' pero hay franja de inglés registrada; se respeta la franja.")
                continue
            cid = f"{gk}|{mk}"
            n = 2
            while cid in cursos:
                cid = f"{gk}|{mk}#{n}"
                n += 1
            hab = {d.id: d.materias[mk] for d in docentes.values() if mk in d.materias and d.disponibles and not d.virtual}
            if not hab:
                virtual = f"Por asignar · {mat.title()} ({g.nombre})"
                docentes[virtual] = Docente(virtual, set(range(len(dias) * nb)), {mk: prio_def}, virtual=True)
                hab = {virtual: prio_def}
                aviso("error", "Docentes", f"{g.nombre} · {mat}: ningún docente habilitado con disponibilidad. Se usa '{virtual}'.")
            t, modo = tipo_aula(mk)
            cursos[cid] = Curso(cid, gk, mat, mk, horas, hab, t, modo)

    # ---- preferencias / restricciones adicionales ------------------------
    preferencias: list[Preferencia] = []
    ruta_pref = restricciones / "preferencias_docentes.json"
    if ruta_pref.exists():
        cand_doc = {clave(d): d for d in docentes}
        for p in _leer_json(ruta_pref).get("preferencias", []):
            doc, _ = empatar(p["docente"], cand_doc, umbral=0.8)
            if doc is None:
                aviso("aviso", "Preferencias", f"Docente '{p['docente']}' no existe; preferencia ignorada.")
                continue
            bloques_p = [idx_bloque_id[b] for b in p.get("bloques", [])] or list(range(nb))
            fr = {franja(d, b) for d in p.get("dias", [x.id for x in dias]) for b in bloques_p}
            preferencias.append(Preferencia(doc, p["tipo"], fr, int(p.get("peso", 1)), p.get("origen", "")))

    inst = Instancia(
        nombre=nombre,
        dias=dias,
        bloques=bloques,
        recesos=recesos,
        turnos=turnos,
        aulas=aulas,
        docentes=docentes,
        grupos=grupos,
        cursos=cursos,
        eventos_fijos=eventos,
        preferencias=preferencias,
        parametros=parametros,
        problemas=problemas,
    )
    problemas.extend(diagnostico(inst))
    return inst


def diagnostico(inst: Instancia) -> list[Problema]:
    """Revisa condiciones necesarias de factibilidad antes de resolver."""
    res: list[Problema] = []
    max_dia = int(inst.parametros.get("max_horas_materia_por_dia", 2))
    for g in inst.grupos.values():
        horas = sum(c.horas for c in inst.cursos_de_grupo(g.id))
        libres = inst.n_franjas - len(inst.bloqueadas_grupo(g.id))
        if horas > libres:
            res.append(Problema("error", "Factibilidad", f"{g.nombre}: necesita {horas} h y solo tiene {libres} franjas libres."))
    for c in inst.cursos.values():
        posibles = set()
        for d in c.docentes:
            posibles |= inst.franjas_validas(c, d)
        dias = {inst.dia_de(t) for t in posibles}
        if len(posibles) < c.horas or len(dias) * max_dia < c.horas:
            res.append(Problema("error", "Factibilidad", f"{inst.grupos[c.grupo].nombre} · {c.materia}: {c.horas} h pero sus docentes solo cubren {len(posibles)} franjas en {len(dias)} días."))
        if not inst.aulas_validas(c):
            res.append(Problema("error", "Factibilidad", f"{c.materia} ({c.grupo}): ninguna aula cumple tipo/capacidad."))
    demanda = defaultdict(float)
    for c in inst.cursos.values():
        for d in c.docentes:
            demanda[d] += c.horas / len(c.docentes)
    for d, h in demanda.items():
        cap = len(inst.disponibles_docente(d))
        if not inst.docentes[d].virtual and h > cap:
            res.append(Problema("aviso", "Factibilidad", f"{d}: demanda esperada {h:.0f} h y disponibilidad {cap} h."))
    total_h = sum(c.horas for c in inst.cursos.values())
    cap_aulas = len(inst.aulas) * inst.n_franjas
    if total_h > cap_aulas:
        res.append(Problema("error", "Factibilidad", f"Se necesitan {total_h} h-aula y solo hay {cap_aulas}."))
    return res
