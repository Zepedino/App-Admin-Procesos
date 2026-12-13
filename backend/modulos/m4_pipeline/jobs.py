"""Lo que M4 aporta al resto del sistema."""

from __future__ import annotations

from backend.nucleo.catalogo import FichaResumen
from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)


def _capacidad_del_equipo(_clave: str = "") -> FichaResumen | None:
    """Cuanta gente libre hay. La matriz de M3 la usa sin importar a M4."""
    from backend.modulos.m4_pipeline.services import (
        PERSONAS_POR_LICITACION,
        caja,
        capacidad,
    )
    from backend.nucleo.db import sesion

    with sesion() as s:
        c = capacidad(s)
        plata = caja(s)
        caja_monto = plata.monto
        meses = plata.meses_sin_cobrar

    if c.total == 0:
        # Sin equipo cargado no se puede decir nada. Devolver cero libres
        # haria que toda licitacion puntuara mal por un dato que falta.
        return None

    return FichaResumen(
        clave="equipo",
        titulo=f"{c.libres} de {c.activos} personas libres",
        url_interna="/pipeline/",
        datos={
            "total": c.total,
            "activos": c.activos,
            "libres": c.libres,
            "necesita": PERSONAS_POR_LICITACION,
            # Cero significa "no configurada": la regla lo trata como falta de
            # dato, no como "no hay plata".
            "caja_disponible": caja_monto or None,
            "meses_sin_cobrar": meses,
        },
    )


def registrar_suscripciones() -> None:
    from backend.modulos.m4_pipeline import demo
    from backend.nucleo.catalogo import registrar_buscador
    from backend.nucleo.demo import registrar_aporte

    registrar_buscador("capacidad_equipo", _capacidad_del_equipo)
    registrar_aporte("equipo", demo.exportar, demo.importar)
