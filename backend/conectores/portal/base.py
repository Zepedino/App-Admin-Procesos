"""Contrato del conector con la ficha pública del portal (PRD RF-2.3).

Qué está permitido y qué no, medido contra el portal real:

- La **ficha pública** y la **lista de anexos** responden HTTP 200 a un cliente
  automatizado que se identifica con su propio user-agent.
- Cada anexo tiene su **botón de descarga individual, sin desafío**. Por ahí se
  bajan los archivos, de a uno y con delay.
- El botón **«Descargar seleccionados»** (todos en un zip) sí exige resolver un
  **captcha**. Ese camino **no se usa**: no se resuelven captchas, ni con
  servicios externos ni de ninguna otra forma. Bajar de a uno obtiene lo mismo
  sin tocar ese control, y además es más amable con el portal.
- Un **HTTP 403** aparece cuando se pide demasiado seguido. No es un bloqueo
  permanente ni se rodea cambiando de identidad: se respeta el delay.

Reglas que este contrato obliga a cumplir (RF-2.3, no son recomendaciones):

1. Solo la ficha pública. **Nunca** la sesión autenticada del proveedor.
2. Cola secuencial con delay entre peticiones. **Sin paralelismo.**
3. User-agent identificable, con correo de contacto. **Nunca** disfrazado de
   un navegador de persona.
4. Tope diario bajo y configurable.
5. Fallar visiblemente: un scraper que se rompe en silencio es peor que no
   tenerlo.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

__all__ = [
    "AnexoDescargado",
    "EstadoConsulta",
    "FichaPortal",
    "PortalBloqueado",
    "PortalDeshabilitado",
    "PortalProvider",
    "TopeDiarioAlcanzado",
    "anonimizar_ficha",
]


class EstadoConsulta(StrEnum):
    """Resultado de ir a buscar la ficha al portal."""

    OK = "ok"
    ANEXOS_BLOQUEADOS = "anexos_bloqueados"
    RITMO = "ritmo"
    ERROR = "error"
    DESHABILITADO = "deshabilitado"

    @property
    def etiqueta(self) -> str:
        return {
            "ok": "Consultado",
            "anexos_bloqueados": "El portal reserva los anexos a una persona",
            "ritmo": "El portal pidió bajar el ritmo (HTTP 403)",
            "error": "Falló la consulta",
            "deshabilitado": "Consulta al portal desactivada",
        }[self.value]


class PortalDeshabilitado(RuntimeError):
    """SCRAPER_HABILITADO=false. No es un error: es la configuración."""


class TopeDiarioAlcanzado(RuntimeError):
    """Se alcanzó el máximo de licitaciones por día (RF-2.3)."""


class PortalBloqueado(RuntimeError):
    """El portal respondió 403 a un cliente identificado como automatizado.

    No es un fallo a reintentar con otra identidad: es la respuesta del
    portal, y se respeta.
    """


# --- Datos personales que la ficha trae y que no deben almacenarse ---------
#
# La ficha publica incluye nombre, correo y telefono de los funcionarios
# responsables del pago y del contrato. Son datos de personas: no aportan
# nada al analisis, no pueden ir a un LLM (PRD §4.4.1) y minimizarlos es
# obligatorio (Ley 21.719). Se recortan ANTES de guardar, no al mostrar.

_ETIQUETAS_PERSONALES = (
    "Nombre de responsable de pago",
    "e-mail de responsable de pago",
    "Nombre de responsable de contrato",
    "e-mail de responsable de contrato",
    "Teléfono de responsable del contrato",
    "Telefono de responsable del contrato",
    "Nombre completo",
    "Nombre contacto",
)

_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

# Solo el tramo de personas naturales. En Chile un RUT de persona va de
# 1.000.000 a ~30.999.999; los organismos del Estado estan en 60.000.000+ y
# las empresas en 70.000.000+. Enmascarar todo RUT borraba el del organismo
# comprador, que es justamente el dato que identifica a la contraparte.
_RUT_PERSONA = re.compile(r"\b([1-9]|[12]\d|30)\.(\d{3})\.(\d{3})-([\dkK])\b")


def anonimizar_ficha(texto: str) -> tuple[str, int]:
    """Quita de la ficha los datos de personas. Devuelve (texto, recortes).

    Lista blanca al revés: se recorta el valor de toda etiqueta conocida de
    contacto, y además cualquier correo o RUT de persona que quede suelto en
    el texto libre. Ir campo por campo dejaría fuera el siguiente lugar donde
    el portal decida ponerlos.
    """
    recortes = 0
    lineas = []
    for linea in texto.splitlines():
        for etiqueta in _ETIQUETAS_PERSONALES:
            if etiqueta.lower() in linea.lower():
                linea = f"{etiqueta}:\t[dato de contacto omitido]"
                recortes += 1
                break
        lineas.append(linea)

    texto = "\n".join(lineas)

    texto, n = _CORREO.subn("[correo omitido]", texto)
    recortes += n
    # El RUT de un organismo (p. ej. 61.824.000-2) parte en 60+: ese se queda.
    texto, n = _RUT_PERSONA.subn("[RUT omitido]", texto)
    recortes += n
    return texto, recortes


@dataclass(frozen=True, slots=True)
class FichaPortal:
    """Lo que se pudo leer de la ficha pública de una licitación."""

    codigo: str
    estado: EstadoConsulta
    url_ficha: str
    url_anexos: str | None = None
    texto: str | None = None
    reclamos_pago_12m: int | None = None
    datos: dict[str, str] = field(default_factory=dict)
    mensaje: str | None = None
    recortes_personales: int = 0
    consultado_en: datetime | None = None

    @property
    def tiene_enlace_de_anexos(self) -> bool:
        return bool(self.url_anexos)


class PortalProvider(ABC):
    """Único punto de acceso a la ficha pública. Intercambiable por contrato."""

    @abstractmethod
    def obtener_ficha(self, codigo: str) -> FichaPortal:
        """Lee la ficha pública de una licitación.

        Devuelve siempre una `FichaPortal`: los problemas viajan en `estado` y
        `mensaje`, no como excepciones silenciadas. Debe fallar visiblemente.
        """

    @abstractmethod
    def descargar_anexos(
        self, codigo: str, *, maximo: int | None = None
    ) -> ResultadoDescarga:
        """Baja los anexos públicos de una licitación, de a uno.

        Usa el botón de descarga de cada fila, que el portal sirve sin
        desafío. **Nunca** el botón de descarga masiva, que exige resolver un
        captcha: resolver captchas no es una opción, y de a uno se obtiene lo
        mismo sin tocar ese control.
        """

    @abstractmethod
    def disponible(self) -> bool:
        """Si se puede consultar el portal ahora mismo."""


@dataclass(frozen=True, slots=True)
class AnexoDescargado:
    """Un archivo bajado de la ficha pública, con lo que el portal dice de él."""

    nombre: str
    datos: bytes
    tipo_portal: str = ""
    descripcion: str = ""
    tamano_declarado: str = ""
    fecha_portal: str = ""

    @property
    def bytes_reales(self) -> int:
        return len(self.datos)


@dataclass(frozen=True, slots=True)
class ResultadoDescarga:
    """Qué se trajo y qué no. Los problemas viajan, no se silencian."""

    codigo: str
    estado: EstadoConsulta
    archivos: tuple[AnexoDescargado, ...] = ()
    listados: int = 0
    omitidos: tuple[str, ...] = ()
    mensaje: str | None = None

    @property
    def descargados(self) -> int:
        return len(self.archivos)
