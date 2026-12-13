"""Capa web: plantillas Jinja y filtros de presentacion.

Server-rendered, un solo desplegable. Los filtros viven aqui porque el formato
de fechas y montos es decision de presentacion, no de negocio: en la base todo
se guarda en UTC y en numeros crudos.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from backend.nucleo.config import obtener_config

# El frontend vive fuera del paquete backend, en su propia carpeta de primer
# nivel: separar "lo que se ve" de "lo que hace" es el punto de la estructura.
RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
DIRECTORIO_PLANTILLAS = RAIZ_PROYECTO / "frontend" / "plantillas"
DIRECTORIO_ESTATICOS = RAIZ_PROYECTO / "frontend" / "estaticos"

plantillas = Jinja2Templates(directory=str(DIRECTORIO_PLANTILLAS))


def _local(valor: datetime | None) -> datetime | None:
    if valor is None:
        return None
    cfg = obtener_config()
    if valor.tzinfo is None:
        return valor
    return valor.astimezone(cfg.tz)


def fecha_hora(valor: datetime | None, formato: str = "%d-%m-%Y %H:%M") -> str:
    v = _local(valor)
    return v.strftime(formato) if v else "—"


def fecha_corta(valor: datetime | date | None) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, datetime):
        v = _local(valor)
        return v.strftime("%d-%m-%Y") if v else "—"
    return valor.strftime("%d-%m-%Y")


def monto(valor: float | None, moneda: str = "CLP") -> str:
    """Formato chileno: punto como separador de miles, sin decimales en CLP."""
    if valor is None:
        return "no publicado"
    entero = f"{valor:,.0f}".replace(",", ".")
    return f"${entero}" if moneda == "CLP" else f"{entero} {moneda}"


def cuenta_regresiva(valor: datetime | None) -> str:
    """Cuanto falta para una fecha. Es lo que mira el encargado, no la fecha."""
    if valor is None:
        return "—"
    from backend.nucleo.modelo_base import ahora_utc

    delta = valor - ahora_utc()
    segundos = delta.total_seconds()
    if segundos < 0:
        return "vencido"
    dias = int(segundos // 86400)
    horas = int((segundos % 86400) // 3600)
    if dias >= 1:
        return f"{dias} d {horas} h"
    minutos = int((segundos % 3600) // 60)
    return f"{horas} h {minutos} min"


def urgencia_cierre(valor: datetime | None) -> str:
    """Clase CSS segun cuanto falta. La urgencia se ve, no se lee."""
    if valor is None:
        return "neutro"
    from backend.nucleo.modelo_base import ahora_utc

    horas = (valor - ahora_utc()).total_seconds() / 3600
    if horas < 0:
        return "vencido"
    if horas <= 48:
        return "critico"
    if horas <= 168:
        return "atencion"
    return "normal"


def porcentaje(valor: float | None) -> str:
    return f"{valor * 100:.0f}%" if valor is not None else "—"


def lista(valores) -> str:
    return ", ".join(str(v) for v in (valores or [])) or "—"


#: Negrita de Markdown: **asi**. El modelo responde en Markdown y hasta ahora
#: los asteriscos salian literales en pantalla.
_NEGRITA = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)


def texto_ia(valor: str | None) -> Markup:
    """Muestra una respuesta del modelo con su formato mínimo.

    SE ESCAPA PRIMERO, SIEMPRE. El texto viene de un LLM que a su vez leyó
    documentos de terceros: si se insertara como HTML, un PDF con una etiqueta
    dentro podría inyectar marcado en la página. Primero se escapa todo y solo
    después se reconstruyen negrita, viñetas y saltos de línea.

    No se usa una librería de Markdown a propósito: haría falta sanear la
    salida igual, y aquí solo se necesitan tres cosas.
    """
    if not valor:
        return Markup("")

    # str() a proposito: Markup auto-escapa lo que se le concatena, asi que
    # tambien escapaba las etiquetas que ponemos nosotros. Se trabaja en
    # texto plano ya escapado y se marca como seguro una sola vez, al final.
    seguro = str(escape(valor))
    seguro = _NEGRITA.sub(r"<strong>\1</strong>", seguro)

    lineas: list[str] = []
    en_lista = False
    for cruda in seguro.split("\n"):
        linea = cruda.strip()
        es_item = linea.startswith(("* ", "- ", "• "))
        if es_item and not en_lista:
            lineas.append("<ul>")
            en_lista = True
        elif not es_item and en_lista:
            lineas.append("</ul>")
            en_lista = False
        if es_item:
            lineas.append(f"<li>{linea[2:].strip()}</li>")
        elif linea:
            lineas.append(f"<p>{linea}</p>")
    if en_lista:
        lineas.append("</ul>")

    return Markup("".join(lineas))


def registrar_filtros() -> None:
    """Registra los filtros en el entorno Jinja. Lo llama la fabrica de la app."""
    entorno = plantillas.env
    entorno.filters["fecha_hora"] = fecha_hora
    entorno.filters["fecha_corta"] = fecha_corta
    entorno.filters["monto"] = monto
    entorno.filters["cuenta_regresiva"] = cuenta_regresiva
    entorno.filters["urgencia_cierre"] = urgencia_cierre
    entorno.filters["porcentaje"] = porcentaje
    entorno.filters["lista"] = lista
    entorno.filters["texto_ia"] = texto_ia
