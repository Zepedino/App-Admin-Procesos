"""M4 - Pipeline, calendario y capacidad.

De todo M4, lo construido es la parte de CAPACIDAD, y solo porque la matriz de
decision de M3 la necesitaba y era deshonesto pedirla a mano teniendo el dato.
El kanban del ciclo de vida y el calendario unico siguen sin construir.
"""

from __future__ import annotations

from backend.modulos.m4_pipeline.jobs import registrar_suscripciones
from backend.modulos.m4_pipeline.routes import router
from backend.nucleo.registro import EstadoModulo, Modulo

MODULO = Modulo(
    id="m4_pipeline",
    nombre="Pipeline, calendario y capacidad",
    descripcion=(
        "Quien hay en el equipo y quien esta libre. La capacidad alimenta la "
        "matriz de decision de M3 para responder si hay con quien tomar una "
        "licitacion antes de postular."
    ),
    fase=1,
    estado=EstadoModulo.PARCIAL,
    requisitos=("RF-4.5",),
    depende_de=("m1_radar",),
    router=router,
    registrar_suscripciones=registrar_suscripciones,
    notas=(
        "Solo esta la capacidad, y mirando TOTALES, no fechas: cuenta cuantas "
        "personas activas estan libres hoy. Para mirar fechas hace falta el "
        "calendario de carga, que es el resto de M4 y no esta construido. "
        "Falta tambien el kanban del ciclo de vida y el calendario unico "
        "exportable."
    ),
)

__all__ = ["MODULO"]
