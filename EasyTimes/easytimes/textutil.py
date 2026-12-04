"""Normalización de textos para emparejar nombres entre hojas de Excel."""

from __future__ import annotations

import difflib
import re
import unicodedata


def sin_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def clave(texto: str | None) -> str:
    """Clave canónica: mayúsculas, sin acentos, sin signos y con espacios simples."""
    if texto is None:
        return ""
    t = sin_acentos(str(texto)).upper()
    t = re.sub(r"[^A-Z0-9\- ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def hora(texto: str) -> str:
    """'7:55' -> '07:55'; '9 45' -> '09:45'."""
    t = str(texto).strip().replace(".", ":")
    m = re.match(r"^(\d{1,2})\s*[: ]\s*(\d{2})$", t)
    if not m:
        raise ValueError(f"Hora no reconocida: {texto!r}")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def rango_horas(texto: str) -> tuple[str, str]:
    """'8:50 - 9 45' -> ('08:50', '09:45')."""
    partes = str(texto).split("-")
    if len(partes) != 2:
        raise ValueError(f"Rango de horas no reconocido: {texto!r}")
    return hora(partes[0]), hora(partes[1])


_VACIAS = {"DE", "DEL", "LA", "LAS", "EL", "LOS", "Y", "E", "EN", "PARA", "A", "AL"}


def clave_flexible(texto: str) -> str:
    """Clave tolerante a artículos, plurales y espacios pegados.

    'BASE DE DATOS EN LA NUBE' y 'BASES DE DATOS EN LA NUBE' dan lo mismo, pero
    'PROYECTO INTEGRADOR I' y 'PROYECTO INTEGRADOR II' siguen siendo distintas.
    """
    tokens = []
    for tk in clave(texto).split():
        if tk in _VACIAS:
            continue
        if len(tk) > 3 and tk.endswith("S"):
            tk = tk[:-1]
        tokens.append(tk)
    return "".join(tokens)


def empatar(nombre: str, candidatos: dict[str, str], umbral: float | None = None) -> tuple[str | None, str]:
    """Busca `nombre` entre `candidatos` (clave -> valor).

    Devuelve (valor, modo) donde modo es 'exacto', 'aproximado' o 'ninguno'.
    Orden: igualdad de clave, igualdad flexible y, solo si se da `umbral`,
    similitud de caracteres (útil para nombres de personas con erratas).
    """
    k = clave(nombre)
    if k in candidatos:
        return candidatos[k], "exacto"
    flex = clave_flexible(k)
    for ck, v in candidatos.items():
        if clave_flexible(ck) == flex or ck.replace(" ", "") == k.replace(" ", ""):
            return v, "aproximado"
    if umbral is not None:
        mejor = difflib.get_close_matches(k, list(candidatos), n=1, cutoff=umbral)
        if mejor:
            return candidatos[mejor[0]], "aproximado"
    return None, "ninguno"
