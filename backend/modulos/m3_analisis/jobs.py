"""Lo que M3 aporta al resto del sistema.

Por ahora solo su trozo de datos de demostracion. M3 no tiene tareas
programadas: el analisis y el chat los dispara una persona, a proposito —
cada llamada al modelo cuesta cuota y nadie quiere que se gaste sola.
"""

from __future__ import annotations

from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)


def registrar_suscripciones() -> None:
    from backend.modulos.m3_analisis import demo
    from backend.nucleo.demo import registrar_aporte

    registrar_aporte("analisis", demo.exportar, demo.importar)
