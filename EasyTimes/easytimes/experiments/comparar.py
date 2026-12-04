"""Comparación de métodos (P3): mismas instancias, mismo validador y mismo límite de tiempo.

El AG y la búsqueda local son estocásticos, por eso se corren varias veces
(el documento pide 10 corridas por instancia para el AG).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from easytimes.domain import Horario, Instancia
from easytimes.solvers import METODOS, resolver
from easytimes.validator import Validador


@dataclass
class Resultado:
    filas: list[dict] = field(default_factory=list)
    mejores: dict[str, Horario] = field(default_factory=dict)


def fila(inst: Instancia, h: Horario, val: Validador, corrida: int) -> dict:
    r = val.evaluar(h)
    return {
        "Método": h.metodo,
        "Corrida": corrida,
        "Semilla": h.meta.get("semilla"),
        "Factible": r.factible,
        "Violaciones duras": r.total_duras,
        **{f"Dura · {k}": v for k, v in r.duras.items()},
        "Penalización blanda": round(r.penalizacion, 1),
        "Horas muertas (grupos)": r.metricas["horas_muertas_total"],
        "Huecos (docentes)": r.metricas["huecos_docente_total"],
        "% preferencias cumplidas": r.metricas["pct_preferencias_cumplidas"],
        "Prioridad media": r.metricas["prioridad_media"],
        "Tiempo (s)": round(h.segundos, 2),
    }


def comparar(
    inst: Instancia,
    metodos: list[str],
    escenario: str = "C",
    tiempo: float = 30.0,
    corridas: dict[str, int] | None = None,
    progreso=None,
) -> Resultado:
    corridas = corridas or {}
    val = Validador(inst, escenario)
    res = Resultado()
    trabajos = [(m, k) for m in metodos for k in range(corridas.get(m, 1))]
    for i, (m, k) in enumerate(trabajos):
        if progreso:
            progreso(i / len(trabajos), f"{METODOS[m]} · corrida {k + 1}")
        h = resolver(m, inst, escenario, tiempo, semilla=k)
        f = fila(inst, h, val, k + 1)
        f.update({"Escenario": escenario, "Presupuesto (s)": tiempo, "Semilla": k})
        res.filas.append(f)
        actual = res.mejores.get(m)
        if actual is None or (val.evaluar(h).total_duras, val.evaluar(h).penalizacion) < (val.evaluar(actual).total_duras, val.evaluar(actual).penalizacion):
            res.mejores[m] = h
    if progreso:
        progreso(1.0, "Listo")
    return res


def resumen(filas: list[dict]) -> list[dict]:
    """Promedio, desviación y mejor valor por método."""
    por: dict[str, list[dict]] = {}
    for f in filas:
        por.setdefault(f["Método"], []).append(f)
    out = []
    for m, fs in por.items():
        pen = [f["Penalización blanda"] for f in fs]
        validas = [f["Penalización blanda"] for f in fs if f["Factible"]]
        out.append(
            {
                "Método": m,
                "Corridas": len(fs),
                "% factibles": round(100 * sum(f["Factible"] for f in fs) / len(fs)),
                "Duras (prom.)": round(statistics.mean(f["Violaciones duras"] for f in fs), 2),
                "Penalización (mejor)": min(validas) if validas else None,
                "Duras (mín.)": min(f["Violaciones duras"] for f in fs),
                "Penalización (prom.)": round(statistics.mean(pen), 1),
                "Penalización (desv.)": round(statistics.stdev(pen), 1) if len(pen) > 1 else None,
                "Horas muertas (prom.)": round(statistics.mean(f["Horas muertas (grupos)"] for f in fs), 1),
                "Huecos docentes (prom.)": round(statistics.mean(f["Huecos (docentes)"] for f in fs), 1),
                "Tiempo (prom. s)": round(statistics.mean(f["Tiempo (s)"] for f in fs), 1),
            }
        )
    # tabla de posiciones: primero sin violaciones duras, luego menor penalización
    return sorted(out, key=lambda r: (r["Duras (mín.)"], r["Penalización (mejor)"] if r["Penalización (mejor)"] is not None else float("inf")))
