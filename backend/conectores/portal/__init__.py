"""Acceso a la ficha pública del portal. Punto único: `obtener_portal()`.

Si ves una URL de mercadopublico.cl fuera de `backend/conectores/`, es un bug,
y hay un test que lo detecta.
"""

from __future__ import annotations

import functools

from backend.conectores.portal.base import (
    AnexoDescargado,
    Comparativa,
    EstadoConsulta,
    FichaPortal,
    LineaPortal,
    OfertaPortal,
    PortalBloqueado,
    PortalDeshabilitado,
    PortalProvider,
    ResultadoDescarga,
    TopeDiarioAlcanzado,
    anonimizar_ficha,
)
from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)

__all__ = [
    "AnexoDescargado",
    "Comparativa",
    "EstadoConsulta",
    "FichaPortal",
    "LineaPortal",
    "OfertaPortal",
    "PortalBloqueado",
    "PortalDeshabilitado",
    "PortalProvider",
    "ResultadoDescarga",
    "TopeDiarioAlcanzado",
    "anonimizar_ficha",
    "obtener_portal",
    "reiniciar_portal",
]


@functools.lru_cache(maxsize=1)
def obtener_portal() -> PortalProvider:
    from backend.conectores.portal.navegador import NavegadorPortal

    proveedor = NavegadorPortal()
    log.info(
        "conector del portal listo",
        extra={"disponible": proveedor.disponible()},
    )
    return proveedor


def reiniciar_portal() -> None:
    """Para las pruebas y para recargar configuración."""
    obtener_portal.cache_clear()
