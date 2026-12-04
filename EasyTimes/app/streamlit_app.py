"""EasyTimes · interfaz.

Ejecutar desde la raíz del proyecto:
    .venv/bin/streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import io
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "app"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import componentes as ui  # noqa: E402
from easytimes import escenarios, rutas  # noqa: E402
from easytimes.domain import Horario, Instancia  # noqa: E402
from easytimes.io import exportar, formato, vistas  # noqa: E402
from easytimes.io.carga import cargar_instancia  # noqa: E402
from easytimes.solvers import METODOS, resolver  # noqa: E402
from easytimes.validator import DURAS, Validador  # noqa: E402

st.set_page_config(page_title="EasyTimes · Horarios ITIID", page_icon=":material/calendar_month:", layout="wide")
st.html(ui.CSS)

ESC = escenarios.nombres()
CRIT = escenarios.descripcion_criterios()
ESC_DESC = {
    "A": "Menos horas muertas y jornadas cortas para los grupos.",
    "B": "Menos huecos, mejor prioridad y carga equilibrada para docentes.",
    "C": "Balance entre estudiantes y docentes.",
}

# ============================== estado =================================
ss = st.session_state
ss.setdefault("inst", None)
ss.setdefault("fuente", None)
ss.setdefault("horarios", {})  # id -> Horario
ss.setdefault("comparacion", None)
ss.setdefault("seleccion", None)


def cargar(archivo, nombre: str) -> None:
    for k in ("llm_borrador", "llm_json", "llm_filas", "llm_registros", "llm_eval"):
        ss.pop(k, None)
    ss.inst = cargar_instancia(archivo)
    ss.fuente = nombre
    ss.horarios = {}
    ss.comparacion = None
    ss.seleccion = None


if ss.inst is None and rutas.EXCEL_EJEMPLO.exists():
    cargar(rutas.EXCEL_EJEMPLO, rutas.EXCEL_EJEMPLO.name)


def encabezado(paso: str, titulo: str, sub: str) -> None:
    st.markdown(f'<div class="et-paso">{paso}</div>', unsafe_allow_html=True)
    st.title(titulo)
    st.markdown(f'<div class="et-sub">{sub}</div>', unsafe_allow_html=True)


def requiere_instancia() -> Instancia | None:
    if ss.inst is None:
        st.info("Primero carga los datos en la sección **Datos**.", icon=":material/info:")
        return None
    return ss.inst


def guardar_horario(h: Horario) -> str:
    hid = f"{h.metodo} · {h.escenario} · {datetime.now():%H:%M:%S}"
    ss.horarios[hid] = h
    ss.seleccion = hid
    return hid


def _excel(_inst, _h, clave: str) -> bytes:
    return exportar.a_excel(_inst, _h, Validador(_inst, _h.escenario).evaluar(_h, detalle=True))


def _pdf(_inst, _h, clave: str) -> bytes:
    return exportar.a_pdf(_inst, _h, Validador(_inst, _h.escenario).evaluar(_h, detalle=True))


def tarjeta_resultado(inst: Instancia, h: Horario, escenario: str | None = None) -> None:
    r = Validador(inst, escenario or h.escenario).evaluar(h)
    c = st.columns(5)
    c[0].metric("Estado", "Factible" if r.factible else "No factible")
    c[1].metric("Violaciones duras", r.total_duras)
    c[2].metric("Penalización blanda", f"{r.penalizacion:,.0f}")
    c[3].metric("Horas muertas (grupos)", r.metricas["horas_muertas_total"])
    c[4].metric("Tiempo", f"{h.segundos:.1f} s")


# ============================== páginas ================================
def pagina_datos() -> None:
    encabezado("Paso 1", "Datos", "Carga el Excel de entrada. Las restricciones fijas (aulas, inglés, bloques) se leen de la carpeta <code>restrictions/</code>.")
    col1, col2 = st.columns([3, 1], vertical_alignment="bottom")
    with col1:
        archivo = st.file_uploader("Excel académico o instancia JSON común", type=["xlsx", "json"])
    with col2:
        if st.button("Usar datos de ejemplo", icon=":material/restart_alt:", use_container_width=True):
            cargar(rutas.EXCEL_EJEMPLO, rutas.EXCEL_EJEMPLO.name)
    if archivo is not None and archivo.name != ss.fuente:
        try:
            if archivo.name.endswith(".json"):
                nueva = formato.instancia_desde_dict(json.load(archivo))
                ss.inst, ss.fuente = nueva, archivo.name
                ss.horarios, ss.comparacion, ss.seleccion = {}, None, None
                for k in ("llm_borrador", "llm_json", "llm_filas", "llm_registros", "llm_eval"):
                    ss.pop(k, None)
            else:
                cargar(archivo, archivo.name)
            st.toast(f"Datos cargados: {archivo.name}", icon=":material/check_circle:")
        except Exception as e:  # noqa: BLE001
            st.error(f"No se pudo leer el archivo: {e}")
            return
    inst = requiere_instancia()
    if inst is None:
        return

    reales = [d for d in inst.docentes.values() if not d.virtual]
    st.caption(f"Fuente: **{ss.fuente}**")
    m = st.columns(6)
    m[0].metric("Grupos", len(inst.grupos))
    m[1].metric("Cursos", len(inst.cursos))
    m[2].metric("Docentes", f"{sum(1 for d in reales if d.disponibles)} / {len(reales)}", help="Con disponibilidad / registrados")
    m[3].metric("Aulas", len(inst.aulas))
    m[4].metric("Horas a programar", sum(c.horas for c in inst.cursos.values()))
    m[5].metric("Bloques fijos (inglés)", len(inst.eventos_fijos))

    errores = [p for p in inst.problemas if p.nivel == "error"]
    avisos = [p for p in inst.problemas if p.nivel == "aviso"]
    infos = [p for p in inst.problemas if p.nivel == "info"]
    st.subheader("Revisión de datos")
    st.markdown('<div class="et-nota">Faltantes e inconsistencias detectados al armar la instancia. No detienen la carga: se informan para que la coordinación decida.</div>', unsafe_allow_html=True)
    for titulo, lista, icono, abierto in (("Errores", errores, ":material/error:", True), ("Avisos", avisos, ":material/warning:", False), ("Información", infos, ":material/info:", False)):
        if lista:
            with st.expander(f"{titulo} ({len(lista)})", expanded=abierto, icon=icono):
                for p in lista:
                    st.markdown(f"- **{p.tema}.** {p.mensaje}")

    st.subheader("Instancia")
    t1, t2, t3, t4 = st.tabs(["Cursos", "Docentes", "Aulas", "Bloques fijos"])
    with t1:
        df = pd.DataFrame(
            [
                {
                    "Grupo": inst.grupos[c.grupo].nombre,
                    "Materia": c.materia,
                    "Horas": c.horas,
                    "Docentes habilitados (prioridad)": ", ".join(f"{vistas.docente(inst, d)} ({p})" for d, p in sorted(c.docentes.items(), key=lambda x: x[1])),
                    "Aula": (c.tipo_aula or "").replace("_", " ") + (" · requerida" if c.modo_aula == "requerido" else ""),
                }
                for c in inst.cursos.values()
            ]
        )
        st.dataframe(df, hide_index=True, use_container_width=True, height=420)
    with t2:
        df = pd.DataFrame(
            [
                {
                    "Docente": d.id,
                    "Horas disponibles": len(inst.disponibles_docente(d.id)),
                    "Materias que puede impartir": len(d.materias),
                    "Materias": ", ".join(vistas.corto(k, 40) for k in d.materias),
                }
                for d in reales
            ]
        ).sort_values("Horas disponibles", ascending=False)
        st.dataframe(df, hide_index=True, use_container_width=True, height=420)
    with t3:
        st.dataframe(pd.DataFrame([{"Aula": a.id, "Tipo": a.tipo.replace("_", " "), "Capacidad": a.capacidad, "Edificio": a.edificio} for a in inst.aulas.values()]), hide_index=True, use_container_width=True)
    with t4:
        filas = [{"Grupo": inst.grupos[e.grupo].nombre, "Franja": inst.etiqueta_franja(e.franja), "Bloque": e.etiqueta, "Docente": e.docente, "Origen": e.origen} for e in inst.eventos_fijos]
        st.dataframe(pd.DataFrame(filas), hide_index=True, use_container_width=True, height=380)

    st.download_button(
        "Descargar instancia (JSON común)",
        json.dumps(formato.instancia_a_dict(inst), ensure_ascii=False, indent=2),
        file_name="instancia_itiid.json",
        mime="application/json",
        icon=":material/download:",
    )


def pagina_generar() -> None:
    encabezado("Paso 2", "Generar horario", "El motor decide las asignaciones y el validador común las revisa. Ninguna asignación la hace un LLM.")
    inst = requiere_instancia()
    if inst is None:
        return
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            metodo = st.segmented_control("Método", list(METODOS), format_func=METODOS.get, default="cpsat", key="gen_metodo") or "cpsat"
            st.caption(
                {
                    "cpsat": "Programación por restricciones (OR-Tools). Motor principal: garantiza restricciones duras y optimiza los criterios blandos.",
                    "ag": "Población de horarios que evoluciona con selección por torneo, cruce por grupo, mutación y reparación.",
                    "bl": "Hill climbing con reinicios desde una solución construida con backtracking MRV.",
                }[metodo]
            )
        with c2:
            escenario = st.segmented_control("Escenario", list(ESC), format_func=lambda k: f"{k} · {ESC[k]}", default="C", key="gen_esc") or "C"
            st.caption(ESC_DESC[escenario])
        c3, c4, c5 = st.columns([2, 1, 1], vertical_alignment="bottom")
        tiempo = c3.slider("Límite de tiempo (s)", 5, 300, 60 if metodo == "cpsat" else 30, step=5)
        semilla = c4.number_input("Semilla", 0, 9999, 0)
        ir = c5.button("Generar horario", type="primary", icon=":material/bolt:", use_container_width=True)

    if ir:
        barra = st.progress(0.0, text="Preparando…")

        def progreso(f: float, costo: float) -> None:
            barra.progress(f, text=f"Buscando… mejor costo {costo:,.0f}")

        with st.spinner(f"Resolviendo con {METODOS[metodo]}…"):
            h = resolver(metodo, inst, escenario, float(tiempo), int(semilla), progreso=progreso if metodo != "cpsat" else None)
        barra.empty()
        if not h.sesiones:
            st.error(f"El motor no encontró solución ({h.meta.get('estado', 'sin estado')}). Revisa los errores en **Datos** o aumenta el tiempo.")
        else:
            hid = guardar_horario(h)
            st.success(f"Horario generado: **{hid}**", icon=":material/check_circle:")
            tarjeta_resultado(inst, h)
            if h.meta.get("estado"):
                st.caption(f"Estado CP-SAT: {h.meta['estado']} · cota inferior {h.meta.get('cota', 0):,.0f} · {h.meta.get('variables', 0):,} variables")
            st.page_link(PAGINAS["horarios"], label="Ver horario", icon=":material/arrow_forward:")

    if ss.horarios:
        st.subheader("Horarios generados")
        filas = []
        for hid, h in ss.horarios.items():
            r = Validador(inst, h.escenario).evaluar(h)
            filas.append({"Horario": hid, "Factible": r.factible, "Duras": r.total_duras, "Penalización": round(r.penalizacion), "Horas muertas": r.metricas["horas_muertas_total"], "Huecos docentes": r.metricas["huecos_docente_total"], "Tiempo (s)": round(h.segundos, 1)})
        st.dataframe(pd.DataFrame(filas), hide_index=True, use_container_width=True)


def pagina_horarios() -> None:
    encabezado("Paso 3", "Horarios", "Sábana general del programa y horarios por grupo, docente y aula. Exporta en Excel o PDF.")
    inst = requiere_instancia()
    if inst is None:
        return
    if not ss.horarios:
        st.info("Aún no hay horarios. Genera uno en **Generar**.", icon=":material/info:")
        return
    ids = list(ss.horarios)
    idx = ids.index(ss.seleccion) if ss.seleccion in ids else len(ids) - 1
    c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
    hid = c1.selectbox("Horario", ids, index=idx)
    ss.seleccion = hid
    h = ss.horarios[hid]
    r = Validador(inst, h.escenario).evaluar(h, detalle=True)
    with c2:
        st.markdown(
            f"{ui.chip(r.factible)} &nbsp; <span class='et-nota'>{r.total_duras} violaciones duras · penalización blanda {r.penalizacion:,.0f} · "
            f"{r.metricas['horas_muertas_total']} horas muertas · {r.metricas['huecos_docente_total']} huecos docentes</span>",
            unsafe_allow_html=True,
        )

    vista = st.segmented_control("Vista", ["sabana", "grupo", "docente", "aula"], format_func=lambda v: {"sabana": "Sábana general", **vistas.VISTAS}[v], default="grupo", key="vista") or "grupo"
    if vista == "sabana":
        tabs = st.tabs([d.nombre for d in inst.dias])
        for d, tab in enumerate(tabs):
            with tab:
                st.html(ui.sabana(inst, h, d))
    else:
        ents = vistas.entidades(inst, h, vista)
        ent = st.selectbox(vistas.VISTAS[vista], ents, format_func=lambda e: vistas.nombre_entidad(inst, vista, e), key=f"ent_{vista}")
        st.html(ui.rejilla(inst, h, vista, ent))

    preliminar = any(inst.docentes[s.docente].virtual for s in h.sesiones if s.docente in inst.docentes) or any(a.capacidad is None for a in inst.aulas.values()) or any(g.alumnos is None for g in inst.grupos.values())
    if not r.factible or preliminar or h.meta.get("experimental"):
        st.warning("Horario experimental o preliminar: no aprobado para uso institucional.")
    st.divider()
    d1, d2, d3, _ = st.columns([1, 1, 1, 2])
    base = ("PRELIMINAR_" if not r.factible or preliminar or h.meta.get("experimental") else "") + hid.replace(" · ", "_").replace(":", "").replace(" ", "_")
    if any(not 0 <= s.franja < inst.n_franjas for s in h.sesiones):
        st.error("El horario contiene franjas inválidas: consulta el reporte de validación. Exportación de horario desactivada.")
        mostrar_reporte(r)
        return
    d1.download_button("Excel", _excel(inst, h, hid), f"horario_{base}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table_view:", use_container_width=True)
    d2.download_button("PDF", _pdf(inst, h, hid), f"horario_{base}.pdf", "application/pdf", icon=":material/picture_as_pdf:", use_container_width=True)
    d3.download_button("JSON", json.dumps(formato.horario_a_dict(inst, h), ensure_ascii=False, indent=2), f"horario_{base}.json", "application/json", icon=":material/data_object:", use_container_width=True)

    st.subheader("Validación")
    mostrar_reporte(r)


def _alto(n: int) -> int:
    return (n + 1) * 35 + 3


def mostrar_reporte(r) -> None:
    c1, c2 = st.columns([1, 1.35])
    with c1:
        st.markdown("**Restricciones duras**")
        st.dataframe(
            pd.DataFrame([{"Restricción": DURAS[k], "Violaciones": v} for k, v in r.duras.items()]),
            hide_index=True,
            use_container_width=True,
            height=_alto(len(r.duras)),
            column_config={"Violaciones": st.column_config.NumberColumn(width="small")},
        )
    with c2:
        st.markdown("**Criterios blandos**")
        st.dataframe(
            pd.DataFrame([{"Criterio": k.replace("_", " ").capitalize(), "Valor": round(v, 1), "Peso": r.pesos.get(k, 0), "Penalización": round(v * r.pesos.get(k, 0), 1)} for k, v in r.blandas.items()]),
            hide_index=True,
            use_container_width=True,
            height=_alto(len(r.blandas)),
            column_config={
                "Valor": st.column_config.NumberColumn(width="small"),
                "Peso": st.column_config.NumberColumn(width="small"),
                "Penalización": st.column_config.NumberColumn(width="small"),
            },
        )
        with st.popover("¿Qué mide cada criterio?", icon=":material/help:"):
            for k, v in CRIT.items():
                st.markdown(f"**{k.replace('_', ' ').capitalize()}** — {v}")
    if r.detalles:
        with st.expander(f"Detalle de violaciones duras ({len(r.detalles)})", icon=":material/error:"):
            st.dataframe(pd.DataFrame(r.detalles)[["descripcion", "detalle", "cantidad"]], hide_index=True, use_container_width=True)
    if r.metricas.get("carga_por_docente"):
        with st.expander("Carga y huecos por docente · horas muertas por grupo", icon=":material/bar_chart:"):
            a, b = st.columns(2)
            a.bar_chart(pd.Series(r.metricas["carga_por_docente"], name="Horas"), horizontal=True, height=420)
            b.bar_chart(pd.Series(r.metricas["horas_muertas_por_grupo"], name="Horas muertas"), horizontal=True, height=420)


def pagina_comparar() -> None:
    encabezado("Paso 4", "Comparar métodos", "Mismas instancias, mismo validador y mismo límite de tiempo. Primero cuenta que no haya violaciones duras; entre los válidos gana la menor penalización blanda.")
    inst = requiere_instancia()
    if inst is None:
        return
    with st.container(border=True):
        c1, c2 = st.columns(2)
        metodos = c1.pills("Métodos", list(METODOS), format_func=METODOS.get, selection_mode="multi", default=list(METODOS)) or []
        escenario = c2.segmented_control("Escenario", list(ESC), format_func=lambda k: f"{k} · {ESC[k]}", default="C", key="cmp_esc") or "C"
        c3, c4, c5, c7, c6 = st.columns([2, 1, 1, 1, 1], vertical_alignment="bottom")
        tiempo = c3.slider("Tiempo por corrida (s)", 5, 180, 30, step=5)
        corridas_ag = c4.number_input("Corridas AG", 1, 30, 10)
        corridas_bl = c5.number_input("Corridas BL", 1, 30, 3)
        corridas_cp = c7.number_input("Corridas CP-SAT", 1, 30, 1)
        total = tiempo * (corridas_cp * ("cpsat" in metodos) + corridas_ag * ("ag" in metodos) + corridas_bl * ("bl" in metodos))
        ir = c6.button("Comparar", type="primary", icon=":material/compare_arrows:", use_container_width=True, disabled=not metodos)
        st.caption(f"Duración estimada: {total // 60:.0f} min {total % 60:.0f} s")
    if ir:
        from easytimes.experiments.comparar import comparar

        barra = st.progress(0.0)
        res = comparar(inst, metodos, escenario, float(tiempo), {"ag": int(corridas_ag), "bl": int(corridas_bl), "cpsat": int(corridas_cp)}, progreso=lambda f, m: barra.progress(f, text=m))
        barra.empty()
        ss.comparacion = (escenario, res)
        ss.cmp_presupuesto = tiempo
        for h in res.mejores.values():
            guardar_horario(h)
    if ss.comparacion:
        from easytimes.experiments.comparar import resumen

        escenario, res = ss.comparacion
        filas = list(res.filas)
        if st.checkbox("Incluir horarios externos de referencia", key="cmp_externos"):
            from easytimes.experiments.comparar import fila
            externos = {k:h for k,h in ss.horarios.items() if h.metodo.startswith("Importado")}
            for k in st.multiselect("Referencias manuales (misma instancia)", list(externos)):
                h = externos[k].copia(); h.escenario = escenario
                filas.append(fila(inst,h,Validador(inst,escenario),1))
            st.caption("El tiempo del horario manual importado no está medido; no se debe comparar como tiempo de generación.")
        if st.checkbox("Incluir resultados experimentales LLM de esta sesión", key="cmp_llm"):
            from easytimes.llm.experimentos import firma_instancia
            firma = firma_instancia(inst)
            candidatos = [f for f in ss.get('llm_filas',[]) if f.get('Escenario')==escenario and f.get('Presupuesto')==ss.get('cmp_presupuesto') and f.get('Firma instancia')==firma]
            filas.extend(candidatos)
            st.caption(f'{len(candidatos)} experimentos con la misma instancia, escenario y presupuesto; incluye fallos registrados como horarios vacíos.')
        tabla = pd.DataFrame(resumen(filas))
        tabla.insert(0, "Posición", range(1, len(tabla) + 1))
        st.subheader("Tabla de posiciones")
        st.dataframe(tabla, hide_index=True, use_container_width=True)
        df = pd.DataFrame(filas)
        a, b = st.columns(2)
        with a:
            st.markdown("**Penalización blanda por corrida**")
            st.scatter_chart(df, x="Corrida", y="Penalización blanda", color="Método", height=300)
        with b:
            st.markdown("**Tiempo de cómputo promedio (s)**")
            import altair as alt
            st.altair_chart(alt.Chart(tabla).mark_bar().encode(x="Método:N",y=alt.Y("Tiempo (prom. s):Q",scale=alt.Scale(zero=True))), use_container_width=True)
        conv = []
        for m, h in res.mejores.items():
            for t, c in h.meta.get("historia", []):
                conv.append({"Método": h.metodo, "Segundo": t, "Costo": c})
        if conv:
            st.markdown("**Convergencia de la mejor corrida** (costo interno de cada método)")
            st.caption("Los costos internos no son comparables entre métodos.")
            for metodo, datos in pd.DataFrame(conv).groupby("Método"):
                st.caption(metodo)
                st.line_chart(datos, x="Segundo", y="Costo", height=180)
        with st.expander("Todas las corridas", icon=":material/table:"):
            st.dataframe(df, hide_index=True, use_container_width=True)
        st.download_button("Descargar resultados (CSV)", df.to_csv(index=False).encode("utf-8"), "comparacion.csv", "text/csv", icon=":material/download:")
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            tabla.to_excel(w, sheet_name="Resumen", index=False)
            df.to_excel(w, sheet_name="Corridas", index=False)
        st.download_button("Descargar resultados (Excel)", buf.getvalue(), "comparacion.xlsx")
        st.caption("Los mejores horarios de cada método se agregaron a la sección Horarios.")


def pagina_reprogramar() -> None:
    encabezado("Escenario I4", "Reprogramar", "Ante un cambio de último momento, el modelo fija lo que no se toca y mueve lo menos posible.")
    inst = requiere_instancia()
    if inst is None:
        return
    factibles = {k: h for k, h in ss.horarios.items() if Validador(inst, h.escenario).evaluar(h).factible}
    if not factibles:
        st.info("Necesitas un horario factible como base. Genera uno en **Generar**.", icon=":material/info:")
        return
    from easytimes.reprogramar import con_indisponibilidad, reprogramar
    from easytimes.validator.validador import sesiones_movidas

    with st.container(border=True):
        c1, c2 = st.columns(2)
        hid = c1.selectbox("Horario base", list(factibles), index=len(factibles) - 1)
        base = factibles[hid]
        usados = sorted({s.docente for s in base.sesiones if not inst.docentes[s.docente].virtual})
        docente = c2.selectbox("Docente", usados)
        c3, c4 = st.columns(2)
        dias = c3.pills("Ya no puede los días", list(range(inst.n_dias)), format_func=lambda d: inst.dias[d].nombre, selection_mode="multi", default=[2])
        rango = c4.select_slider("Bloques afectados", options=list(range(inst.n_bloques)), value=(0, inst.n_bloques - 1), format_func=lambda b: inst.bloques[b].etiqueta)
        c5, c6, c7 = st.columns([1, 2, 1], vertical_alignment="bottom")
        fijar = c5.toggle("Fijar cursos no afectados", True)
        tiempo = c6.slider("Límite de tiempo (s)", 5, 180, 30, step=5, key="rep_t")
        afectadas = sum(1 for s in base.sesiones if s.docente == docente and s.franja // inst.n_bloques in (dias or []) and rango[0] <= s.franja % inst.n_bloques <= rango[1])
        ir = c7.button("Reprogramar", type="primary", icon=":material/edit_calendar:", use_container_width=True, disabled=not dias)
        st.caption(f"Sesiones de {docente} afectadas por el cambio: **{afectadas}**")
    if ir:
        nueva = con_indisponibilidad(inst, docente, list(dias), list(range(rango[0], rango[1] + 1)), f"{docente} ya no puede {', '.join(inst.dias[d].nombre for d in dias)}")
        with st.spinner("Reprogramando con CP-SAT…"):
            h = reprogramar(nueva, base, base.escenario, float(tiempo), fijar)
        if not h.sesiones:
            st.error(f"No se encontró horario ({h.meta.get('estado')}).")
            return
        if not Validador(nueva, base.escenario).evaluar(h).factible:
            st.error("El horario no superó el validador.")
            return
        ss.comparacion = None
        ss.pop("llm_filas", None)
        ss.inst = nueva  # la restricción nueva queda activa
        guardar_horario(h)
        r_base = Validador(nueva, base.escenario).evaluar(base)
        r = Validador(nueva, base.escenario).evaluar(h)
        m = st.columns(4)
        m[0].metric("Sesiones movidas", sesiones_movidas(base, h))
        m[1].metric("Violaciones duras", r.total_duras, delta=r.total_duras - r_base.total_duras, delta_color="inverse")
        m[2].metric("Penalización blanda", f"{r.penalizacion:,.0f}", delta=f"{r.penalizacion - r_base.penalizacion:+,.0f}", delta_color="inverse")
        m[3].metric("Cursos fijados", h.meta.get("cursos_fijados", 0), help="Cursos cuyo horario base no se tocó por restricción dura")
        st.caption(f"Modo: {h.meta.get('modo', '')} · estado CP-SAT {h.meta.get('estado', '')}")
        antes = {(s.curso, s.franja) for s in base.sesiones}
        despues = {(s.curso, s.franja) for s in h.sesiones}
        cambios = []
        for cid in sorted({c for c, _ in antes ^ despues}):
            c = inst.cursos[cid]
            quitadas = sorted(t for cc, t in antes - despues if cc == cid)
            nuevas = sorted(t for cc, t in despues - antes if cc == cid)
            cambios.append({"Grupo": inst.grupos[c.grupo].nombre, "Materia": c.materia, "Antes": ", ".join(inst.etiqueta_franja(t) for t in quitadas), "Ahora": ", ".join(inst.etiqueta_franja(t) for t in nuevas)})
        st.subheader("Cambios")
        st.dataframe(pd.DataFrame(cambios), hide_index=True, use_container_width=True)
        st.caption("La restricción nueva quedó activa en la instancia y el horario reprogramado se agregó a Horarios.")


def pagina_validar() -> None:
    encabezado("Validador", "Validar un horario externo", "Cualquier horario (manual de la coordinación, pedido directo a un LLM o de otro equipo) pasa por el mismo validador antes de reportarse.")
    inst = requiere_instancia()
    if inst is None:
        return
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    archivo = c1.file_uploader("Horario en JSON común o Excel con hoja 'Listado' (Grupo, Materia, Docente, Día, Bloque, Aula)", type=["json", "xlsx"])
    escenario = c2.segmented_control("Escenario", list(ESC), default="C", key="val_esc") or "C"
    if archivo is None:
        st.markdown('<div class="et-nota">Tip: descarga cualquier horario en Excel desde <b>Horarios</b>; su hoja <i>Listado</i> sirve de plantilla.</div>', unsafe_allow_html=True)
        return
    try:
        if archivo.name.endswith(".json"):
            h = formato.horario_desde_dict(inst, json.load(archivo))
        else:
            h = formato.horario_desde_excel(inst, archivo)
    except Exception as e:  # noqa: BLE001
        st.error(f"No se pudo leer el horario: {e}")
        return
    h.escenario = escenario
    r = Validador(inst, escenario).evaluar(h, detalle=True)
    st.markdown(f"{ui.chip(r.factible)} &nbsp; <span class='et-nota'>{len(h.sesiones)} sesiones leídas</span>", unsafe_allow_html=True)
    tarjeta_resultado(inst, h, escenario)
    mostrar_reporte(r)
    if st.button("Agregar a Horarios", icon=":material/add:"):
        h.metodo = f"Importado ({archivo.name})"
        guardar_horario(h)
        st.toast("Horario agregado", icon=":material/check_circle:")


def pagina_llm() -> None:
    encabezado("R5 · R6", "Asistente LLM", "Preferencias, explicaciones y experimentos locales con Ollama.")
    inst = requiere_instancia()
    if inst is not None:
        from llm_ui import pagina
        pagina(inst, ss, guardar_horario)


PAGINAS = {
    "datos": st.Page(pagina_datos, title="Datos", icon=":material/database:", url_path="datos", default=True),
    "generar": st.Page(pagina_generar, title="Generar", icon=":material/bolt:", url_path="generar"),
    "horarios": st.Page(pagina_horarios, title="Horarios", icon=":material/calendar_month:", url_path="horarios"),
    "comparar": st.Page(pagina_comparar, title="Comparar", icon=":material/leaderboard:", url_path="comparar"),
    "reprogramar": st.Page(pagina_reprogramar, title="Reprogramar", icon=":material/edit_calendar:", url_path="reprogramar"),
    "validar": st.Page(pagina_validar, title="Validar", icon=":material/fact_check:", url_path="validar"),
    "llm": st.Page(pagina_llm, title="Asistente LLM", icon=":material/smart_toy:", url_path="llm"),
}

st.logo(str(RAIZ / "app" / "logo.svg"), size="large")

nav = st.navigation(
    {
        "Flujo": [PAGINAS["datos"], PAGINAS["generar"], PAGINAS["horarios"]],
        "Análisis": [PAGINAS["comparar"], PAGINAS["reprogramar"], PAGINAS["validar"]],
        "Lenguaje natural": [PAGINAS["llm"]],
    }
)
with st.sidebar:
    st.caption("Horarios ITIID · Fundamentos de IA")
    if ss.inst is not None:
        st.caption(f":material/description: {ss.fuente} · {len(ss.horarios)} horario(s) en sesión")
nav.run()
