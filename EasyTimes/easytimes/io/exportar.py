"""Exportación (R1): Excel y PDF con sábana general, por grupo, por docente y por aula."""

from __future__ import annotations

import io
from collections import Counter
from xml.sax.saxutils import escape
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepInFrame, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from easytimes.domain import Horario, Instancia
from easytimes.io import vistas
from easytimes.validator import DURAS, Reporte
from easytimes.textutil import clave

TINTA = "1F2937"
SUAVE = "6B7280"
LINEA = "E5E7EB"


_TITULO_CARGA = "Carga docente semanal por materia"
_NOTA_CARGA = ("Una hora académica por bloque programado, sumando todos los grupos. "
               "Incluye clases fijas de Inglés; excluye docentes por asignar y registros inválidos de curso o franja.")
_CABECERA_CARGA = ("Docente", "Materia", "Horas por semana")


def carga_docente(inst: Instancia, h: Horario) -> list[tuple[str, str, int]]:
    """Horas académicas asignadas por docente y materia, no por grupo."""
    conteo = Counter()
    nombres = {}
    def agregar(docente, materia, materia_clave, franja):
        if not docente or not 0 <= franja < inst.n_franjas:
            return
        if docente in inst.docentes and inst.docentes[docente].virtual:
            return
        k = (docente, materia_clave)
        nombres.setdefault(k, vistas.corto(materia, 1000))
        conteo[k] += 1

    for sesion in h.sesiones:
        curso = inst.cursos.get(sesion.curso)
        if curso is not None and sesion.docente in inst.docentes:
            agregar(sesion.docente, curso.materia, curso.materia_clave, sesion.franja)
    # Los docentes de Inglés pueden no pertenecer al catálogo de docentes del motor.
    for evento in inst.eventos_fijos:
        if evento.grupo in inst.grupos and clave(evento.etiqueta) == "INGLES":
            agregar(evento.docente, evento.etiqueta, "INGLES", evento.franja)
    return [(d, nombres[(d, m)], conteo[(d, m)])
            for d, m in sorted(conteo, key=lambda k: (clave(k[0]), k[1]))]


# ============================== Excel ==================================
def _fill(hex6: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex6.lstrip("#"))


_BORDE = Border(*(Side(style="thin", color=LINEA),) * 4)
_CENTRO = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _cabecera(ws, fila: int, col: int, texto: str, ancho: int = 1) -> None:
    c = ws.cell(fila, col, texto)
    c.font = Font(bold=True, color="FFFFFF", size=10)
    c.fill = _fill(TINTA)
    c.alignment = _CENTRO
    if ancho > 1:
        ws.merge_cells(start_row=fila, start_column=col, end_row=fila, end_column=col + ancho - 1)


def _texto_celdas(celdas: list[vistas.Celda]) -> str:
    return "\n— — —\n".join("\n".join(x for x in (c.titulo, c.linea1, c.linea2) if x) for c in celdas)


def _rejilla_excel(ws, fila: int, inst: Instancia, h: Horario, vista: str, entidad: str, bloques: list[int]) -> int:
    ws.cell(fila, 1, vistas.nombre_entidad(inst, vista, entidad)).font = Font(bold=True, size=13, color=TINTA)
    fila += 1
    _cabecera(ws, fila, 1, "Hora")
    for d, dia in enumerate(inst.dias):
        _cabecera(ws, fila, 2 + d, dia.nombre)
    fila += 1
    rej = vistas.rejilla(inst, h, vista, entidad)
    for b in bloques:
        ws.cell(fila, 1, inst.bloques[b].etiqueta).alignment = _CENTRO
        ws.cell(fila, 1).font = Font(size=9, color=SUAVE)
        ws.cell(fila, 1).border = _BORDE
        for d in range(inst.n_dias):
            celdas = rej.get((d, b), [])
            c = ws.cell(fila, 2 + d, _texto_celdas(celdas))
            c.alignment = _CENTRO
            c.border = _BORDE
            c.font = Font(size=9, color="B91C1C" if len(celdas) > 1 else TINTA, bold=len(celdas) > 1)
            if celdas:
                c.fill = _fill(celdas[0].color)
        ws.row_dimensions[fila].height = 48
        fila += 1
        r = vistas.receso_despues(inst, b)
        if r and b != bloques[-1]:
            ws.cell(fila, 1, f"{r.inicio}–{r.fin}").font = Font(size=8, color=SUAVE)
            ws.cell(fila, 2, "Receso").font = Font(size=8, italic=True, color=SUAVE)
            ws.merge_cells(start_row=fila, start_column=2, end_row=fila, end_column=1 + inst.n_dias)
            ws.cell(fila, 2).alignment = _CENTRO
            ws.row_dimensions[fila].height = 14
            fila += 1
    return fila + 1


def _advertencia(inst, h, reporte):
    if reporte is not None and not reporte.factible:
        return "NO VÁLIDO PARA USO INSTITUCIONAL"
    if h.meta.get("experimental") or any(inst.docentes[s.docente].virtual for s in h.sesiones if s.docente in inst.docentes) or any(a.capacidad is None for a in inst.aulas.values()) or any(g.alumnos is None for g in inst.grupos.values()):
        return "PRELIMINAR · datos pendientes o resultado experimental"
    return ""


def a_excel(inst: Instancia, h: Horario, reporte: Reporte | None = None) -> bytes:
    wb = Workbook()
    bloques = vistas.rango_bloques(inst, h)

    # Sábana general
    ws = wb.active
    ws.title = "Sábana general"
    grupos = list(inst.grupos)
    ws.cell(1, 1, f"Sábana general · {inst.nombre} · {h.metodo} (escenario {h.escenario})").font = Font(bold=True, size=14, color=TINTA)
    ws.cell(2, 1, _advertencia(inst,h,reporte)).font = Font(bold=True, color="B91C1C")
    sab = vistas.sabana(inst, h)
    fila = 3
    _cabecera(ws, fila, 1, "Hora")
    _cabecera(ws, fila + 1, 1, "")
    for d, dia in enumerate(inst.dias):
        col = 2 + d * len(grupos)
        _cabecera(ws, fila, col, dia.nombre, len(grupos))
        for j, g in enumerate(grupos):
            c = ws.cell(fila + 1, col + j, inst.grupos[g].nombre.replace("ITIID ", ""))
            c.font = Font(bold=True, size=9, color=TINTA)
            c.fill = _fill("F3F4F6")
            c.alignment = _CENTRO
            c.border = _BORDE
    fila += 2
    for b in bloques:
        ws.cell(fila, 1, inst.bloques[b].etiqueta).font = Font(size=9, color=SUAVE)
        ws.cell(fila, 1).alignment = _CENTRO
        for d in range(inst.n_dias):
            for j, g in enumerate(grupos):
                celdas = sab.get((g, d, b), [])
                c = ws.cell(fila, 2 + d * len(grupos) + j, _texto_celdas(celdas))
                c.alignment = _CENTRO
                c.border = _BORDE
                c.font = Font(size=8, color="B91C1C" if len(celdas) > 1 else TINTA)
                if celdas:
                    c.fill = _fill(celdas[0].color)
        ws.row_dimensions[fila].height = 44
        fila += 1
        r = vistas.receso_despues(inst, b)
        if r and b != bloques[-1]:
            ws.cell(fila, 1, "Receso").font = Font(size=8, italic=True, color=SUAVE)
            fila += 1
    ws.column_dimensions["A"].width = 13
    for col in range(2, 2 + inst.n_dias * len(grupos)):
        ws.column_dimensions[get_column_letter(col)].width = 15
    ws.freeze_panes = "B5"

    # Por grupo / docente / aula
    for vista, titulo in (("grupo", "Por grupo"), ("docente", "Por docente"), ("aula", "Por aula")):
        ws = wb.create_sheet(titulo)
        fila = 1
        for e in vistas.entidades(inst, h, vista):
            fila = _rejilla_excel(ws, fila, inst, h, vista, e, bloques)
        ws.column_dimensions["A"].width = 13
        for d in range(inst.n_dias):
            ws.column_dimensions[get_column_letter(2 + d)].width = 26

    # Listado plano
    ws = wb.create_sheet("Listado")
    filas = vistas.listado(inst, h)
    if filas:
        for j, k in enumerate(filas[0]):
            _cabecera(ws, 1, j + 1, k)
            ws.column_dimensions[get_column_letter(j + 1)].width = 18 if k not in ("Materia",) else 44
        for i, f in enumerate(filas, start=2):
            for j, v in enumerate(f.values()):
                ws.cell(i, j + 1, v)
        ws.auto_filter.ref = f"A1:{get_column_letter(len(filas[0]))}{len(filas) + 1}"

    # Validación
    if reporte is not None:
        ws = wb.create_sheet("Validación")
        ws.cell(1, 1, "Resultado del validador común").font = Font(bold=True, size=13)
        ws.cell(2, 1, "Factible" if reporte.factible else "NO factible").font = Font(bold=True, color="15803D" if reporte.factible else "B91C1C")
        ws.cell(3, 1, "Penalización blanda")
        ws.cell(3, 2, round(reporte.penalizacion, 2))
        fila = 5
        _cabecera(ws, fila, 1, "Restricción dura")
        _cabecera(ws, fila, 2, "Violaciones")
        for k, v in reporte.duras.items():
            fila += 1
            ws.cell(fila, 1, DURAS[k])
            ws.cell(fila, 2, v)
        fila += 2
        _cabecera(ws, fila, 1, "Criterio blando")
        _cabecera(ws, fila, 2, "Valor")
        _cabecera(ws, fila, 3, "Peso")
        _cabecera(ws, fila, 4, "Penalización")
        for k, v in reporte.blandas.items():
            fila += 1
            p = reporte.pesos.get(k, 0)
            for j, val in enumerate((k.replace("_", " "), round(v, 2), p, round(p * v, 2))):
                ws.cell(fila, j + 1, val)
        ws.column_dimensions["A"].width = 52
        for col in "BCD":
            ws.column_dimensions[col].width = 14

    # Resumen final de carga docente semanal.
    ws = wb.create_sheet("Carga docente")
    ws.merge_cells("A1:C1")
    ws.cell(1, 1, _TITULO_CARGA).font = Font(bold=True, size=14, color=TINTA)
    ws.merge_cells("A2:C2")
    ws.cell(2, 1, _NOTA_CARGA).alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[2].height = 32
    for j, titulo in enumerate(_CABECERA_CARGA, 1):
        _cabecera(ws, 4, j, titulo)
    filas_carga = carga_docente(inst, h)
    for i, fila_carga in enumerate(filas_carga, 5):
        for j, valor in enumerate(fila_carga, 1):
            c = ws.cell(i, j, valor)
            c.font = Font(size=10, color=TINTA)
            c.alignment = Alignment(horizontal="center" if j == 3 else "left", vertical="center", wrap_text=True)
            c.border = _BORDE
            if i % 2 == 0:
                c.fill = _fill("F3F4F6")
        ws.row_dimensions[i].height = 30
    for col, width in zip("ABC", (30, 65, 22)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:C{4 + len(filas_carga)}"
    ws.print_title_rows = "1:4"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# =============================== PDF ===================================
_ESTILO = ParagraphStyle("c", fontName="Helvetica", fontSize=7, leading=8.5, alignment=1, textColor=colors.HexColor("#" + TINTA))
_ESTILO_T = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=colors.HexColor("#" + TINTA))
_ESTILO_S = ParagraphStyle("s", fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#" + SUAVE))


def _p(celdas: list[vistas.Celda], tam: float = 7) -> Paragraph | str:
    if not celdas:
        return ""
    partes = []
    for c in celdas:
        partes.append(f"<b>{escape(c.titulo)}</b><br/>" + "<br/>".join(escape(x) for x in (c.linea1, c.linea2) if x))
    estilo = ParagraphStyle("x", parent=_ESTILO, fontSize=tam, leading=tam * 1.2, textColor=colors.HexColor("#B91C1C") if len(celdas) > 1 else _ESTILO.textColor)
    return Paragraph("<br/>".join(partes), estilo)


def _tabla(datos, anchos, fondos, filas_receso) -> Table:
    t = Table(datos, colWidths=anchos, repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + TINTA)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#" + LINEA)),
        ("TEXTCOLOR", (0, 1), (0, -1), colors.HexColor("#" + SUAVE)),
    ]
    for (fila, col), hexc in fondos.items():
        estilo.append(("BACKGROUND", (col, fila), (col, fila), colors.HexColor(hexc)))
    for fila in filas_receso:
        estilo += [("SPAN", (1, fila), (-1, fila)), ("BACKGROUND", (0, fila), (-1, fila), colors.HexColor("#F9FAFB"))]
    t.setStyle(TableStyle(estilo))
    return t


def a_pdf(inst: Instancia, h: Horario, reporte: Reporte | None = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(letter), leftMargin=1.2 * cm, rightMargin=1.2 * cm, topMargin=1.2 * cm, bottomMargin=1.2 * cm, title=f"Horario {inst.nombre}")
    ancho = landscape(letter)[0] - 2.4 * cm
    bloques = vistas.rango_bloques(inst, h)
    story = []

    # Portada
    story.append(Paragraph(f"Horario {inst.nombre}", _ESTILO_T))
    estado = ""
    if reporte is not None:
        estado = f" · {'Factible' if reporte.factible else 'NO factible'} · penalización blanda {reporte.penalizacion:,.0f}"
    story.append(Paragraph(f"{h.metodo} · escenario {h.escenario}{estado} · generado {datetime.now():%d/%m/%Y %H:%M}", _ESTILO_S))
    if _advertencia(inst,h,reporte):
        story.append(Paragraph(_advertencia(inst,h,reporte), _ESTILO_S))
    story.append(Spacer(1, 10))

    # Sábana general: una página por día
    grupos = list(inst.grupos)
    sab = vistas.sabana(inst, h)
    for d, dia in enumerate(inst.dias):
        story.append(Paragraph(f"Sábana general · {dia.nombre}", _ESTILO_T))
        story.append(Spacer(1, 6))
        datos = [["Hora"] + [inst.grupos[g].nombre.replace("ITIID ", "") for g in grupos]]
        fondos, recesos = {}, []
        for b in bloques:
            fila = [inst.bloques[b].etiqueta]
            for j, g in enumerate(grupos):
                cs = sab.get((g, d, b), [])
                fila.append(_p(cs, 6.3))
                if cs:
                    fondos[(len(datos), j + 1)] = cs[0].color
            datos.append(fila)
            r = vistas.receso_despues(inst, b)
            if r and b != bloques[-1]:
                recesos.append(len(datos))
                datos.append([f"{r.inicio}–{r.fin}", "Receso"] + [""] * (len(grupos) - 1))
        col0 = 2.2 * cm
        story.append(KeepInFrame(ancho-12, doc.height-110, [_tabla(datos, [col0] + [(ancho - col0) / len(grupos)] * len(grupos), fondos, recesos)], mode="shrink"))
        story.append(PageBreak())

    # Por grupo, docente y aula: una página por entidad
    for vista in ("grupo", "docente", "aula"):
        for e in vistas.entidades(inst, h, vista):
            story.append(Paragraph(vistas.nombre_entidad(inst, vista, e), _ESTILO_T))
            story.append(Paragraph(f"Horario por {vistas.VISTAS[vista].lower()}", _ESTILO_S))
            story.append(Spacer(1, 6))
            rej = vistas.rejilla(inst, h, vista, e, completo=True)
            datos = [["Hora"] + [x.nombre for x in inst.dias]]
            fondos, recesos = {}, []
            for b in bloques:
                fila = [inst.bloques[b].etiqueta]
                for d in range(inst.n_dias):
                    cs = rej.get((d, b), [])
                    fila.append(_p(cs, 7.5))
                    if cs:
                        fondos[(len(datos), d + 1)] = cs[0].color
                datos.append(fila)
                r = vistas.receso_despues(inst, b)
                if r and b != bloques[-1]:
                    recesos.append(len(datos))
                    datos.append([f"{r.inicio}–{r.fin}", "Receso"] + [""] * (inst.n_dias - 1))
            col0 = 2.4 * cm
            story.append(KeepInFrame(ancho-12, doc.height-60, [_tabla(datos, [col0] + [(ancho - col0) / inst.n_dias] * inst.n_dias, fondos, recesos)], mode="shrink"))
            story.append(PageBreak())
    # Anexo final; la tabla fluye a otras páginas y repite su encabezado.
    story.append(Paragraph(_TITULO_CARGA, _ESTILO_T))
    story.append(Paragraph(_NOTA_CARGA, _ESTILO_S))
    story.append(Spacer(1, 8))
    estilo_carga = ParagraphStyle("carga", parent=_ESTILO, fontSize=10, leading=13, alignment=0)
    datos = [list(_CABECERA_CARGA)]
    for docente, materia, horas in carga_docente(inst, h):
        datos.append([Paragraph(escape(docente), estilo_carga),
                      Paragraph(escape(materia), estilo_carga), str(horas)])
    if len(datos) == 1:
        datos.append(["Sin docentes con clases asignadas", "", ""])
    ancho_carga = ancho - 12
    tabla = Table(datos, colWidths=[ancho_carga * p for p in (0.29, 0.51, 0.20)], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + TINTA)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4F6")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#" + LINEA)),
    ]))
    story.append(tabla)
    doc.build(story)
    return buf.getvalue()
