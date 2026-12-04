"""EasyTimes: generación de horarios del programa ITIID.

Regla de diseño: las asignaciones las decide un motor de optimización
(CP-SAT, algoritmo genético o búsqueda local) y las revisa un validador común.
El LLM nunca decide solo.
"""

__version__ = "0.1.0"
