"""Catalogo de entidades compartidas entre modulos.

EL PROBLEMA: M2 muestra los documentos de una licitacion y necesita su nombre y
su enlace al portal. Esos datos son de M1. Pero un modulo no puede importar a
otro: es lo que permite construir M5 sin tocar M1 y quitar M7 sin romper M3.

LA INVERSION, la de siempre: el modulo que TIENE el dato se registra en el
nucleo, y el que lo NECESITA pregunta al nucleo. Ninguno conoce al otro.

Uso desde el modulo que publica, en su `registrar_suscripciones`:

    registrar_buscador("licitacion", buscar_licitacion)

Uso desde el modulo que consume:

    ficha = buscar("licitacion", "425-71-LP26")
    if ficha: ...

Lo que se devuelve es un `FichaResumen`, no el modelo de la base. A proposito:
devolver el objeto ORM reintroduciria el acoplamiento por la puerta de atras, y
ademas ataria al consumidor a la sesion del otro modulo.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)


@dataclass(frozen=True, slots=True)
class FichaResumen:
    """Lo minimo que un modulo necesita saber de una entidad ajena.

    Deliberadamente pobre: nombre para mostrar, enlaces para navegar y un saco
    de datos sueltos. Si a alguien le hace falta mas, conviene preguntarse si
    el trabajo no pertenece al otro modulo.
    """

    clave: str
    titulo: str
    existe: bool = True
    url_interna: str = ""
    url_externa: str = ""
    datos: dict[str, Any] = field(default_factory=dict)


#: Devuelve la ficha de una entidad por su clave natural, o None si no existe.
Buscador = Callable[[str], FichaResumen | None]

_buscadores: dict[str, Buscador] = {}


def registrar_buscador(entidad: str, buscador: Buscador) -> None:
    """Publica como resolver una entidad por su clave natural."""
    if entidad in _buscadores:
        log.debug("buscador reemplazado", extra={"entidad": entidad})
    _buscadores[entidad] = buscador
    log.debug("buscador registrado", extra={"entidad": entidad})


def buscar(entidad: str, clave: str) -> FichaResumen | None:
    """Pregunta por una entidad. Devuelve None si nadie la publica o no existe.

    No lanza cuando falta el buscador: un modulo puede estar sin construir, o
    apagado, y eso no debe tumbar al que pregunta. Quien consume ya tiene que
    manejar el None de "no existe", asi que es el mismo camino.
    """
    buscador = _buscadores.get(entidad)
    if buscador is None:
        return None
    try:
        return buscador(clave)
    except Exception:
        log.exception("el buscador fallo", extra={"entidad": entidad, "clave": clave})
        return None


#: Devuelve TODAS las fichas de una entidad. Para pantallas que listan.
Listador = Callable[[], list[FichaResumen]]

_listadores: dict[str, Listador] = {}


def registrar_listador(entidad: str, listador: Listador) -> None:
    """Publica como enumerar una entidad entera.

    Hace falta aparte de `buscar` porque una pantalla que ofrece "elige una
    licitacion con documentos" necesita la lista, y pedirla una por una
    exigiria conocer de antemano las claves, que es justo lo que no se sabe.
    """
    _listadores[entidad] = listador
    log.debug("listador registrado", extra={"entidad": entidad})


def listar(entidad: str) -> list[FichaResumen]:
    """Enumera una entidad. Lista vacia si nadie la publica."""
    listador = _listadores.get(entidad)
    if listador is None:
        return []
    try:
        return listador()
    except Exception:
        log.exception("el listador fallo", extra={"entidad": entidad})
        return []


def entidades_publicadas() -> list[str]:
    return sorted(set(_buscadores) | set(_listadores))


def limpiar() -> None:
    """Solo para tests."""
    _buscadores.clear()
    _listadores.clear()
