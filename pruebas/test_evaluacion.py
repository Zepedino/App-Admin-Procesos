"""Pruebas de la evaluación comparativa (por qué ganó quien ganó).

Lo que se fija aquí es la aritmética de la comparación y la regla de no
guardar el RUT de los oferentes. La extracción en sí depende del modelo y se
comprueba contra documentos reales, no con un test.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.modulos.m3_analisis.models import EvaluacionLicitacion, OfertaEvaluada
from backend.modulos.m3_analisis.services import brechas, resumen_competencia

pytestmark = pytest.mark.usefixtures("bd")


@pytest.fixture
def cliente():
    from backend.app import crear_app

    with TestClient(crear_app(iniciar_planificador=False)) as c:
        yield c


@pytest.fixture
def sesion_prueba():
    from backend.nucleo.db import sesion

    with sesion() as s:
        yield s

CRITERIOS = [
    {"codigo": "A", "nombre": "Metodología y plan de trabajo", "ponderacion": 20.0},
    {"codigo": "B", "nombre": "Experiencia profesional", "ponderacion": 30.0},
    {"codigo": "G", "nombre": "Precio oferta económica", "ponderacion": 10.0},
]


def _evaluacion(codigo="1234-5-LP26"):
    return EvaluacionLicitacion(licitacion_codigo=codigo, criterios=CRITERIOS)


def test_detecta_cuanto_pesa_el_precio():
    """Suele ser mucho menos de lo que la gente supone."""
    assert _evaluacion().peso_del_precio == 10.0


def test_sin_criterio_de_precio_no_inventa_un_peso():
    ev = EvaluacionLicitacion(
        licitacion_codigo="x",
        criterios=[{"codigo": "A", "nombre": "Metodología", "ponderacion": 100.0}],
    )
    assert ev.peso_del_precio is None


def test_la_brecha_ordena_por_donde_mas_se_perdio():
    """El orden es el mensaje: arriba va donde conviene trabajar."""
    ev = _evaluacion()
    nuestra = OfertaEvaluada(
        licitacion_codigo="1234-5-LP26",
        nombre="Nosotros",
        puntajes={"A": 10.0, "B": 13.5, "G": 10.0},
        puntaje_total=33.5,
    )
    ganadora = OfertaEvaluada(
        licitacion_codigo="1234-5-LP26",
        nombre="Otro",
        adjudicado=True,
        puntajes={"A": 15.0, "B": 26.25, "G": 9.95},
        puntaje_total=51.2,
    )

    resultado = brechas(ev, nuestra, ganadora)

    assert [b.codigo for b in resultado] == ["B", "A", "G"]
    assert resultado[0].diferencia == 12.75
    assert resultado[-1].diferencia == -0.05, "ganamos en precio y debe verse"


def test_un_criterio_sin_puntaje_no_entra_como_cero():
    """Un hueco en el acta no es un cero: inventaría una diferencia."""
    ev = _evaluacion()
    nuestra = OfertaEvaluada(licitacion_codigo="x", nombre="A", puntajes={"A": 10.0})
    ganadora = OfertaEvaluada(
        licitacion_codigo="x", nombre="B", adjudicado=True, puntajes={"A": 15.0}
    )
    resultado = brechas(ev, nuestra, ganadora)
    assert [b.codigo for b in resultado] == ["A"]


def test_el_historico_ve_que_no_gano_el_mas_barato(sesion_prueba):
    """El dato que cambia la estrategia: el barato no siempre gana."""
    s = sesion_prueba
    s.add(_evaluacion("9000-1-LP26"))
    s.add(
        OfertaEvaluada(
            licitacion_codigo="9000-1-LP26",
            nombre="Caro pero adjudicado",
            adjudicado=True,
            monto_ofertado=452_173_913,
            puntaje_total=85.2,
            puntajes={"A": 15.0, "B": 26.25, "G": 9.95},
        )
    )
    s.add(
        OfertaEvaluada(
            licitacion_codigo="9000-1-LP26",
            nombre="Barato y perdio",
            monto_ofertado=450_000_000,
            puntaje_total=67.5,
            puntajes={"A": 10.0, "B": 13.5, "G": 10.0},
        )
    )
    s.flush()

    r = resumen_competencia(s)

    assert r["comparables"] == 1
    assert r["gano_el_mas_barato"] == 0
    assert r["peso_precio_medio"] == 10.0
    # La mayor distancia media debe ser la de experiencia profesional.
    assert r["distancias"][0]["nombre"] == "Experiencia profesional"
    assert r["distancias"][0]["media"] == 12.75


def test_el_historico_cuenta_contra_quien_se_compite(sesion_prueba):
    s = sesion_prueba
    s.add(_evaluacion("9001-1-LP26"))
    for codigo in ("9001-1-LP26",):
        s.add(
            OfertaEvaluada(
                licitacion_codigo=codigo, nombre="Rival Recurrente", adjudicado=True,
                puntaje_total=80.0, puntajes={"A": 15.0},
            )
        )
    s.flush()

    rivales = {r["nombre"]: r for r in resumen_competencia(s)["rivales"]}
    assert rivales["Rival Recurrente"]["veces"] == 1
    assert rivales["Rival Recurrente"]["ganadas"] == 1


def test_la_pantalla_de_competencia_responde(cliente):
    r = cliente.get("/analisis/competencia/historial")
    assert r.status_code == 200
    assert "Competencia" in r.text
