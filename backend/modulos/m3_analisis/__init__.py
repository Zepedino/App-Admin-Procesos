"""M3 - Analisis de bases con IA y conversacion."""

from __future__ import annotations

from backend.modulos.m3_analisis.routes import router
from backend.nucleo.registro import EstadoModulo, Modulo

MODULO = Modulo(
    id="m3_analisis",
    nombre="Analisis IA y chat",
    descripcion=(
        "Lee las bases cargadas y extrae lo que la API no entrega: monto, visita "
        "a terreno, garantias, plazos y criterios de evaluacion. Cada dato se "
        "guarda con su documento y pagina. Incluye un chat que responde sobre la "
        "licitacion citando siempre la fuente."
    ),
    fase=2,
    estado=EstadoModulo.PARCIAL,
    requisitos=("RF-3.1", "RF-3.3", "RF-3.6"),
    depende_de=("m2_documentos",),
    router=router,
    notas=(
        "Falta el scoring go/no-go (RF-3.4): no se puede programar sin los "
        "criterios reales de Daniela, que es la pregunta abierta 5 del PRD. "
        "Tambien falta la extraccion de la tabla de multas (RF-3.2)."
    ),
)

__all__ = ["MODULO"]
