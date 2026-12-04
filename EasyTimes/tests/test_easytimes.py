"""Pruebas del kit: carga, validador, motores, exportación y reprogramación."""

from __future__ import annotations

import pytest

from easytimes.domain import Sesion
from easytimes.io import exportar, formato
from easytimes.io.carga import cargar_instancia
from easytimes.reprogramar import con_indisponibilidad, reprogramar
from easytimes.solvers import resolver
from easytimes.textutil import clave_flexible, empatar
from easytimes.validator import Validador
from easytimes.validator.validador import sesiones_movidas


@pytest.fixture(scope="module")
def inst():
    return cargar_instancia()


@pytest.fixture(scope="module")
def horario(inst):
    return resolver("bl", inst, "C", tiempo=6, semilla=0)


def test_emparejamiento_de_nombres():
    assert clave_flexible("BASE DE DATOS EN LA NUBE") == clave_flexible("BASES DE DATOS EN LA NUBE")
    assert clave_flexible("PROYECTO INTEGRADOR I") != clave_flexible("PROYECTO INTEGRADOR II")
    assert empatar("Janeth", {"JAMETH": "Jameth"}, umbral=0.8)[0] == "Jameth"


def test_carga(inst):
    assert len(inst.grupos) == 10
    assert len(inst.aulas) == 9
    # inglés no se programa: llega como bloque fijo
    assert all(not c.materia_clave.startswith("INGLES") for c in inst.cursos.values())
    assert {e.grupo for e in inst.eventos_fijos} >= {"1-2", "7-1", "INMERSION"}
    # 7-1 y 7-2 no comparten el docente "por asignar"
    v71 = inst.cursos["7-1|HABILIDADES GERENCIALES"].docentes
    v72 = inst.cursos["7-2|HABILIDADES GERENCIALES"].docentes
    assert set(v71).isdisjoint(v72)


def test_receso_no_es_bloque(inst):
    inicios = [b.inicio for b in inst.bloques]
    assert "10:40" not in inicios and "17:39" not in inicios


def test_validador_detecta_choques(inst):
    c = next(iter(inst.cursos.values()))
    d = next(iter(c.docentes))
    t = min(inst.disponibles_docente(d) - inst.bloqueadas_grupo(c.grupo))
    aula = inst.aulas_validas(c)[0]
    r = Validador(inst).evaluar([Sesion(c.id, d, t, aula), Sesion(c.id, d, t, aula)])
    assert r.duras["choque_docente"] == 1
    assert r.duras["choque_grupo"] == 1
    assert r.duras["choque_aula"] == 1
    assert r.duras["horas_no_cubiertas"] > 0


def test_validador_detecta_ingles(inst):
    e = inst.eventos_fijos[0]
    c = inst.cursos_de_grupo(e.grupo)[0]
    d = next(iter(c.docentes))
    r = Validador(inst).evaluar([Sesion(c.id, d, e.franja, inst.aulas_validas(c)[0])])
    assert r.duras["choque_grupo"] == 1


def test_busqueda_local_factible(inst, horario):
    r = Validador(inst, "C").evaluar(horario)
    assert r.factible, r.duras


def test_genetico_factible(inst):
    h = resolver("ag", inst, "C", tiempo=6, semilla=1)
    assert Validador(inst, "C").evaluar(h).factible


def test_cpsat_factible(inst):
    h = resolver("cpsat", inst, "A", tiempo=15)
    assert h.meta["estado"] in ("OPTIMAL", "FEASIBLE")
    assert Validador(inst, "A").evaluar(h).factible


def test_formato_ida_y_vuelta(inst, horario):
    v = Validador(inst)
    h2 = formato.horario_desde_dict(inst, formato.horario_a_dict(inst, horario))
    assert v.evaluar(h2).penalizacion == v.evaluar(horario).penalizacion
    i2 = formato.instancia_desde_dict(formato.instancia_a_dict(inst))
    assert Validador(i2).evaluar(horario).penalizacion == v.evaluar(horario).penalizacion


def test_exportacion(inst, horario, tmp_path):
    r = Validador(inst).evaluar(horario, detalle=True)
    xlsx = exportar.a_excel(inst, horario, r)
    pdf = exportar.a_pdf(inst, horario, r)
    assert xlsx[:2] == b"PK" and pdf[:4] == b"%PDF"
    ruta = tmp_path / "h.xlsx"
    ruta.write_bytes(xlsx)
    h2 = formato.horario_desde_excel(inst, ruta)
    assert Validador(inst).evaluar(h2).total_duras == r.total_duras


def test_reprogramacion_mueve_poco(inst, horario):
    nb = inst.n_bloques
    doc = next(s.docente for s in horario.sesiones if s.franja // nb == 2 and not inst.docentes[s.docente].virtual)
    nueva = con_indisponibilidad(inst, doc, [2])
    assert not Validador(nueva).evaluar(horario).factible
    h = reprogramar(nueva, horario, "C", tiempo=20)
    assert Validador(nueva).evaluar(h).factible
    assert sesiones_movidas(horario, h) < len(horario.sesiones) // 4
