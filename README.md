# EasyTimes

Sistema inteligente para generar los horarios del programa ITIID (Fundamentos de IA, 7.º cuatrimestre).

**Regla de diseño:** las asignaciones las decide un motor de optimización y las revisa un validador común. El LLM nunca decide solo.

## Instalación y uso en Windows, Linux y macOS

EasyTimes se ejecuta localmente mediante Python y Streamlit. No requiere Docker ni un servidor externo. Ollama es necesario para R5 (interpretación mediante LLM), R6 (explicaciones), P1 y la evaluación automática de P2; los motores de optimización y las exportaciones no dependen de Ollama.

### 1. Requisitos y preparación

- Python 3.14 estándar de 64 bits (versión utilizada en CachyOS); Python 3.12 o 3.13 son alternativas si las dependencias no se instalan, sujetas a las pruebas de verificación.
- `pip`, un navegador actualizado y conexión a Internet para descargar dependencias y el modelo por primera vez.
- Para Ollama con `llama3.1:8b`, se recomiendan 16 GB de RAM y al menos 10 GB de espacio libre para el entorno, el modelo y archivos temporales. Son recomendaciones, no mínimos garantizados. Una GPU compatible acelera la inferencia; no es obligatoria para los algoritmos de horarios.
- Descargar y extraer el ZIP completo. Abrir una terminal en la carpeta `EasyTimes` que contiene `requirements.txt`, `app/`, `easytimes/`, `restrictions/` y `requirements/`. No ejecutar desde dentro de `app/`.
- Crear un entorno virtual nuevo en cada equipo; no copiar `.venv` de otro sistema operativo.

### 2. Windows 10/11 (64 bits)

Instalar Python desde https://www.python.org/downloads/windows/ (activar la opción de agregar Python al PATH si el instalador la ofrece). OR-Tools puede requerir Microsoft Visual C++ Redistributable x64: https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist.

Abrir PowerShell en la raíz del proyecto (en el Explorador, escribir `powershell` en la barra de dirección). Ejecutar:

```powershell
py -3.14 --version
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q tests
```

Si `py` no está disponible, usar `python --version` y `python -m venv .venv` con la versión correcta instalada. Para ejecutar EasyTimes:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py --server.address 127.0.0.1
```

No es necesario activar el entorno ni modificar las políticas de ejecución de PowerShell. Opcionalmente, puede activarse con `.\.venv\Scripts\Activate.ps1` si la política lo permite; en CMD, con `.venv\Scripts\activate.bat`.

**Ollama en Windows:** descargar el instalador desde https://ollama.com/download/windows, instalarlo y abrir Ollama desde el menú Inicio. Abrir una nueva terminal y ejecutar:

```powershell
ollama --version
ollama pull llama3.1:8b
ollama run llama3.1:8b "Responde únicamente con la palabra OK"
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

Si la aplicación no está ejecutando el servidor, iniciar `ollama serve` en otra terminal y mantenerla abierta. No iniciar un segundo servidor si el puerto ya está ocupado por Ollama.

### 3. Linux (CachyOS, Arch, Ubuntu y derivados)

En CachyOS/Arch, instalar las herramientas si faltan:

```bash
sudo pacman -Syu python python-pip
```

En Ubuntu/Debian, utilizar:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
```

Estos comandos instalan la versión de Python que ofrece cada distribución. Comprobar `python3 --version`; si no es 3.14, usar un intérprete compatible instalado aparte o una de las alternativas indicadas. No sustituir el Python del sistema manualmente. Desde la raíz del proyecto:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q tests
.venv/bin/python -m streamlit run app/streamlit_app.py --server.address 127.0.0.1
```

Activación opcional: `source .venv/bin/activate` en Bash/Zsh o `source .venv/bin/activate.fish` en Fish (como en CachyOS). Los comandos anteriores funcionan sin activación.

**Ollama en Linux:** si ya está instalado, omitir la descarga. Instalación oficial: https://docs.ollama.com/linux. El instalador oficial puede ejecutarse con `curl -fsSL https://ollama.com/install.sh | sh` (revisar el script si se desea antes de ejecutarlo). En equipos con systemd y servicio instalado:

```bash
sudo systemctl enable --now ollama
systemctl status ollama --no-pager
```

Si no existe la unidad o no se usa systemd, ejecutar `ollama serve` en otra terminal. Comprobar:

```bash
ollama --version
ollama pull llama3.1:8b
ollama run llama3.1:8b "Responde únicamente con la palabra OK"
ollama list
curl http://127.0.0.1:11434/api/tags
```

Con NVIDIA, `nvidia-smi` permite revisar los controladores y la memoria de GPU; `ollama ps` muestra si el modelo utiliza CPU/GPU mientras está cargado. No se requiere CUDA para ejecutar CP-SAT.

### 4. macOS (Apple Silicon o Intel)

Instalar Python para macOS desde https://www.python.org/downloads/macos/. Usar la arquitectura nativa del equipo (comprobar con `uname -m`: `arm64` o `x86_64`). Si se utiliza Homebrew, una alternativa es `brew install python@3.14`. En una terminal Zsh, desde la raíz del proyecto:

```bash
python3.14 --version
python3.14 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q tests
.venv/bin/python -m streamlit run app/streamlit_app.py --server.address 127.0.0.1
```

Si se utiliza otra versión compatible de Python, cambiar `python3.14` por su ejecutable. Activación opcional: `source .venv/bin/activate`.

**Ollama en macOS:** consultar los requisitos de versión y arquitectura en https://ollama.com/download/mac; descargar la aplicación, moverla a Aplicaciones y abrirla. En una nueva terminal:

```bash
ollama --version
ollama pull llama3.1:8b
ollama run llama3.1:8b "Responde únicamente con la palabra OK"
ollama list
curl http://127.0.0.1:11434/api/tags
```

Si el servidor no está activo, abrir la aplicación o ejecutar `ollama serve` en otra terminal. En Apple Silicon se puede aprovechar la aceleración disponible; en Intel el rendimiento y la compatibilidad de Ollama dependen de la versión y el hardware. No asumir la misma velocidad que en una GPU NVIDIA.

### 5. Primer uso (todos los sistemas)

1. Mantener abierta la terminal de Streamlit y abrir http://localhost:8501 en el navegador.
2. En **Datos**, cargar `requirements/datos_entrada.xlsx` o un Excel compatible con las hojas `Matriz`, `FormatoDispProfesores` y `AsignaturasXDocente`.
3. En **Generar**, seleccionar CP-SAT, escenario C y 30 segundos. Revisar el resultado del validador: cero violaciones duras indica factibilidad según los datos y reglas disponibles, no certificación de datos faltantes.
4. En **Horarios**, seleccionar un horario y descargar PDF y Excel. La tabla de carga docente aparece al final del PDF y en la hoja `Carga docente` del Excel; suma las horas académicas por docente y materia de todos sus grupos, incluye inglés fijo y excluye docentes sin asignar.
5. En **Asistente LLM**, seleccionar `llama3.1:8b`, contexto 4096 y tiempo máximo 180 s como punto de partida. Pulsar **Comprobar conexión**. El cliente usa `http://127.0.0.1:11434`. Para P1 iniciar con un grupo; una respuesta del modelo puede ser incompleta o no factible.
6. Descargar los resultados que se quieran conservar antes de cerrar; el estado en memoria de Streamlit puede perderse al reiniciar.

### 6. Iniciar de nuevo después de apagar el equipo

No reinstalar dependencias si `.venv` sigue intacto. Comprobar que Ollama esté activo (servicio en Linux o aplicación en Windows/macOS), abrir la terminal en la raíz del proyecto y ejecutar el comando correspondiente:

| Sistema | Comando |
|---|---|
| Windows (PowerShell) | `.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py --server.address 127.0.0.1` |
| Linux / macOS | `.venv/bin/python -m streamlit run app/streamlit_app.py --server.address 127.0.0.1` |

Abrir http://localhost:8501. Para detener Streamlit, pulsar `Ctrl+C` en su terminal. Si se inició Ollama manualmente con `ollama serve`, puede detenerse de igual forma en su terminal.

### 7. Solución de problemas

| Problema | Acción |
|---|---|
| `python` o `py` no reconocido | Instalar Python y abrir una terminal nueva; comprobar la versión. |
| `No module named streamlit` / `ortools` | Usar el ejecutable de `.venv` e instalar `requirements.txt` con ese mismo intérprete. |
| `No matching distribution found` | Actualizar pip, revisar arquitectura y versión; crear otro entorno con Python 3.12/3.13 si procede. Consultar los paquetes publicados en PyPI. |
| Error de DLL en Windows | Revisar el redistribuible Visual C++ y la arquitectura del intérprete. |
| PowerShell bloquea `Activate.ps1` | Usar directamente `.\.venv\Scripts\python.exe`, sin cambiar la política. |
| Puerto 8501 ocupado | Agregar `--server.port 8502` al comando y abrir http://localhost:8502. |
| Ollama no conectado | Abrir Ollama o iniciar su servicio; comprobar `/api/tags` y el nombre del modelo. |
| Modelo ausente | Ejecutar `ollama pull llama3.1:8b`. |
| Ollama lento o sin memoria | Reducir contexto, usar menos grupos en P1 y cerrar aplicaciones pesadas. |
| Respuesta truncada o inválida | Revisar el diagnóstico P1; no confundir un horario no factible con una instalación defectuosa. |
| No aparecen datos o configuración | Comprobar que se ejecuta desde la raíz del proyecto y que el ZIP se extrajo completo. |

### 8. Línea de comandos (opcional)

Ejemplos en Linux/macOS; en Windows sustituir `.venv/bin/python` por `.\.venv\Scripts\python.exe`.

```bash
.venv/bin/python -m easytimes instancia
.venv/bin/python -m easytimes resolver --metodo cpsat --tiempo 60
.venv/bin/python -m easytimes comparar --tiempo 30 --corridas-ag 10
.venv/bin/python -m easytimes validar data/salidas/horario.json
```

En el último comando, sustituir la ruta por la del JSON que se desea validar. Consultar `python -m easytimes --help` desde el entorno virtual para ver las opciones disponibles.

### 9. Alcance de compatibilidad y referencias

El funcionamiento del proyecto se ha comprobado previamente en CachyOS. Las instrucciones para Windows y macOS se basan en las dependencias del proyecto y las guías oficiales; no se ha ejecutado una prueba integral en dichos sistemas. Antes de utilizarlo en producción, ejecutar las pruebas automatizadas y la prueba de primer uso. Las dependencias conservan las versiones mínimas del proyecto, por lo que su resolución puede variar con el tiempo.

- Python: https://www.python.org/downloads/ y https://docs.python.org/3/library/venv.html
- OR-Tools: https://developers.google.com/optimization/install y https://pypi.org/project/ortools/9.15.6755/
- Streamlit: https://docs.streamlit.io/get-started/installation/command-line
- Ollama: https://ollama.com/download y https://docs.ollama.com/
- Modelo: https://ollama.com/library/llama3.1


## Estructura

```
requirements/        Documento del proyecto y Excel de entrada (datos_entrada.xlsx)
restrictions/        Restricciones fijas en JSON (editables, sin tocar código)
  aulas.json               catálogo de aulas y tipos
  franjas_ingles.json      bloques de inglés por grupo (fijos)
  bloques_horarios.json    rejilla de bloques, recesos y turnos
  requerimientos_aula.json qué tipo de aula pide cada materia (supuesto editable)
  alias_materias.json      nombres alternos de una misma materia entre hojas
  preferencias_docentes.json  restricciones/preferencias extra (preferencias de entrada; las aprobadas desde la interfaz se descargan como instancia JSON)
config/escenarios.json  pesos de los escenarios A, B y C y parámetros
easytimes/
  domain.py            modelo de dominio (franja = día × bloque)
  io/carga.py          R1: Excel + restrictions/ -> Instancia, con revisión de faltantes
  io/formato.py        formato JSON común (instancia y horario) e importación de Excel
  io/vistas.py         rejillas por grupo/docente/aula y sábana general
  io/exportar.py       R1: exportación a Excel y PDF (incluye carga docente semanal)
  validator/           validador común: duras por tipo + penalización blanda
  solvers/cpsat.py     R2: modelo CP-SAT, escenarios y reprogramación
  solvers/genetico.py  R3: algoritmo genético
  solvers/busqueda_local.py, construccion.py, vecindario.py  R4: hill climbing con reinicios, backtracking MRV, reparación
  reprogramar.py       I4: fijar lo que no se toca y mover lo menos posible
  experiments/         comparación de métodos y tabla de posiciones
app/                   interfaz Streamlit
tests/                 pruebas
```

## Modelo

* **Decisiones:** para cada curso (materia de un grupo), qué docente la imparte, en qué franjas y en qué aula.
* **Duras:** sin choques de docente, grupo (incluye inglés) ni aula; disponibilidad docente; horas exactas; docente habilitado y único por curso; tipo y capacidad de aula; máximo de horas por día por materia.
* **Blandas:** horas muertas de grupos, jornada excesiva, clases fuera de turno, distribución semanal, bloques partidos, huecos de docentes, carga docente, prioridad docente, preferencias, tipo de aula y estabilidad de aula.
* **Escenarios:** A (estudiantes), B (docentes) y C (equilibrio) cambian solo los pesos.
* **Tabla de posiciones:** primero cuentan las violaciones duras; entre los horarios válidos gana la menor penalización blanda.

## Actualización 2.0.3
Consulta `CAMBIOS_2.0.3.md` para cambios, pruebas y limitaciones.

## Limitaciones del asistente LLM

### Limitaciones del contexto local

EasyTimes utiliza Ollama como servidor de inferencia y Llama 3.1:8B (llama3.1:8b) como modelo. El equipo de desarrollo cuenta con un Ryzen 9 7845HX, 14 GiB de RAM disponibles como memoria total del sistema y una NVIDIA RTX 4070 móvil con 8 GB de VRAM. Con 4096 tokens, el modelo ocupó aproximadamente 5.3 GB y se ejecutó completamente en GPU. Aunque Llama 3.1 admite hasta 128K tokens según su ficha técnica, ampliar el contexto incrementa el consumo de memoria y puede reducir el rendimiento. Por ello, el límite práctico depende del hardware y de la configuración, no únicamente del modelo.

### Resultados de generación directa (P1)

En las pruebas con 4096 y 8192 tokens se observaron respuestas sin sesiones y respuestas truncadas. En la versión 2.0.3, al enviar la instancia completa de 300 sesiones con contexto de 4096, Ollama procesó 4095 tokens de entrada y devolvió dos propuestas con identificadores inválidos: ninguna cubrió las sesiones requeridas. El validador registró 302 violaciones duras. Esto indica una limitación de la configuración y de la capacidad del modelo para resolver el problema; no demuestra que un contexto mayor garantice una solución válida.

### Interpretación de solicitudes y formato JSON (R5 y P2)

El modelo puede generar JSON, pero no siempre comprende correctamente las solicitudes en español ni completa los campos esperados. Por ejemplo, ante una indisponibilidad con día explícito, solicitó aclaraciones innecesarias. En cuatro casos de prueba, Ollama no produjo preferencias aceptadas: 0 de 70 franjas esperadas, recall y F1 de 0, y precisión indefinida. El extractor híbrido recuperó las 70 franjas mediante reglas locales, con precisión, recall y F1 de 1. Estos resultados corresponden únicamente a los casos evaluados. Una salida JSON sintácticamente válida tampoco garantiza que su contenido sea correcto.

### Medidas aplicadas

Se utiliza un esquema JSON, identificadores compactos, selección de grupos, validación de respuestas, reglas locales de respaldo y aprobación humana. Los motores CP-SAT, genético y búsqueda local siguen siendo responsables de generar los horarios del flujo normal. El LLM se emplea para interpretar preferencias y explicar resultados; sus respuestas no sustituyen al validador.

## Estimación de costos de API externas

Como alternativa al procesamiento local se podría integrar una API de OpenAI (modelos GPT utilizados en ChatGPT) o de Anthropic (Claude). El cobro se realiza por tokens de entrada y salida, no por una cuota fija de ChatGPT o Claude. Las tarifas siguientes son ejemplos de modelos disponibles, consultados el 3 de diciembre de 2026, en dólares estadounidenses (USD) por millón de tokens, sin caché ni procesamiento por lotes.

| Modelo | Entrada USD/1M | Salida USD/1M |
| --- | --- | --- |
| OpenAI GPT-5.4 mini | 0.75 | 4.50 |
| Anthropic Claude Haiku 5.5 | 0.10 | 0.50 |
| Anthropic Claude Sonnet 5.5 | 2.00 | 10.00 |

Los tamaños de entrada y salida son supuestos de planificación, no mediciones de las API. El caso P1 contempla una instancia completa con 300 sesiones y una respuesta extensa. El costo por petición se calcula como (tokens de entrada × tarifa de entrada + tokens de salida × tarifa de salida) / 1 000 000.

| Operación | Tokens entrada / salida | GPT-5.4 mini (USD) | Haiku 5.5 (USD) | Sonnet 5.5 (USD) |
| --- | --- | --- | --- | --- |
| R5: preferencia | 1,000 / 250 | 0.00187 | 0.00022 | 0.00450 |
| R6: explicación | 3,000 / 600 | 0.00495 | 0.00060 | 0.01200 |
| P1: instancia completa | 12,000 / 8,000 | 0.04500 | 0.00520 | 0.10400 |

Para un mes con 100 interpretaciones R5, 50 explicaciones R6 y 10 generaciones P1, el costo estimado sería: GPT-5.4 mini: $0.8850, Claude Haiku 5.5: $0.1045, Claude Sonnet 5.5: $2.0900. Si cada generación P1 se repite una vez con el mismo volumen, se suma el costo de otras 10 peticiones P1. Los tokens reales, razonamiento facturado, reintentos, impuestos y cambios de tarifa pueden incrementar el importe. Haiku 5.5 usa aquí la tarifa para entradas de hasta 100 000 tokens.

La integración externa es una alternativa no implementada: requeriría adaptar el cliente HTTP, configurar una clave API mediante variables de entorno, validar JSON, controlar errores y límites de gasto, y anonimizar los datos antes de enviarlos. Un modelo remoto puede disponer de más contexto, pero no garantiza horarios factibles. Ollama local no cobra por token; implica consumo eléctrico, hardware y mantenimiento. Se recomienda conservar el flujo híbrido y el validador común.

### Referencias

- [Ollama: ficha de Llama 3.1](https://ollama.com/library/llama3.1)
- [Ollama: contexto](https://docs.ollama.com/context-length)
- [Ollama: salidas estructuradas](https://docs.ollama.com/capabilities/structured-outputs)
- [OpenAI: precios](https://developers.openai.com/api/docs/pricing)
- [Anthropic: precios](https://platform.claude.com/docs/en/about-claude/pricing)
