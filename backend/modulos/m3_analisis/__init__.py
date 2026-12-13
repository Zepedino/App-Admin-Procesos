"""M3 - Analisis de bases con IA y conversacion."""

from __future__ import annotations

from backend.modulos.m3_analisis.jobs import registrar_suscripciones
from backend.modulos.m3_analisis.routes import router
from backend.nucleo.registro import EstadoModulo, Modulo

MODULO = Modulo(
    id="m3_analisis",
    nombre="Analisis IA, comparativa y decision go/no-go",
    descripcion=(
        "Lee las bases cargadas y extrae lo que la API no entrega: monto, visita "
        "a terreno, garantias, plazos y criterios de evaluacion. Cada dato se "
        "guarda con su documento y pagina. Incluye un chat que responde sobre la "
        "licitacion citando siempre la fuente."
    ),
    fase=2,
    estado=EstadoModulo.PARCIAL,
    requisitos=("RF-3.1", "RF-3.3", "RF-3.4", "RF-3.6"),
    depende_de=("m2_documentos",),
    router=router,
    registrar_suscripciones=registrar_suscripciones,
    notas=(
        "El scoring go/no-go (RF-3.4) esta construido con los criterios del PRD "
        "y pesos editables en pantalla. Los pesos siguen siendo un borrador: "
        "hay que ajustarlos con Daniela (pregunta abierta 5). Tres criterios "
        "los pone una persona porque su fuente son modulos que no existen: "
        "capacidad (M4), margen (M8) y caja (M6). "
        "Falta la extraccion de la tabla de multas (RF-3.2)."
    ),
)

__all__ = ["MODULO"]
