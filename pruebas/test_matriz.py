"""Pruebas de la matriz de decisión go/no-go (RF-3.4).

Lo que se fija aquí es la aritmética y, sobre todo, las dos reglas que hacen
que la nota sea honesta: un criterio sin dato no vale cero, y el score sugiere
pero no decide.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.modulos.m3_analisis.filtro import (
    Criterio,
    esta_en_pesos,
    evaluar,
    numero_chileno,
    pesos_cuadran,
)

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


def _matriz():
    return [
        Criterio("monto", "Monto", 50, "monto", {"minimo": 0, "ideal": 100}),
        Criterio("experiencia", "Experiencia", 50),
    ]


# --- La regla que más importa ----------------------------------------------


def test_un_criterio_sin_dato_no_vale_cero():
    """Un cero afirma «esto está mal». Faltar un dato no es eso.

    Sin esto, una licitación perfecta de la que todavía no se sabe el monto
    aparecería como mala, y el radar se dejaría de mirar en una semana.
    """
    r = evaluar(_matriz(), {"monto": 100})

    assert r.nota_final == 100.0, "la nota sale del peso que SI se pudo puntuar"
    assert r.cobertura == 50.0, "y declara que solo cubrió la mitad"
    assert [n.codigo for n in r.sin_dato] == ["experiencia"]


def test_sin_ningun_dato_no_inventa_una_nota():
    r = evaluar(_matriz(), {})
    assert r.nota_final is None
    assert r.recomendacion == "sin_datos"
    assert r.cobertura == 0.0


def test_una_nota_manual_pisa_a_la_automatica():
    """Regla 5 del PRD: la corrección humana manda y queda registrada."""
    r = evaluar(_matriz(), {"monto": 100}, {"monto": 20})
    nota = next(n for n in r.notas if n.codigo == "monto")
    assert nota.nota == 20
    assert nota.origen == "manual"


def test_la_nota_manual_se_recorta_al_rango():
    r = evaluar(_matriz(), {}, {"monto": 500})
    assert next(n for n in r.notas if n.codigo == "monto").nota == 100.0


def test_una_regla_inexistente_se_denuncia_en_vez_de_puntuar():
    r = evaluar([Criterio("x", "X", 100, "regla_que_no_existe")], {})
    assert r.notas[0].nota is None
    assert "no existe" in r.notas[0].explicacion


# --- Recomendación ----------------------------------------------------------


@pytest.mark.parametrize(
    ("monto", "esperado"),
    [(100, "conviene"), (50, "mirar"), (10, "no_conviene")],
)
def test_la_recomendacion_respeta_los_umbrales(monto, esperado):
    criterios = [Criterio("monto", "Monto", 100, "monto", {"minimo": 0, "ideal": 100})]
    r = evaluar(criterios, {"monto": monto})
    assert r.recomendacion == esperado


def test_senala_donde_se_cae_ordenado_por_peso_perdido():
    criterios = [
        Criterio("a", "Poco peso, nota pesima", 10),
        Criterio("b", "Mucho peso, nota mala", 60),
    ]
    r = evaluar(criterios, {}, {"a": 0, "b": 40})
    assert [n.codigo for n in r.debiles] == ["b", "a"]


# --- Reglas automáticas -----------------------------------------------------


def test_sin_fecha_de_cierre_no_se_puntua_el_tiempo():
    r = evaluar([Criterio("t", "Tiempo", 100, "dias_para_preparar")], {})
    assert r.notas[0].nota is None


def test_una_licitacion_cerrada_puntua_cero_y_lo_dice():
    r = evaluar(
        [Criterio("t", "Tiempo", 100, "dias_para_preparar")],
        {"dias_para_cierre": -3},
    )
    assert r.notas[0].nota == 0.0
    assert "cerró" in r.notas[0].explicacion


def test_los_reclamos_de_pago_bajan_la_nota():
    criterio = [Criterio("r", "Pago", 100, "reclamos_pago", {"tolera": 5})]
    limpio = evaluar(criterio, {"reclamos_pago_12m": 0}).notas[0]
    sucio = evaluar(criterio, {"reclamos_pago_12m": 7}).notas[0]
    assert limpio.nota == 100.0
    assert sucio.nota == 0.0


# --- Pesos ------------------------------------------------------------------


def test_avisa_si_los_pesos_no_suman_cien_en_vez_de_corregirlos_solo():
    """Normalizar por detrás haría que mover un peso cambiara todos los demás."""
    cuadran, total = pesos_cuadran([Criterio("a", "A", 30), Criterio("b", "B", 30)])
    assert cuadran is False
    assert total == 60.0


# --- Leer números del texto extraído ---------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("$452.173.913.-", 452173913.0),
        ("1.140 DÍAS", 1140.0),
        ("549,38 Unidades de Fomento", 549.38),
        ("por confirmar", None),
        ("", None),
    ],
)
def test_lee_numeros_en_formato_chileno(texto, esperado):
    assert numero_chileno(texto) == esperado


def test_distingue_un_monto_en_uf_de_uno_en_pesos():
    """Leer UF como pesos daría una cifra mil veces menor sin que nada avise."""
    assert esta_en_pesos("$452.173.913.-") is True
    assert esta_en_pesos("549,38 Unidades de Fomento") is False
    assert esta_en_pesos("UF 200") is False


# --- La decisión ------------------------------------------------------------


def test_no_se_puede_decidir_sin_motivo(sesion_prueba):
    """Una decisión sin motivo no se puede revisar después contra el resultado."""
    from backend.modulos.m3_analisis.services import decidir

    with pytest.raises(ValueError, match="por qué"):
        decidir(sesion_prueba, "1234-5-LP26", "postular", "   ")


def test_solo_se_puede_postular_o_descartar(sesion_prueba):
    from backend.modulos.m3_analisis.services import decidir

    with pytest.raises(ValueError):
        decidir(sesion_prueba, "1234-5-LP26", "quizas", "un motivo")


def test_la_decision_guarda_la_nota_del_momento(sesion_prueba):
    """Para poder contrastar después lo que se decidió con lo que pasó."""
    from backend.consola import _sembrar_matriz
    from backend.modulos.m3_analisis.services import decidir

    _sembrar_matriz(sesion_prueba)
    sesion_prueba.flush()

    d = decidir(sesion_prueba, "1234-5-LP26", "descartar", "monto muy bajo")
    assert d.decision == "descartar"
    assert d.decidida is True
    assert d.decidido_en is not None
    # Sin datos de la licitación la nota es None, y eso también se registra.
    assert d.cobertura_al_decidir == 0.0


def test_la_pantalla_de_la_matriz_responde(cliente):
    r = cliente.get("/analisis/matriz/criterios")
    assert r.status_code == 200
    assert "Matriz de decisión" in r.text


def test_la_matriz_inicial_cuadra_en_cien(sesion_prueba):
    """Si la semilla no cuadra, la app arranca mostrando un aviso de error."""
    from backend.consola import _sembrar_matriz
    from backend.modulos.m3_analisis.services import criterios_de, matriz_activa

    _sembrar_matriz(sesion_prueba)
    sesion_prueba.flush()

    m = matriz_activa(sesion_prueba)
    criterios = [
        Criterio(c.codigo, c.nombre, c.peso, c.regla)
        for c in criterios_de(sesion_prueba, m.id)
    ]
    cuadran, total = pesos_cuadran(criterios)
    assert cuadran, f"los pesos de la matriz inicial suman {total}"


# --- Como se muestra lo que escribe el modelo -------------------------------


def test_el_texto_del_modelo_se_escapa_antes_de_darle_formato():
    """El texto viene de un LLM que leyo documentos de terceros. Si se
    insertara como HTML, un PDF con una etiqueta dentro podria inyectar
    marcado en la pagina."""
    from backend.plantillas import texto_ia

    salida = str(texto_ia("Ojo: <script>alert(1)</script> y <img src=x onerror=y>"))
    assert "<script>" not in salida
    assert "&lt;script&gt;" in salida
    assert "onerror=y" not in salida or "&lt;img" in salida


def test_la_negrita_del_modelo_se_ve_como_negrita():
    """Gemini responde en Markdown. Hasta ahora los asteriscos salian
    literales en pantalla, y en una presentacion se nota."""
    from backend.plantillas import texto_ia

    salida = str(texto_ia("Adjudicada a **Oferente A** por **$452.173.913**"))
    assert "<strong>Oferente A</strong>" in salida
    assert "**" not in salida


def test_las_vinetas_del_modelo_se_ven_como_lista():
    from backend.plantillas import texto_ia

    salida = str(texto_ia("Puntajes:\n* Oferente A: 85,20\n* Oferente B: 67,50"))
    assert salida.count("<li>") == 2
    assert "<ul>" in salida and "</ul>" in salida


def test_un_texto_vacio_no_rompe_la_pantalla():
    from backend.plantillas import texto_ia

    assert str(texto_ia(None)) == ""
    assert str(texto_ia("")) == ""
