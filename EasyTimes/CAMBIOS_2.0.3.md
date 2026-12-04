# EasyTimes 2.0.3

Actualización acumulada de 2.0.2. No se modificaron los motores CP-SAT, AG, BL, reprogramación, el validador ni el formato JSON común.

- R5: más ejemplos en el prompt, conserva respaldo explícito y aprobación humana. La mejora de precisión del modelo real aún no se ha medido.
- R6: identifica directamente grupos y docentes con huecos mediante el validador; Ollama explica categorías y sugiere acciones generales. El texto del modelo sigue siendo orientativo, no una validación.
- P1: índices compactos, esquema JSON, selección de grupos, registro de intentos y respuesta original si se recibe, tokens y motivo de finalización. Una respuesta no interpretable se registra como fallo con cobertura cero y evaluación del horario vacío, no como horario producido. Corrección con un segundo intento si queda presupuesto (60 % inicial para el modo corregido); no se rellenan sesiones con otros motores. Una muestra por grupo conserva eventos fijos como contexto, no constituye la instancia completa. Las muestras no se guardan como horarios del programa completo. Cobertura cuenta horas por curso con IDs de curso/docente y franja reconocidos, limitada al número requerido; no implica factibilidad. El tiempo de red puede exceder el límite por sobrecarga.
- P2: se conserva la evaluación manual; evaluación de lote JSON con ejemplos sintéticos editables y métricas microagregadas por modo y tipo, exportación Excel. Ejecuta el extractor LLM y el híbrido por separado; errores de extracción se registran, no se atribuye respaldo local al LLM. Las métricas no definidas aparecen vacías en el resumen automático. No son resultados académicos hasta ejecutar casos anotados independientemente.
- Comparar: corridas CP-SAT configurables, escenario/presupuesto/semilla por corrida, desviación no definida para una sola corrida, Excel y gráficas de costo interno separadas. Los resultados P1 incluidos deben coincidir en firma de instancia, escenario y presupuesto. El histórico reside en sesión, exportar antes de cerrar o cambiar datos. Las referencias manuales todavía requieren preparación. No hay trazas comunes de convergencia del validador.
- PDF: ajuste de tablas a una página por día/entidad, títulos completos en vistas individuales, abreviaciones en sábana general por espacio.

## Pruebas
29 pruebas aprobadas y 2 excluidas por falta de OR-Tools en este entorno. Las pruebas LLM son simuladas. PDF de búsqueda local comprobado: 49 páginas, 49 esperadas, primera página renderizada sin fila huérfana. Streamlit y Ollama reales deben verificarse en CachyOS.

## Instalación
Desde la raíz: `python -m pip install -r requirements.txt`, `python -m pytest -v tests`, `python -m streamlit run app/streamlit_app.py`. Reutilizar el entorno virtual existente si se copian los archivos modificados. Mantener respaldo de datos locales.

## Prueba recomendada
P1: elegir un grupo (p. ej. ITIID 4-3), escenario C, contexto 8192, 300 segundos. Ejecutar sin corrección y luego con corrección; guardar JSON de resultados. Después repetir con instancia completa si se desea registrar su límite. P2: probar ejemplos de lote y luego casos nuevos anotados. R6: cotejar recomendaciones con datos exactos del validador.

Pendientes: datos reales de docentes por asignar, capacidades/equipamiento, kit oficial, ITC-2007 y horario histórico, evaluación completa y documentos finales. No se inventaron estos datos.
