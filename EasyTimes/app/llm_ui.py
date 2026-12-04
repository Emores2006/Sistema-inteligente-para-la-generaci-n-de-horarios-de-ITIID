import json
import pandas as pd
import io
import streamlit as st
from easytimes.llm.cliente import Ollama
from easytimes.llm.preferencias import extraer, validar, aplicar, metricas
from easytimes.llm.experimentos import explicar, directo, subinstancia
from easytimes.io.formato import instancia_a_dict
from easytimes.experiments.comparar import fila
from easytimes.validator import Validador

def pagina(inst, ss, guardar):
    st.caption('Procesamiento local. Las propuestas requieren revisión humana; el LLM no aprueba horarios.')
    modelo=st.text_input('Modelo Ollama','llama3.1:8b')
    contexto=st.selectbox('Contexto',[4096,8192,16384])
    tiempo=st.number_input('Tiempo máximo (s)',5,600,180)
    cliente=Ollama(modelo,contexto,tiempo)
    if st.button('Comprobar conexión'):
        try: st.success('Modelos: '+', '.join(cliente.modelos()))
        except Exception as e: st.error(str(e))
    a,b,c,d=st.tabs(['R5 · Preferencias','R6 · Explicaciones','P1 · LLM directo','P2 · Evaluación'])
    with a:
        docentes=[k for k,v in inst.docentes.items() if not v.virtual]
        if not docentes: st.warning('No hay docentes reales'); return
        docente=st.selectbox('Docente',docentes)
        texto=st.text_area('Preferencia o cambio de disponibilidad',placeholder='No puedo los miércoles')
        if st.button('Interpretar'):
            ss.pop('llm_borrador',None); ss.pop('llm_json',None)
            try:
                with st.spinner('Interpretando…'): r=extraer(cliente,inst,docente,texto,hibrido=True)
                ss.llm_fuente=r.pop('_fuente','Ollama'); ss.llm_diagnostico=r.pop('_diagnostico_llm','')
                ss.llm_borrador=(docente,texto); ss.llm_json=json.dumps(r,ensure_ascii=False,indent=2)
            except Exception as e: st.error(str(e))
        with st.expander('Captura manual de respaldo'):
            tipo_manual=st.selectbox('Tipo de restricción',['no_disponible','evitar','preferir'],key='manual_tipo')
            dias_manual=st.multiselect('Días',[d.id for d in inst.dias],format_func=lambda k:next(d.nombre for d in inst.dias if d.id==k),key='manual_dias')
            bloques_manual=st.multiselect('Bloques (vacío = día completo)',[b.id for b in inst.bloques],key='manual_bloques')
            if st.button('Preparar propuesta manual'):
                try:
                    r={'preferencias':[{'docente':docente,'tipo':tipo_manual,'dias':dias_manual,'bloques':bloques_manual,'peso':1}]}
                    validar(inst,docente,r,texto)
                    ss.llm_fuente='Captura manual'; ss.llm_diagnostico=''
                    ss.llm_borrador=(docente,texto or 'Captura manual'); ss.llm_json=json.dumps(r,ensure_ascii=False,indent=2)
                except Exception as e: st.error(str(e))
        if ss.get('llm_borrador'):
            doc,origen=ss.llm_borrador
            st.caption(f'Propuesta para {doc}: {origen}')
            st.caption('Fuente: '+ss.get('llm_fuente','No registrada'))
            if ss.get('llm_diagnostico'): st.warning('Ollama: '+ss.llm_diagnostico+' Se usaron reglas locales; revisa antes de aprobar.')
            edit=st.text_area('Revisar y editar JSON',key='llm_json',height=250)
            if st.button('Aprobar y aplicar a la instancia'):
                try:
                    ps=validar(inst,doc,json.loads(edit),origen)
                    if not ps: raise ValueError('No hay restricciones que aplicar')
                    ss.inst=aplicar(inst,ps); ss.comparacion=None; ss.pop('llm_filas',None)
                    ss.pop('llm_borrador',None)
                    st.success('Aplicado. Los horarios anteriores deben revalidarse.')
                except Exception as e: st.error(str(e))
        st.dataframe([{'docente':p.docente,'tipo':p.tipo,'franjas':', '.join(inst.etiqueta_franja(t) for t in sorted(p.franjas)),'peso':p.peso} for p in ss.inst.preferencias])
        st.download_button('Descargar instancia con preferencias',json.dumps(instancia_a_dict(ss.inst),ensure_ascii=False,indent=2),'instancia_preferencias.json','application/json')
    with b:
        if ss.horarios:
            h=ss.horarios[st.selectbox('Horario a explicar',list(ss.horarios),key='llm_h')]
            r=Validador(inst,h.escenario).evaluar(h,detalle=True)
            st.json(r.resumen()); st.dataframe(r.detalles)
            st.write('Grupos con horas muertas (datos del validador):', {k:v for k,v in r.metricas.get('horas_muertas_por_grupo',{}).items() if v>0})
            st.write('Docentes con huecos (datos del validador):', {k:v for k,v in r.metricas.get('huecos_por_docente',{}).items() if v>0})
            if st.button('Explicar conflictos'):
                try:
                    with st.spinner('Consultando Ollama…'): st.write(explicar(cliente,inst,h))
                except Exception as e: st.error(str(e))
        else: st.info('Genera o importa un horario primero.')
        st.caption('Para reprogramar, aplica una indisponibilidad en R5 y selecciona el horario anterior.')
        if ss.horarios and st.button('Reprogramar horario seleccionado con preferencias activas'):
            try:
                from easytimes.reprogramar import reprogramar
                with st.spinner('Optimizando cambios con CP-SAT…'): nuevo=reprogramar(ss.inst,h,h.escenario,tiempo)
                reporte=Validador(ss.inst,h.escenario).evaluar(nuevo)
                if not reporte.factible: st.error('No se encontró solución válida dentro del límite.')
                else: guardar(nuevo); st.success(f"Horario reprogramado; sesiones movidas: {nuevo.meta.get('sesiones_movidas')}")
            except Exception as e: st.error(str(e))
    with c:
        st.warning('Solo experimental. Una instancia grande puede exceder el contexto del modelo.')
        esc=st.selectbox('Escenario',['A','B','C'],index=2,key='llm_esc')
        grupos=st.multiselect('Grupos del experimento (vacío = todos)',list(inst.grupos),format_func=lambda g:inst.grupos[g].nombre)
        muestra=subinstancia(inst,grupos) if grupos and set(grupos)!=set(inst.grupos) else inst
        st.caption(f'Sesiones requeridas: {sum(c.horas for c in muestra.cursos.values())}')
        corregir=st.checkbox('Intentar corrección con el validador')
        if st.button('Ejecutar experimento'):
            try:
                with st.spinner('Generando propuesta experimental…'): h=directo(cliente,muestra,esc,tiempo,corregir)
                f=fila(muestra,h,Validador(muestra,esc),len(ss.get('llm_filas',[]))+1)
                f.update({'Instancia':muestra.nombre,'Sesiones esperadas':h.meta['esperadas'],'Sesiones cubiertas':h.meta['cubiertas'],'Fallo de respuesta':h.meta['fallo_respuesta'],'Modelo':modelo,'Contexto':contexto,'Presupuesto':tiempo,'Escenario':esc,'Firma instancia':h.meta['instancia_firma']})
                ss.setdefault('llm_filas',[]).append(f)
                ss.setdefault('llm_registros',[]).append({'resultado':f,'intentos':h.meta['intentos']})
                if muestra is inst and not h.meta['fallo_respuesta'] and all(0<=x.franja<inst.n_franjas for x in h.sesiones): guardar(h)
                if h.meta['fallo_respuesta']: st.warning('No se obtuvo un horario interpretable. Se registró el fallo y la cobertura cero; no se inventaron sesiones.')
                else: st.success('Experimento registrado y evaluado.')
            except Exception as e: st.error(str(e))
        if ss.get('llm_filas'):
            st.dataframe(ss.llm_filas)
            st.download_button('Resultados LLM',json.dumps(ss.get('llm_registros',[]),ensure_ascii=False,indent=2),'llm_resultados.json')
            with st.expander('Respuestas originales y diagnóstico'): st.json(ss.get('llm_registros',[]))
    with d:
        st.caption('Compara anotaciones humanas y extracción por docente, tipo y franja. No incluye el peso.')
        esperado=st.text_area('JSON esperado',key='llm_esperado',height=160)
        obtenido=st.text_area('JSON obtenido',key='llm_obtenido',height=160)
        if st.button('Calcular métricas'):
            try:
                filas=metricas(validar(inst,docente,json.loads(esperado)),validar(inst,docente,json.loads(obtenido)))
                st.dataframe(filas)
            except Exception as e: st.error(str(e))

        st.divider()
        st.subheader('Evaluación automática por casos')
        st.caption('Anota cada caso antes de ejecutar. Los ejemplos son de prueba, no preferencias reales. Se mide por franja y se conserva el origen.')
        ejemplo=[{'docente':docente,'texto':t,'esperado':{'preferencias':[{'docente':docente,'tipo':tipo,'dias':ds,'bloques':[],'peso':1}]}} for t,tipo,ds in [('No puedo los miércoles.','no_disponible',['MI']),('Prefiero no dar clases los viernes.','evitar',['VI']),('Prefiero impartir clases los lunes.','preferir',['LU']),('No puedo los martes ni los jueves.','no_disponible',['MA','JU'])]]
        lote=st.text_area('Casos JSON (lista)',json.dumps(ejemplo,ensure_ascii=False,indent=2),height=220)
        if st.button('Evaluar lote'):
            try:
                casos=json.loads(lote); filas=[]
                if not isinstance(casos,list) or not casos: raise ValueError('Lista de casos requerida')
                for i,caso in enumerate(casos,1):
                    doc=caso['docente']; texto=caso['texto']; gold=validar(inst,doc,caso['esperado'])
                    for modo in ('Ollama','Híbrido'):
                        error=''; fuente=modo
                        try:
                            r=extraer(cliente,inst,doc,texto,hibrido=modo=='Híbrido'); fuente=r.get('_fuente',modo); pred=validar(inst,doc,r)
                        except (ValueError,RuntimeError) as e: pred=[]; error=str(e)
                        for m in metricas(gold,pred): filas.append(dict(m,caso=i,modo=modo,fuente=fuente,error=error,modelo=modelo,contexto=contexto))
                ss.llm_eval=filas
            except Exception as e: st.error(str(e))
        if ss.get('llm_eval'):
            df=pd.DataFrame(ss.llm_eval); st.dataframe(df)
            globales=df[df.tipo=='global'].groupby('modo')[['TP','FP','FN']].sum()
            globales['precision']=globales.TP/(globales.TP+globales.FP).replace(0,float('nan'))
            globales['recall']=globales.TP/(globales.TP+globales.FN).replace(0,float('nan'))
            globales['F1']=2*globales.TP/(2*globales.TP+globales.FP+globales.FN).replace(0,float('nan'))
            por_tipo=df.groupby(['modo','tipo'])[['TP','FP','FN']].sum()
            por_tipo['precision']=por_tipo.TP/(por_tipo.TP+por_tipo.FP).replace(0,float('nan'))
            por_tipo['recall']=por_tipo.TP/(por_tipo.TP+por_tipo.FN).replace(0,float('nan'))
            por_tipo['F1']=2*por_tipo.TP/(2*por_tipo.TP+por_tipo.FP+por_tipo.FN).replace(0,float('nan'))
            st.caption('Valores vacíos: métrica no definida por falta de ejemplos o predicciones.')
            st.dataframe(por_tipo)
            st.dataframe(globales); st.bar_chart(globales[['precision','recall','F1']])
            buf=io.BytesIO()
            with pd.ExcelWriter(buf,engine='openpyxl') as w:
                df.to_excel(w,sheet_name='Casos',index=False); globales.to_excel(w,sheet_name='Resumen'); por_tipo.to_excel(w,sheet_name='Por tipo')
            st.download_button('Descargar evaluación Excel',buf.getvalue(),'evaluacion.xlsx')
