"""Línea de comandos.

  python -m easytimes instancia  [--excel datos.xlsx] [--salida data/instancias/x.json]
  python -m easytimes resolver   --metodo cpsat|ag|bl [--escenario C] [--tiempo 60] [--salida out]
  python -m easytimes comparar   [--metodos cpsat ag bl] [--tiempo 30] [--corridas-ag 10]
  python -m easytimes validar    horario.json
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from easytimes import rutas
from easytimes.io import exportar, formato
from easytimes.io.carga import cargar_instancia
from easytimes.solvers import METODOS, resolver
from easytimes.validator import Validador


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="easytimes")
    ap.add_argument("--excel", default=str(rutas.EXCEL_EJEMPLO))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("instancia", help="Excel -> JSON común")
    p.add_argument("--salida", default=str(rutas.INSTANCIAS / "itiid.json"))

    p = sub.add_parser("resolver")
    p.add_argument("--metodo", choices=list(METODOS), default="cpsat")
    p.add_argument("--escenario", choices=["A", "B", "C"], default="C")
    p.add_argument("--tiempo", type=float, default=60)
    p.add_argument("--semilla", type=int, default=0)
    p.add_argument("--salida", default=str(rutas.SALIDAS / "horario"))

    p = sub.add_parser("comparar")
    p.add_argument("--metodos", nargs="+", choices=list(METODOS), default=list(METODOS))
    p.add_argument("--escenario", choices=["A", "B", "C"], default="C")
    p.add_argument("--tiempo", type=float, default=30)
    p.add_argument("--corridas-ag", type=int, default=10)
    p.add_argument("--corridas-bl", type=int, default=3)
    p.add_argument("--salida", default=str(rutas.SALIDAS / "comparacion.csv"))

    p = sub.add_parser("validar")
    p.add_argument("horario")
    p.add_argument("--escenario", choices=["A", "B", "C"], default="C")

    a = ap.parse_args(argv)
    inst = cargar_instancia(a.excel)

    if a.cmd == "instancia":
        formato.guardar_json(formato.instancia_a_dict(inst), a.salida)
        for pr in inst.problemas:
            print(f"[{pr.nivel}] {pr.tema}: {pr.mensaje}")
        print(f"Instancia guardada en {a.salida}")
    elif a.cmd == "resolver":
        h = resolver(a.metodo, inst, a.escenario, a.tiempo, a.semilla, progreso=None)
        r = Validador(inst, a.escenario).evaluar(h, detalle=True)
        base = Path(a.salida)
        base.parent.mkdir(parents=True, exist_ok=True)
        formato.guardar_json(formato.horario_a_dict(inst, h), base.with_suffix(".json"))
        base.with_suffix(".xlsx").write_bytes(exportar.a_excel(inst, h, r))
        base.with_suffix(".pdf").write_bytes(exportar.a_pdf(inst, h, r))
        print(f"{h.metodo}: factible={r.factible} duras={r.total_duras} blanda={r.penalizacion:.0f} tiempo={h.segundos:.1f}s")
        print(f"Archivos: {base}.json/.xlsx/.pdf")
    elif a.cmd == "comparar":
        from easytimes.experiments.comparar import comparar, resumen

        res = comparar(inst, a.metodos, a.escenario, a.tiempo, {"ag": a.corridas_ag, "bl": a.corridas_bl}, progreso=lambda f, m: print(f"  {f:4.0%} {m}", file=sys.stderr))
        Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
        with open(a.salida, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(res.filas[0]))
            w.writeheader()
            w.writerows(res.filas)
        for r in resumen(res.filas):
            print(r)
    elif a.cmd == "validar":
        h = formato.horario_desde_dict(inst, formato.leer_json(a.horario))
        r = Validador(inst, a.escenario).evaluar(h, detalle=True)
        print(f"Factible: {r.factible} · duras: {r.total_duras} · blanda: {r.penalizacion:.0f}")
        for d in r.detalles[:50]:
            print(f"  - [{d['tipo']}] {d['detalle']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
