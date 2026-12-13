"""Registro de datos de demostracion, para que cada modulo aporte los suyos.

POR QUE EXISTE: la exportacion de demo vivia en M1 y solo cubria licitaciones
y organismos. Para que las demas pantallas tambien abran con contenido habria
que exportar tablas de M3 y M4 — y M1 no puede importarlas, porque los modulos
no se importan entre si (y hay un test que lo comprueba).

Asi que cada modulo registra aqui como exportar e importar LO SUYO, igual que
registra sus jobs o sus suscripciones. Agregar un modulo con datos de demo no
obliga a tocar este archivo.

QUE NO VA AL REPOSITORIO: los archivos binarios de los anexos. Son casi 10 MB
y contienen RUT, domicilio y certificados de titulo de terceros (los anexos de
los competidores que el portal publica). Lo derivado de ellos —el texto
extraido, el analisis, las citas— si se exporta, porque no arrastra eso.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)

#: nombre -> (exportar() -> dict, importar(dict) -> int)
_APORTES: dict[str, tuple[Callable[[], dict], Callable[[dict], int]]] = {}


def registrar_aporte(
    nombre: str,
    exportar: Callable[[], dict],
    importar: Callable[[dict], int],
) -> None:
    if nombre in _APORTES:
        log.debug("aporte de demo reemplazado", extra={"aporte": nombre})
    _APORTES[nombre] = (exportar, importar)


def nombres_registrados() -> list[str]:
    return sorted(_APORTES)


def exportar_aportes() -> dict[str, dict]:
    return {nombre: exportar() for nombre, (exportar, _) in sorted(_APORTES.items())}


def importar_aportes(datos: dict[str, dict]) -> dict[str, int]:
    resumen: dict[str, int] = {}
    for nombre, (_, importar) in sorted(_APORTES.items()):
        trozo = datos.get(nombre)
        if trozo:
            resumen[nombre] = importar(trozo)
    return resumen


# --- Anonimizacion compartida ------------------------------------------------
#
# Un RUT chileno en cualquier texto. Es la MISMA forma que usa la guarda de la
# IA; aqui se enmascara en vez de bloquear, porque el archivo se versiona.

RE_RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")

#: Marcas de que un oferente es una empresa y no una persona natural. El
#: nombre de una empresa es informacion institucional; el de una persona no.
_MARCAS_DE_EMPRESA = (
    "ltda", "limitada", "spa", "s.a", "sa.", "eirl", "e.i.r.l",
    "s.p.a", "consultora", "ingenieria", "constructora", "sociedad",
    "servicios", "asesorias", "y cia", "compañia", "compania",
)


def enmascarar_ruts(texto: str) -> str:
    return RE_RUT.sub("[RUT omitido]", texto)


def es_empresa(nombre: str) -> bool:
    bajo = (nombre or "").lower()
    return any(m in bajo for m in _MARCAS_DE_EMPRESA)


#: Una palabra que empieza en mayuscula, o una inicial con punto. Sirve para
#: enganchar el resto de un nombre propio despues del nombre de pila.
_SIGUE_NOMBRE = r"(?:\s+(?:[A-ZÁÉÍÓÚÑÜ][\wáéíóúñü]*|[A-ZÁÉÍÓÚÑÜ]\.))"


def seudonimos_de_personas(nombres: list[str]) -> list[tuple[re.Pattern, str]]:
    """Devuelve (patron, seudonimo) para cada persona natural de la lista.

    POR QUE UN PATRON Y NO UN REEMPLAZO LITERAL: el mismo oferente aparece
    escrito de varias formas segun de donde salio el dato — "Gonzalo A." en el
    cuadro del portal, el nombre completo en el acta que leyo la IA, y otra
    variante en el resumen. Reemplazar la cadena exacta dejaba pasar las demas,
    que es justo lo que ocurrio la primera vez.

    El patron se ancla en el NOMBRE DE PILA y se come los apellidos e
    iniciales que vengan detras. Si dos oferentes comparten nombre de pila
    quedan bajo el mismo seudonimo: en un archivo de demostracion eso no es un
    problema, y errar por exceso es lo correcto aqui.

    Las empresas no entran: su nombre es informacion institucional.
    """
    personas = sorted({(n or "").strip() for n in nombres if n and not es_empresa(n)})
    letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    patrones: list[tuple[re.Pattern, str]] = []
    por_pila: dict[str, str] = {}
    for nombre in personas:
        pila = nombre.split()[0] if nombre.split() else ""
        if len(pila) < 3:
            continue
        # La clave ignora mayusculas: el portal escribe "GONZALO ANDRES ..." y
        # el acta "Gonzalo A.". Tratarlos como dos personas daba dos
        # seudonimos al mismo oferente, y la pantalla de competencia parecia
        # tener cuatro competidores donde habia dos.
        clave = pila.casefold()
        if clave in por_pila:
            continue
        seudonimo = f"Oferente {letras[len(por_pila)] if len(por_pila) < 26 else len(por_pila)}"
        por_pila[clave] = seudonimo
        # Solo el nombre de pila va sin distinguir mayusculas. El resto SI las
        # distingue: con (?i) global, "Gonzalo oferto mas" se comeria "oferto".
        patrones.append(
            (
                re.compile(
                    rf"\b(?i:{re.escape(pila)})\b{_SIGUE_NOMBRE}{{0,4}}"
                ),
                seudonimo,
            )
        )
    return patrones


def anonimizar_texto(
    texto: Any, seudonimos: list[tuple[re.Pattern, str]]
) -> Any:
    """Enmascara RUT y reemplaza nombres de personas por su seudonimo."""
    if not isinstance(texto, str):
        return texto
    limpio = enmascarar_ruts(texto)
    for patron, falso in seudonimos:
        limpio = patron.sub(falso, limpio)
    return limpio


def anonimizar_profundo(
    nodo: Any, seudonimos: list[tuple[re.Pattern, str]]
) -> Any:
    """Igual, pero entrando en los dict y list anidados.

    Las columnas JSON (el cuadro de ofertas, los puntajes) guardan el nombre
    del proveedor dentro de la estructura, no en la superficie.
    """
    if isinstance(nodo, dict):
        return {k: anonimizar_profundo(v, seudonimos) for k, v in nodo.items()}
    if isinstance(nodo, list):
        return [anonimizar_profundo(v, seudonimos) for v in nodo]
    return anonimizar_texto(nodo, seudonimos)


# --- Fechas ------------------------------------------------------------------
#
# Un JSON no tiene tipo fecha. Se guardan en ISO con zona y se vuelven a
# convertir al importar: si entraran como texto, el detector de adendas y los
# calculos de dias compararian cadenas y darian resultados absurdos.


def a_json(valor: Any) -> Any:
    from datetime import date, datetime

    if isinstance(valor, datetime | date):
        return valor.isoformat()
    return valor


def desde_json(nombre_campo: str, valor: Any) -> Any:
    """Devuelve un datetime si el campo es de fecha y el texto lo parece."""
    from datetime import datetime

    if not isinstance(valor, str) or not valor:
        return valor
    if not nombre_campo.endswith(("_en", "_at", "fecha", "_fecha")):
        return valor
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        return valor
