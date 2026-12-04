# EasyTimes 2.0 — avance de integración

## Ejecutar en CachyOS
Desde la carpeta EasyTimes, con Ollama ya activo:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q tests
python -m streamlit run app/streamlit_app.py
```

Si una dependencia no ofrece distribución compatible con Python 3.14, utilizar un intérprete compatible instalado aparte; no sustituir el Python del sistema. No se requiere reinstalar Ollama. En Asistente LLM, comprobar conexión, seleccionar llama3.1:8b y contexto inicial 4096. La API está restringida a localhost. Los tiempos y contexto son configurables.

## Uso
1. Datos: cargar el Excel adaptado o una instancia JSON. `requirements/profesor_original.xlsx` conserva el archivo original recibido; no sustituye los datos adaptados.
2. Asistente LLM → R5: seleccionar docente real, introducir una preferencia inequívoca, revisar y editar JSON, aprobar. Descargar instancia JSON para persistir las preferencias; cargarla desde Datos en la siguiente sesión. No se escribe automáticamente en el archivo de restricciones.
3. Generar: ejecutar motores como antes. R6 explica el reporte de un horario existente; permite reprogramarlo con las preferencias ya aprobadas, mediante CP-SAT.
4. P1: ejecutar el LLM directo y luego con corrección, sobre la misma instancia y presupuesto. Puede fallar por longitud o tiempo, especialmente en la instancia completa: no equivale a un horario factible. Comparar desde la sección Comparar; seleccionar resultados del mismo escenario y presupuesto. Importar referencias manuales desde Validar; su tiempo no es comparable si no se midió.
5. P2: introducir JSON esperado anotado por humanos y JSON obtenido, con el mismo docente. Las métricas cuentan átomos únicos docente/tipo/franja; peso excluido. No son resultados de evaluación real hasta reunir anotaciones y correr el modelo.

## Cambios
- `easytimes/llm/cliente.py`: cliente REST local, configuración, errores, JSON.
- `easytimes/llm/preferencias.py`: extracción, validación, aprobación no destructiva y métricas.
- `easytimes/llm/experimentos.py`: explicación basada en reporte, generación experimental y corrección.
- `app/llm_ui.py`, `app/streamlit_app.py`: interfaz de IA, carga JSON, comparación de referencias, advertencias preliminares, revalidación y eliminación de caché de exportación obsoleta.
- `domain.py`: descuenta ocupaciones fijas docentes. El validador utiliza este método; su archivo permanece idéntico. Confirmar esta interpretación con docente antes de usar en competencia.
- `solvers/cpsat.py`: unión de franjas preferidas y peso máximo, consistente con validador; fijación de aulas de cursos no afectados.
- `reprogramar.py`: reparte presupuesto entre intentos (60% inicial), mide tiempo total; el tiempo de construcción y la granularidad del solver pueden producir sobrepasos.
- `experiments/comparar.py`: orden por mejor resultado factible, no por promedio de violaciones; penalización mejor solo para factibles.
- `io/exportar.py`, `io/vistas.py`: advertencias en exportaciones y manejo de franjas inválidas en listado.
- `tests/test_llm.py`: pruebas con cliente simulado; no equivalen a ejecutar Llama.

## Verificación
En el entorno de revisión (Python 3.13), compilación correcta; 13 pruebas aprobadas y 2 excluidas (CP-SAT y reprogramación, falta OR-Tools). Streamlit y Ollama no disponibles aquí. Prueba breve escenario C, semilla 0, límite 2 s: BL 300 sesiones, 0 duras, penalización 2677; AG 300 sesiones, 0 duras, penalización 2793. Ambas exportaciones funcionaron. Una corrida no constituye evidencia comparativa definitiva.

## Pendientes y límites
- Confirmar kit oficial y tratamiento de eventos fijos con el profesor; no se ha alterado el archivo del validador ni el esquema JSON.
- Pruebas reales en CachyOS de CP-SAT, reprogramación, interfaz y Ollama. La generación LLM completa puede exceder contexto; no se garantiza producción de JSON completo. El timeout de red no garantiza cancelación del cálculo en el servidor.
- Preparar I1 ITC-2007, I2 histórico, verificar I3 y completar I4; convertir horario manual original al formato Listado y verificar su periodo. No se fabricaron resultados.
- Completar catálogo de aulas, capacidades, número de alumnos, ocupaciones externas y docentes pendientes. El horario con datos incompletos es preliminar.
- Anotaciones reales, evaluación por conjunto, comparación con LLM por API si el docente lo exige, 10 corridas AG y resultados finales, evaluación de explicaciones, informes y presentación. La información del profesor no se anonimizó automáticamente; no compartirla sin autorización. La IA es local; la eventual evaluación externa requiere datos anonimizados.
