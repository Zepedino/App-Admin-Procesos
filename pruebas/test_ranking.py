"""Pruebas del ranking por tramos y del indice de documentos.

El ranking existe porque comparar las 136 juntas no sirve: el criterio de
monto hace que las grandes salgan siempre arriba y el orden deja de decir
nada. Lo que se fija aqui es que la comparacion ocurra DENTRO del tramo.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.modulos.m3_analisis.services import SIN_MONTO, tramo_de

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


def _licitacion(s, codigo, monto, dias_al_cierre=30, nombre=None):
    from backend.modulos.m1_radar.models import Licitacion

    lic = Licitacion(
        codigo=codigo,
        nombre=nombre or f"Licitación {codigo}",
        monto_estimado=monto,
        fecha_cierre=datetime.now(UTC) + timedelta(days=dias_al_cierre),
        estado_seguimiento="nueva",
    )
    s.add(lic)
    s.flush()
    return lic


# --- Los tramos -------------------------------------------------------------


@pytest.mark.parametrize(
    ("monto", "esperado"),
    [
        (10_000_000, "Hasta $50 millones"),
        (49_999_999, "Hasta $50 millones"),
        (50_000_000, "$50 a $200 millones"),
        (199_999_999, "$50 a $200 millones"),
        (200_000_000, "$200 a $500 millones"),
        (500_000_000, "Más de $500 millones"),
        (9_000_000_000, "Más de $500 millones"),
        (None, SIN_MONTO),
        (0, SIN_MONTO),
    ],
)
def test_cada_monto_cae_en_su_tramo(monto, esperado):
    assert tramo_de(monto) == esperado


def test_el_tramo_sin_monto_no_es_un_error():
    """La API no entrega el monto en 7 de cada 10 licitaciones. Meterlas en el
    tramo mas bajo las haria competir contra las pequenas de verdad."""
    assert tramo_de(None) == SIN_MONTO
    assert tramo_de(None) != "Hasta $50 millones"


# --- El ranking -------------------------------------------------------------


def test_ranquea_dentro_del_tramo_y_no_entre_tramos(sesion_prueba):
    """Lo que hace util al ranking: una grande mediocre no debe aparecer
    arriba de una pequena buena, porque no compiten entre si."""
    from backend.consola import _sembrar_matriz
    from backend.modulos.m3_analisis import services

    _sembrar_matriz(sesion_prueba)
    _licitacion(sesion_prueba, "GRANDE-1", 800_000_000)
    _licitacion(sesion_prueba, "CHICA-1", 20_000_000)
    sesion_prueba.commit()

    grupos = services.rankear(sesion_prueba)
    codigos_por_tramo = {
        t: [f.codigo for f in filas] for t, filas in grupos.items()
    }
    assert codigos_por_tramo["Más de $500 millones"] == ["GRANDE-1"]
    assert codigos_por_tramo["Hasta $50 millones"] == ["CHICA-1"]


def test_dentro_de_un_tramo_ordena_por_nota(sesion_prueba):
    from backend.consola import _sembrar_matriz
    from backend.modulos.m3_analisis import services

    _sembrar_matriz(sesion_prueba)
    # Mismo tramo; la que cierra pronto puntua peor en "tiempo para preparar".
    _licitacion(sesion_prueba, "COMODA", 300_000_000, dias_al_cierre=40)
    _licitacion(sesion_prueba, "APURADA", 300_000_000, dias_al_cierre=1)
    sesion_prueba.commit()

    filas = services.rankear(sesion_prueba)["$200 a $500 millones"]
    notas = [f.nota for f in filas]
    assert notas == sorted(notas, reverse=True)
    assert filas[0].codigo == "COMODA"


def test_por_defecto_deja_fuera_las_que_ya_cerraron(sesion_prueba):
    from backend.consola import _sembrar_matriz
    from backend.modulos.m3_analisis import services

    _sembrar_matriz(sesion_prueba)
    _licitacion(sesion_prueba, "ABIERTA", 100_000_000, dias_al_cierre=10)
    _licitacion(sesion_prueba, "CERRADA", 100_000_000, dias_al_cierre=-10)
    sesion_prueba.commit()

    abiertas = services.rankear(sesion_prueba, solo_abiertas=True)
    todas = services.rankear(sesion_prueba, solo_abiertas=False)

    assert [f.codigo for f in abiertas["$50 a $200 millones"]] == ["ABIERTA"]
    assert {f.codigo for f in todas["$50 a $200 millones"]} == {
        "ABIERTA", "CERRADA"
    }


def test_el_ranking_lleva_la_cobertura_al_lado_de_la_nota(sesion_prueba):
    """Un 80 que cubre el 40 % de los pesos dice mucho menos que un 65 que
    cubre el 90 %. Sin la cobertura al lado, la nota engana."""
    from backend.consola import _sembrar_matriz
    from backend.modulos.m3_analisis import services

    _sembrar_matriz(sesion_prueba)
    _licitacion(sesion_prueba, "UNA", 100_000_000)
    sesion_prueba.commit()

    fila = services.rankear(sesion_prueba)["$50 a $200 millones"][0]
    assert fila.nota is not None
    assert 0 < fila.cobertura < 100, (
        "sin bases cargadas ni notas a mano, la cobertura no puede ser total"
    )


def test_sin_matriz_el_ranking_no_inventa_un_orden(sesion_prueba):
    from backend.modulos.m3_analisis import services

    _licitacion(sesion_prueba, "SOLA", 100_000_000)
    sesion_prueba.commit()
    assert services.rankear(sesion_prueba) == {}


# --- Las pantallas ----------------------------------------------------------


def test_la_pantalla_del_ranking_responde_vacia(cliente):
    r = cliente.get("/analisis/ranking/tramos")
    assert r.status_code == 200


def test_el_indice_de_documentos_responde_sin_documentos(cliente):
    """Antes de tener indice, /documentos/ devolvia 404: habia que saberse el
    codigo de memoria para llegar a los archivos."""
    r = cliente.get("/documentos/")
    assert r.status_code == 200
    assert "Todavía no hay documentos cargados" in r.text


def test_el_indice_de_documentos_pone_primero_donde_hay_archivos(
    cliente, sesion_prueba
):
    from backend.modulos.m2_documentos.models import Anexo

    _licitacion(sesion_prueba, "SIN-DOCS", 100_000_000)
    _licitacion(sesion_prueba, "CON-DOCS", 100_000_000)
    sesion_prueba.add(
        Anexo(
            licitacion_codigo="CON-DOCS",
            nombre="bases.pdf",
            hash_sha256="a" * 64,
            tamano_bytes=1024,
            ruta="x",
            origen="portal_publico",
        )
    )
    sesion_prueba.commit()

    html = cliente.get("/documentos/").text
    assert html.index("CON-DOCS") < html.index("SIN-DOCS")
