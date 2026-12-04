"""Modelo de dominio.

Una *franja* (slot) es un entero ``t = dia * n_bloques + bloque`` con índices
desde 0. Toda la lógica (validador y motores) trabaja con franjas enteras; los
nombres legibles solo aparecen en la carga y en la exportación.

Un *curso* es una materia de un grupo (p. ej. FÍSICA de ITIID 1-2) con sus horas
semanales. Un *horario* es una lista de *sesiones* de una hora:
(curso, docente, franja, aula).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Dia:
    id: str
    nombre: str


@dataclass(frozen=True)
class Bloque:
    id: int
    inicio: str
    fin: str

    @property
    def etiqueta(self) -> str:
        return f"{self.inicio}–{self.fin}"


@dataclass(frozen=True)
class Receso:
    despues_de_bloque: int
    inicio: str
    fin: str


@dataclass
class Aula:
    id: str
    tipo: str
    capacidad: int | None = None
    edificio: str | None = None


@dataclass
class Docente:
    id: str
    disponibles: set[int] = field(default_factory=set)
    materias: dict[str, int] = field(default_factory=dict)  # clave materia -> prioridad (1 = mejor)
    virtual: bool = False  # marcador "por asignar" cuando nadie puede impartir el curso


@dataclass
class EventoFijo:
    """Bloque ya ocupado que el motor no mueve (inglés, recursos compartidos)."""

    grupo: str
    franja: int
    etiqueta: str
    docente: str | None = None
    aula: str | None = None
    origen: str = ""


@dataclass
class Grupo:
    id: str
    nombre: str
    alumnos: int | None = None
    turno: str = "matutino"
    nota: str = ""


@dataclass
class Curso:
    id: str
    grupo: str
    materia: str
    materia_clave: str
    horas: int
    docentes: dict[str, int] = field(default_factory=dict)  # docente habilitado -> prioridad
    tipo_aula: str | None = None
    modo_aula: str = "preferido"  # 'requerido' (dura) o 'preferido' (blanda)


@dataclass
class Preferencia:
    docente: str
    tipo: str  # 'no_disponible' | 'evitar' | 'preferir'
    franjas: set[int]
    peso: int = 1
    origen: str = ""


@dataclass
class Problema:
    """Aviso de la carga de datos (faltantes, inconsistencias, supuestos)."""

    nivel: str  # 'error' | 'aviso' | 'info'
    tema: str
    mensaje: str


@dataclass
class Instancia:
    nombre: str
    dias: list[Dia]
    bloques: list[Bloque]
    recesos: list[Receso]
    turnos: dict[str, list[int]]  # turno -> índices de bloque (0-based)
    aulas: dict[str, Aula]
    docentes: dict[str, Docente]
    grupos: dict[str, Grupo]
    cursos: dict[str, Curso]
    eventos_fijos: list[EventoFijo] = field(default_factory=list)
    preferencias: list[Preferencia] = field(default_factory=list)
    parametros: dict = field(default_factory=dict)
    problemas: list[Problema] = field(default_factory=list)

    # ---- franjas -------------------------------------------------------
    @property
    def n_dias(self) -> int:
        return len(self.dias)

    @property
    def n_bloques(self) -> int:
        return len(self.bloques)

    @property
    def n_franjas(self) -> int:
        return self.n_dias * self.n_bloques

    def franja(self, dia: int, bloque: int) -> int:
        return dia * self.n_bloques + bloque

    def dia_de(self, t: int) -> int:
        return t // self.n_bloques

    def bloque_de(self, t: int) -> int:
        return t % self.n_bloques

    def etiqueta_franja(self, t: int) -> str:
        return f"{self.dias[self.dia_de(t)].nombre} {self.bloques[self.bloque_de(t)].etiqueta}"

    # ---- derivados -----------------------------------------------------
    def bloqueadas_grupo(self, grupo: str) -> set[int]:
        return {e.franja for e in self.eventos_fijos if e.grupo == grupo}

    def bloqueadas_aula(self, aula: str) -> set[int]:
        return {e.franja for e in self.eventos_fijos if e.aula == aula}

    def disponibles_docente(self, docente: str) -> set[int]:
        d = self.docentes[docente]
        libres = set(d.disponibles) - {e.franja for e in self.eventos_fijos if e.docente == docente}
        for p in self.preferencias:
            if p.docente == docente and p.tipo == "no_disponible":
                libres -= p.franjas
        return libres

    def aulas_validas(self, curso: Curso) -> list[str]:
        """Aulas que cumplen las restricciones duras de tipo y capacidad."""
        g = self.grupos[curso.grupo]
        res = []
        for a in self.aulas.values():
            if curso.modo_aula == "requerido" and curso.tipo_aula and a.tipo != curso.tipo_aula:
                continue
            if a.capacidad is not None and g.alumnos is not None and a.capacidad < g.alumnos:
                continue
            res.append(a.id)
        return res

    def franjas_validas(self, curso: Curso, docente: str) -> set[int]:
        return self.disponibles_docente(docente) - self.bloqueadas_grupo(curso.grupo)

    def cursos_de_grupo(self, grupo: str) -> list[Curso]:
        return [c for c in self.cursos.values() if c.grupo == grupo]


@dataclass
class Sesion:
    curso: str
    docente: str
    franja: int
    aula: str | None


@dataclass
class Horario:
    sesiones: list[Sesion]
    metodo: str = ""
    escenario: str = "C"
    segundos: float = 0.0
    meta: dict = field(default_factory=dict)

    def copia(self) -> "Horario":
        return Horario(
            [Sesion(s.curso, s.docente, s.franja, s.aula) for s in self.sesiones],
            self.metodo,
            self.escenario,
            self.segundos,
            dict(self.meta),
        )
