"""M2 - Ficha consolidada y anexos de la licitacion."""

from __future__ import annotations

from backend.modulos.m2_documentos.jobs import registrar_suscripciones
from backend.modulos.m2_documentos.routes import router
from backend.nucleo.registro import EstadoModulo, Modulo

MODULO = Modulo(
    id="m2_documentos",
    nombre="Documentos de la licitacion",
    descripcion=(
        "Recibe las bases y anexos, los guarda versionados por hash SHA-256, "
        "detecta adendas cuando un archivo cambia de contenido y extrae el texto "
        "para que la IA y la busqueda puedan trabajar sobre el."
    ),
    fase=1,
    estado=EstadoModulo.PARCIAL,
    requisitos=("RF-2.1", "RF-2.4", "RF-2.5"),
    depende_de=("m1_radar",),
    router=router,
    registrar_suscripciones=registrar_suscripciones,
    notas=(
        "Los archivos entran por carga manual. La descarga automatica desde el "
        "portal esta pendiente de decidir si los terminos de uso la permiten: el "
        "portal exige un navegador que ejecute JavaScript. Todo lo posterior "
        "—guardado, versionado, texto— ya funciona y no cambia segun esa decision."
    ),
)

__all__ = ["MODULO"]
