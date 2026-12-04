"""Piezas visuales de la interfaz (HTML de las rejillas y estilos)."""

from __future__ import annotations

from html import escape

from easytimes.domain import Horario, Instancia
from easytimes.io import vistas

CSS = """
<style>
:root { --tinta:#111827; --suave:#6B7280; --linea:#E5E7EB; --fondo:#F7F8FA; --acento:#4F46E5; }
.block-container { padding-top: 2.2rem; max-width: 1320px; }
h1, h2, h3 { letter-spacing: -0.01em; }
.et-sub { color: var(--suave); font-size: 0.95rem; margin-top: -0.6rem; margin-bottom: 1.2rem; }
.et-paso { display:inline-block; font-size:0.72rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase;
           color: var(--acento); margin-bottom: .15rem; }
div[data-testid="stMetric"] { background: var(--fondo); border: 1px solid var(--linea); border-radius: 12px; padding: 12px 16px; }
div[data-testid="stMetricLabel"] p { color: var(--suave); font-size: .8rem; }
.et-tabla { width:100%; border-collapse: separate; border-spacing: 4px; table-layout: fixed; font-family: inherit; }
.et-tabla th { font-size: .78rem; font-weight: 600; color: var(--suave); text-align:center; padding: 4px 2px; }
.et-tabla td.hora { width: 92px; font-size: .74rem; color: var(--suave); text-align: right; padding-right: 8px; white-space: nowrap; }
.et-tabla td.celda { border-radius: 9px; padding: 7px 8px; vertical-align: top; height: 58px; background: #FAFAFB;
                     border: 1px solid transparent; }
.et-tabla td.vacia { background: #FAFAFB; }
.et-tabla td.fijo  { background-image: repeating-linear-gradient(135deg, rgba(0,0,0,.035) 0 6px, transparent 6px 12px); }
.et-tabla td.choque { border: 1.5px solid #DC2626; }
.et-tabla .t { font-size: .78rem; font-weight: 600; color: var(--tinta); line-height: 1.2; }
.et-tabla .l { font-size: .7rem; color: #4B5563; line-height: 1.25; }
.et-tabla tr.receso td { height: 18px; padding: 0; font-size: .68rem; color: #9CA3AF; text-align:center; font-style: italic;
                         background: transparent; }
.et-tabla.sabana td.celda { height: 50px; padding: 5px 6px; }
.et-tabla.sabana .t { font-size: .7rem; }
.et-tabla.sabana .l { font-size: .64rem; }
.et-chip { display:inline-block; padding: 2px 10px; border-radius: 999px; font-size: .75rem; font-weight: 600; }
.et-ok { background:#DCFCE7; color:#166534; } .et-mal { background:#FEE2E2; color:#991B1B; }
.et-nota { color: var(--suave); font-size: .82rem; }
</style>
"""


def _celdas_html(celdas: list[vistas.Celda]) -> tuple[str, str, str]:
    if not celdas:
        return "", "celda vacia", ""
    clases = "celda" + (" fijo" if any(c.fijo for c in celdas) else "") + (" choque" if len(celdas) > 1 else "")
    partes = []
    for c in celdas:
        lineas = "".join(f'<div class="l">{escape(x)}</div>' for x in (c.linea1, c.linea2) if x)
        partes.append(f'<div class="t">{escape(c.titulo)}</div>{lineas}')
    return "<hr style='margin:4px 0;border:0;border-top:1px dashed #DC2626'>".join(partes), clases, celdas[0].color


def rejilla(inst: Instancia, h: Horario, vista: str, entidad: str) -> str:
    bloques = vistas.rango_bloques(inst, h)
    rej = vistas.rejilla(inst, h, vista, entidad)
    filas = ["<tr><th></th>" + "".join(f"<th>{escape(d.nombre)}</th>" for d in inst.dias) + "</tr>"]
    for b in bloques:
        tds = []
        for d in range(inst.n_dias):
            contenido, clases, color = _celdas_html(rej.get((d, b), []))
            estilo = f' style="background-color:{color}"' if color else ""
            tds.append(f'<td class="{clases}"{estilo}>{contenido}</td>')
        filas.append(f'<tr><td class="hora">{inst.bloques[b].etiqueta}</td>{"".join(tds)}</tr>')
        r = vistas.receso_despues(inst, b)
        if r and b != bloques[-1]:
            filas.append(f'<tr class="receso"><td class="hora">{r.inicio}–{r.fin}</td><td colspan="{inst.n_dias}">Receso</td></tr>')
    return f'<table class="et-tabla">{"".join(filas)}</table>'


def sabana(inst: Instancia, h: Horario, dia: int) -> str:
    bloques = vistas.rango_bloques(inst, h)
    sab = vistas.sabana(inst, h)
    grupos = list(inst.grupos)
    filas = ["<tr><th></th>" + "".join(f"<th>{escape(inst.grupos[g].nombre.replace('ITIID ', ''))}</th>" for g in grupos) + "</tr>"]
    for b in bloques:
        tds = []
        for g in grupos:
            contenido, clases, color = _celdas_html(sab.get((g, dia, b), []))
            estilo = f' style="background-color:{color}"' if color else ""
            tds.append(f'<td class="{clases}"{estilo}>{contenido}</td>')
        filas.append(f'<tr><td class="hora">{inst.bloques[b].etiqueta}</td>{"".join(tds)}</tr>')
        r = vistas.receso_despues(inst, b)
        if r and b != bloques[-1]:
            filas.append(f'<tr class="receso"><td class="hora">{r.inicio}–{r.fin}</td><td colspan="{len(grupos)}">Receso</td></tr>')
    return f'<table class="et-tabla sabana">{"".join(filas)}</table>'


def chip(ok: bool, si: str = "Factible", no: str = "No factible") -> str:
    return f'<span class="et-chip {"et-ok" if ok else "et-mal"}">{si if ok else no}</span>'
