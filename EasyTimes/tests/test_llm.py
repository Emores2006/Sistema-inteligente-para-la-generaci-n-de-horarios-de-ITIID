import pytest
from easytimes.io.carga import cargar_instancia
from easytimes.llm.preferencias import validar, aplicar, metricas, extraer
from easytimes.llm.experimentos import directo
from easytimes.validator import Validador
from easytimes.experiments.comparar import resumen

@pytest.fixture
def inst(): return cargar_instancia()

def test_preferencias(inst):
    d=next(k for k,v in inst.docentes.items() if not v.virtual)
    r={'preferencias':[{'docente':d,'tipo':'no_disponible','dias':['MI'],'bloques':[],'peso':1}]}
    ps=validar(inst,d,r)
    nueva=aplicar(inst,ps)
    assert len(ps[0].franjas)==inst.n_bloques
    assert not nueva.disponibles_docente(d)&ps[0].franjas
    assert metricas(ps,ps)[0]['F1']==1
    assert metricas(ps,[])[0]['FN']==inst.n_bloques
    r['preferencias'][0]['bloques']=[999]
    with pytest.raises(ValueError): validar(inst,d,r)

def test_experimental(inst):
    class Fake:
        def chat(self,*a,**k): return {'sesiones':[{'curso':'inventado','docente':'inventado','franja':-1,'aula':'?'}]}
    h=directo(Fake(),inst,tiempo=2)
    assert not Validador(inst).evaluar(h).factible
    assert h.meta['experimental']

def test_fijos(inst):
    for e in inst.eventos_fijos:
        if e.docente in inst.docentes: assert e.franja not in inst.disponibles_docente(e.docente)

def test_ranking():
    def f(m,v,p): return {'Método':m,'Factible':v==0,'Violaciones duras':v,'Penalización blanda':p,'Horas muertas (grupos)':0,'Huecos (docentes)':0,'Tiempo (s)':1}
    r=resumen([f('A',0,20),f('A',1,1),f('B',0,30)])
    assert r[0]['Método']=='A' and r[0]['Penalización (mejor)']==20

@pytest.mark.parametrize('texto,tipo,dias',[('No puedo impartir clases los miércoles.','no_disponible',['Miércoles']),('Prefiero no dar clases los viernes.','evitar',['VI']),('Prefiero impartir clases los lunes.','preferir',['LU']),('No puedo los martes ni los jueves.','no_disponible',['MA','JU'])])
def test_extractor_esquema(inst,texto,tipo,dias):
    d=next(k for k,v in inst.docentes.items() if not v.virtual)
    class Fake:
        def chat(self,*a,**kw):
            assert kw['estructurado']['type']=='object'
            return {'preferencias':[{'tipo':tipo,'dias':dias,'bloques':[],'peso':1}],'aclaracion':''}
    r=extraer(Fake(),inst,d,texto)
    assert r['preferencias'][0]['docente']==d
    assert validar(inst,d,r)

def test_extractor_dias_equivocados(inst):
    d=next(k for k,v in inst.docentes.items() if not v.virtual)
    class Fake:
        def chat(self,*a,**kw): return {'preferencias':[{'tipo':'no_disponible','dias':['MA','MI'],'bloques':[],'peso':1}],'aclaracion':''}
    with pytest.raises(ValueError,match='días distintos'): extraer(Fake(),inst,d,'No puedo los martes ni los jueves.')

def test_extractor_ambiguo(inst):
    d=next(k for k,v in inst.docentes.items() if not v.virtual)
    class Fake:
        def chat(self,*a,**kw): return {'preferencias':[],'aclaracion':'¿Qué días prefieres?'}
    with pytest.raises(ValueError,match='aclarar'): extraer(Fake(),inst,d,'Quiero un horario más cómodo.')

@pytest.mark.parametrize('texto,tipo,dias',[
    ('No puedo impartir clases los miércoles.','no_disponible',['MI']),
    ('Prefiero no dar clases los viernes.','evitar',['VI']),
    ('Prefiero impartir clases los lunes.','preferir',['LU']),
    ('No puedo los martes ni los jueves.','no_disponible',['MA','JU'])])
def test_respaldo_aclaracion(inst,texto,tipo,dias):
    d=next(k for k,v in inst.docentes.items() if not v.virtual)
    class Fake:
        def chat(self,*a,**kw): return {'preferencias':[],'aclaracion':'¿Qué significa?'}
    r=extraer(Fake(),inst,d,texto,hibrido=True)
    assert r['_fuente']=='Reglas locales de respaldo'
    assert r['preferencias'][0]['tipo']==tipo
    assert r['preferencias'][0]['dias']==dias

@pytest.mark.parametrize('texto',['Quiero un horario más cómodo.','No puedo los martes después de las 10.','No puedo los martes excepto esta semana.'])
def test_respaldo_no_generaliza(inst,texto):
    from easytimes.llm.preferencias import propuesta_reglas
    d=next(k for k,v in inst.docentes.items() if not v.virtual)
    assert propuesta_reglas(inst,d,texto) is None
