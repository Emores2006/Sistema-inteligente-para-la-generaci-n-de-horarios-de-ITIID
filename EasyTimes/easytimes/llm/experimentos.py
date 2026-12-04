import copy
import hashlib
import json
from easytimes.io.formato import instancia_a_dict
import time
from collections import Counter
from easytimes.domain import Horario, Sesion
from easytimes.validator import Validador


def firma_instancia(inst):
    return hashlib.sha256(json.dumps(instancia_a_dict(inst),sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def explicar(cliente, inst, horario):
    r=Validador(inst,horario.escenario).evaluar(horario,detalle=True)
    # Las cifras y destinatarios específicos se muestran directamente en la interfaz.
    return cliente.chat('Explica en español qué significan las categorías recibidas y propone acciones generales. No menciones nombres, grupos, cifras ni franjas: la interfaz muestra los datos exactos. No inventes conflictos ni declares factibilidad.', {'factible':r.factible,'tipos_conflicto':[k for k,v in r.duras.items() if v], 'criterios':['huecos docentes','horas muertas de grupos','preferencias']},False)


def subinstancia(inst, grupos):
    nueva=copy.deepcopy(inst)
    nueva.grupos={k:v for k,v in nueva.grupos.items() if k in grupos}
    nueva.cursos={k:v for k,v in nueva.cursos.items() if v.grupo in grupos}
    # Las ocupaciones externas siguen bloqueando docentes y aulas; el validador
    # necesita grupos existentes para sus eventos, por lo que se mantienen como contexto.
    nueva.grupos.update({k:copy.deepcopy(v) for k,v in inst.grupos.items() if any(e.grupo==k for e in inst.eventos_fijos)})
    nueva.nombre=inst.nombre+' · muestra '+','.join(grupos)
    return nueva


def directo(cliente, inst, escenario='C', tiempo=180, corregir=False):
    inicio=time.monotonic(); val=Validador(inst,escenario)
    cursos=list(inst.cursos.values()); docentes=sorted({d for c in cursos for d in c.docentes}); aulas=list(inst.aulas)
    # Identificadores compactos, sin asignar sesiones por el programa.
    datos={'cursos':[[i,c.grupo,c.horas,[docentes.index(d) for d in c.docentes],[aulas.index(a) for a in inst.aulas_validas(c)]] for i,c in enumerate(cursos)],'disponibilidad':{i:sorted(inst.disponibles_docente(d)) for i,d in enumerate(docentes)},'bloqueos_grupo':{g:sorted(inst.bloqueadas_grupo(g)) for g in inst.grupos},'bloqueos_aula':{i:sorted(inst.bloqueadas_aula(a)) for i,a in enumerate(aulas)},'n_bloques':inst.n_bloques,'n_franjas':inst.n_franjas,'parametros':inst.parametros,'escenario':escenario,'pesos':val.pesos,'preferencias':[[docentes.index(p.docente),p.tipo,sorted(p.franjas),p.peso] for p in inst.preferencias if p.docente in docentes]}
    esquema={'type':'object','required':['sesiones'],'properties':{'sesiones':{'type':'array','items':{'type':'object','required':['curso','docente','franja','aula'],'properties':{k:{'type':'integer'} for k in ('curso','docente','franja','aula')}}}}}
    sistema='Genera un horario experimental JSON. Cada curso de entrada es [id,grupo,horas,docentes permitidos,aulas permitidas]. Cada sesión es un objeto con curso, docente, franja, aula (todos enteros según los índices de entrada). Una sesión por hora requerida. Respeta disponibilidad, bloqueos, preferencias, máximo diario y evita choques. Un solo docente por curso. Minimiza huecos. No expliques, devuelve únicamente el objeto sesiones. No inventes índices.'
    registros=[]; candidatos=[]; metodo='LLM corregido' if corregir else 'LLM directo'
    def idx(xs,x): return xs[x] if type(x) is int and 0<=x<len(xs) else str(x) if isinstance(x,str) else '?'
    def intento(payload,limite):
        reg={'intento':len(registros)+1}; registros.append(reg)
        try:
            if limite<=0: raise TimeoutError('Presupuesto agotado')
            r=cliente.chat(sistema,payload,estructurado=esquema,timeout=limite)
            reg['respuesta']=r
            if not isinstance(r,dict) or not isinstance(r.get('sesiones'),list): raise ValueError('Respuesta sin sesiones')
            sesiones=[]
            for s in r['sesiones']:
                if not isinstance(s,dict): s={}
                sesiones.append(Sesion(idx([c.id for c in cursos],s.get('curso')),idx(docentes,s.get('docente')),s.get('franja') if type(s.get('franja')) is int else -1,idx(aulas,s.get('aula'))))
            h=Horario(sesiones,metodo,escenario)
            reporte=val.evaluar(h,detalle=True); candidatos.append(h); reg.update(estado='evaluado',sesiones=len(sesiones),duras=reporte.total_duras,penalizacion=reporte.penalizacion)
            return h
        except (ValueError,RuntimeError,TimeoutError,KeyError,TypeError) as e:
            reg.update(estado='fallo de respuesta',error=str(e)); return None
        finally: reg['ollama']=copy.deepcopy(getattr(cliente,'ultimo',{}))
    h=intento(datos,tiempo*(0.6 if corregir else 1))
    if corregir and (h is None or not val.evaluar(h).factible):
        feedback={'datos':datos,'error':registros[-1].get('error'),'respuesta_previa':registros[-1].get('respuesta'),'violaciones':val.evaluar(h,detalle=True).detalles[:30] if h is not None else []}
        intento(feedback,tiempo-(time.monotonic()-inicio))
    h=min(candidatos,key=lambda x:(val.evaluar(x).total_duras,val.evaluar(x).penalizacion)) if candidatos else Horario([],metodo,escenario)
    h.segundos=time.monotonic()-inicio
    cuenta=Counter(s.curso for s in h.sesiones if s.curso in inst.cursos and s.docente in inst.docentes and 0<=s.franja<inst.n_franjas)
    h.meta.update(instancia_firma=firma_instancia(inst),experimental=True,intentos=registros,fallo_respuesta=not candidatos,esperadas=sum(c.horas for c in cursos),cubiertas=sum(min(c.horas,cuenta[c.id]) for c in cursos),presupuesto=tiempo,modelo=getattr(cliente,'modelo',''),contexto=getattr(cliente,'contexto',None))
    return h
