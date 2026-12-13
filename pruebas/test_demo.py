"""Pruebas de los datos de demostracion.

Este archivo SE VERSIONA, asi que lo que se fija aqui es sobre todo lo que no
debe acabar en el repositorio: RUT de personas, nombres de oferentes que son
personas naturales, secretos. Y que una instalacion nueva abra con contenido
en cada pantalla, que es para lo que existe.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from backend.nucleo.demo import (
    anonimizar_profundo,
    enmascarar_ruts,
    es_empresa,
    seudonimos_de_personas,
)

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO = RAIZ / "datos_demo" / "licitaciones_demo.json"

RE_RUT = re.compile(r"\b(\d{1,2})\.\d{3}\.\d{3}-[\dkK]\b")


@pytest.fixture(scope="module")
def texto_demo() -> str:
    if not ARCHIVO.exists():
        pytest.skip("no hay datos de demostracion exportados")
    return ARCHIVO.read_text(encoding="utf-8")


# --- Lo que no puede estar en el repositorio --------------------------------


def test_el_archivo_de_demo_no_trae_rut_de_personas(texto_demo):
    """Los RUT de organismos del Estado SI se conservan: identifican a la
    contraparte institucional. Los de personas naturales, nunca.

    En Chile los RUT institucionales estan sobre los 50 millones; los de
    personas naturales, por debajo.
    """
    de_persona = [
        m.group(0) for m in RE_RUT.finditer(texto_demo) if int(m.group(1)) < 50
    ]
    assert not de_persona, f"RUT en rango de persona natural: {de_persona[:5]}"


def test_el_archivo_de_demo_no_trae_secretos(texto_demo):
    for aguja in ("MP_TICKET=", "GEMINI_API_KEY=", "AIza", "@gmail.com"):
        assert aguja not in texto_demo, f"aparece {aguja!r} en los datos de demo"


def test_los_oferentes_personas_salen_como_seudonimo(texto_demo):
    """Si el archivo trae ofertas, sus oferentes deben ser empresas o
    seudonimos. Un nombre de persona natural ahi no aporta nada a una
    demostracion y el archivo se versiona."""
    datos = json.loads(texto_demo)
    ofertas = (datos.get("aportes", {}).get("analisis", {})
               .get("ofertas_evaluadas") or [])
    if not ofertas:
        pytest.skip("el archivo no trae ofertas evaluadas")
    for o in ofertas:
        nombre = o["nombre"]
        assert nombre.startswith("Oferente ") or es_empresa(nombre), (
            f"oferente sin anonimizar: {nombre!r}"
        )


# --- La anonimizacion ------------------------------------------------------


def test_una_empresa_conserva_su_nombre():
    """El nombre de una empresa es informacion institucional. Borrarlo haria
    inservible la pantalla de competencia."""
    seudonimos = seudonimos_de_personas(
        ["CONSULTORA ITO LIMITADA", "Pedro Gonzalez Soto"]
    )
    texto = "Compitieron CONSULTORA ITO LIMITADA y Pedro Gonzalez Soto"
    salida = anonimizar_profundo(texto, seudonimos)
    assert "CONSULTORA ITO LIMITADA" in salida
    assert "Pedro" not in salida


def test_el_mismo_oferente_escrito_distinto_recibe_un_solo_seudonimo():
    """El portal escribe "GONZALO ANDRES ..." y el acta "Gonzalo A.". Si se
    tratan como dos personas, la pantalla de competencia parece tener cuatro
    competidores donde hay dos."""
    seudonimos = seudonimos_de_personas(
        ["GONZALO ANDRES QUINONES PALACIOS", "Gonzalo A."]
    )
    assert len(seudonimos) == 1


def test_el_seudonimo_no_se_come_las_palabras_que_siguen():
    """Un patron demasiado ancho dejaria frases ilegibles: el texto de la
    demo tiene que seguir leyendose."""
    seudonimos = seudonimos_de_personas(["Gonzalo Perez"])
    salida = anonimizar_profundo("Gonzalo oferto mas barato", seudonimos)
    assert salida == "Oferente A oferto mas barato"


def test_la_anonimizacion_entra_en_las_columnas_json():
    """El cuadro de ofertas guarda el proveedor DENTRO de una estructura. Si
    solo se limpiara el texto de superficie, el nombre viajaria igual."""
    seudonimos = seudonimos_de_personas(["Gonzalo Perez"])
    nodo = {"ofertas": [{"proveedor": "Gonzalo P.", "total": 100}]}
    salida = anonimizar_profundo(nodo, seudonimos)
    assert "Gonzalo" not in json.dumps(salida, ensure_ascii=False)
    assert salida["ofertas"][0]["total"] == 100


def test_los_rut_se_enmascaran_con_y_sin_puntos():
    assert "12.345.678-9" not in enmascarar_ruts("RUT 12.345.678-9")
    assert "12345678-9" not in enmascarar_ruts("RUT 12345678-9")


# --- Que cada modulo pueda aportar sin tocar el nucleo ---------------------


def test_cada_modulo_registra_su_propio_aporte():
    """M1 no puede importar las tablas de M3 ni de M4. Si el registro
    desaparece, la demo volveria a traer solo licitaciones y las demas
    pantallas abririan vacias."""
    from backend.app import crear_app
    from backend.nucleo.demo import nombres_registrados

    crear_app(iniciar_planificador=False)
    registrados = nombres_registrados()
    assert "analisis" in registrados
    assert "equipo" in registrados
