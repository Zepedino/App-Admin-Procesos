"""Lo que M3 aporta a los datos de demostracion.

QUE SE EXPORTA: el analisis de las bases, los datos extraidos con su cita, el
historial de chat, las actas de evaluacion leidas, el cuadro de ofertas y las
decisiones registradas. Es lo que hace que las pantallas de analisis, chat,
competencia y ranking abran con contenido en una instalacion nueva.

QUE NO: los archivos de los anexos, que son de M2 y no van al repositorio.
Esto no los necesita: las citas son texto ("bases.pdf, p. 4"), no punteros.

DATOS PERSONALES: muchos oferentes del rubro son personas naturales y su
nombre aparece en el acta, en el cuadro y en las respuestas del chat. Es
publico, pero no aporta nada a una demostracion y este archivo SI se versiona,
asi que las personas pasan a "Oferente A", "Oferente B"... y las empresas
conservan su nombre. Los RUT se enmascaran en todo texto, sin excepcion.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from backend.modulos.m3_analisis.models import (
    Analisis,
    CuadroDeOfertas,
    DatoExtraido,
    DecisionLicitacion,
    EvaluacionLicitacion,
    MensajeChat,
    NotaDecision,
    OfertaEvaluada,
)
from backend.nucleo.db import sesion
from backend.nucleo.demo import (
    a_json,
    anonimizar_profundo,
    desde_json,
    seudonimos_de_personas,
)

#: Columnas que nunca se copian: las pone la base o el usuario de cada
#: instalacion, y arrastrarlas confundiria el historial real con el de demo.
_OMITIR = {"id", "creado_en", "actualizado_en", "creado_por", "actualizado_por"}


def _a_dict(fila: Any, seudonimos: list) -> dict:
    # anonimizar_profundo y no solo el texto de superficie: las columnas JSON
    # (el cuadro de ofertas, los puntajes) llevan el proveedor dentro.
    return {
        c.name: a_json(anonimizar_profundo(getattr(fila, c.name), seudonimos))
        for c in fila.__table__.columns
        if c.name not in _OMITIR
    }


def _nombres_de_oferentes(s) -> list[str]:
    """Todas las formas en que el sistema guarda el nombre de un oferente.

    Hay tres fuentes y escriben el mismo nombre distinto: el acta que leyo la
    IA, el cuadro del portal ("Gonzalo A.") y el desglose por linea. Tomar
    solo una dejaba las otras sin anonimizar.
    """
    nombres: list[str] = [
        o.nombre for o in s.execute(select(OfertaEvaluada)).scalars()
    ]
    for c in s.execute(select(CuadroDeOfertas)).scalars():
        for oferta in c.ofertas or []:
            if isinstance(oferta, dict):
                nombres.append(str(oferta.get("proveedor") or ""))
        for linea in c.lineas or []:
            for precio in (linea or {}).get("precios") or []:
                if isinstance(precio, dict):
                    nombres.append(str(precio.get("proveedor") or ""))
    for e in s.execute(select(EvaluacionLicitacion)).scalars():
        for crit in e.criterios or []:
            if isinstance(crit, dict):
                nombres.append(str(crit.get("oferente") or ""))
    return [n for n in nombres if n]


def _desde_dict(fila: dict) -> dict:
    # analisis_id apunta a una fila que no existe en la base nueva.
    return {
        k: desde_json(k, v) for k, v in fila.items() if k != "analisis_id"
    }


def exportar() -> dict[str, Any]:
    with sesion() as s:
        seudonimos = seudonimos_de_personas(_nombres_de_oferentes(s))
        trozo: dict[str, Any] = {"seudonimos_aplicados": len(seudonimos)}
        for clave, modelo in (
            ("analisis", Analisis),
            ("datos_extraidos", DatoExtraido),
            ("mensajes_chat", MensajeChat),
            ("evaluaciones", EvaluacionLicitacion),
            ("ofertas_evaluadas", OfertaEvaluada),
            ("cuadros_de_ofertas", CuadroDeOfertas),
            ("notas_decision", NotaDecision),
            ("decisiones_licitacion", DecisionLicitacion),
        ):
            trozo[clave] = [
                _a_dict(f, seudonimos)
                for f in s.execute(select(modelo)).scalars()
            ]
        return trozo


def importar(datos: dict[str, Any]) -> int:
    """Carga el trozo de M3. No pisa nada: si la tabla tiene filas, la salta."""
    puestos = 0
    with sesion() as s:
        for clave, modelo in (
            ("analisis", Analisis),
            ("datos_extraidos", DatoExtraido),
            ("mensajes_chat", MensajeChat),
            ("evaluaciones", EvaluacionLicitacion),
            ("ofertas_evaluadas", OfertaEvaluada),
            ("cuadros_de_ofertas", CuadroDeOfertas),
            ("notas_decision", NotaDecision),
            ("decisiones_licitacion", DecisionLicitacion),
        ):
            if s.execute(select(modelo).limit(1)).first():
                continue
            for fila in datos.get(clave) or []:
                s.add(modelo(**_desde_dict(fila)))
                puestos += 1
        s.commit()
    return puestos
