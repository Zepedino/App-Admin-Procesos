"""Pruebas del conector con la ficha pública (RF-2.3).

Lo que se fija aquí no es cosmético: son las reglas que, si alguien las
"simplifica" más adelante, convierten el conector en un scraper que se
disfraza de persona o que manda datos de funcionarios a un tercero.
"""

from __future__ import annotations

import pytest

from backend.conectores.portal import obtener_portal, reiniciar_portal
from backend.conectores.portal.base import (
    EstadoConsulta,
    FichaPortal,
    PortalProvider,
    anonimizar_ficha,
)
from backend.conectores.portal.navegador import NavegadorPortal
from backend.nucleo.config import obtener_config

# --- Anonimizacion: lo que no puede quedar guardado -----------------------


def test_quita_nombre_y_correo_de_los_responsables():
    """La ficha publica trae nombre y correo de funcionarios. No se guardan."""
    crudo = (
        "Plazos de pago:\t30 dias contra la recepcion conforme\n"
        "Nombre de responsable de pago:\tNOMBRE DE PRUEBA INVENTADO\n"
        "e-mail de responsable de pago:\tresponsable@ejemplo.invalid\n"
        "Telefono de responsable del contrato:\t56-61-2712345\n"
    )
    salida, recortes = anonimizar_ficha(crudo)

    assert "NOMBRE DE PRUEBA" not in salida
    assert "responsable@ejemplo.invalid" not in salida
    assert "56-61-2712345" not in salida
    assert recortes >= 3
    # Lo util sobrevive intacto.
    assert "30 dias contra la recepcion conforme" in salida


def test_conserva_el_rut_del_organismo_y_enmascara_el_de_una_persona():
    """El RUT del comprador identifica a la contraparte: ese se queda."""
    salida, _ = anonimizar_ficha("Organismo 61.824.000-2 y persona 12.345.678-9")

    assert "61.824.000-2" in salida, "se borro el RUT del organismo"
    assert "12.345.678-9" not in salida, "quedo el RUT de una persona"


@pytest.mark.parametrize(
    "rut,debe_quedar",
    [
        ("61.824.000-2", True),   # organismo del Estado
        ("76.123.456-K", True),   # empresa
        ("12.345.678-9", False),  # persona
        ("5.678.901-2", False),   # persona, RUT antiguo
    ],
)
def test_tramos_de_rut(rut, debe_quedar):
    salida, _ = anonimizar_ficha(f"R.U.T.:\t{rut}")
    assert (rut in salida) is debe_quedar


def test_cualquier_correo_suelto_tambien_se_recorta():
    """Lista negra de etiquetas no basta: el portal puede mover el campo."""
    salida, recortes = anonimizar_ficha("Consultas a persona@ejemplo.invalid por favor")
    assert "persona@ejemplo.invalid" not in salida
    assert recortes == 1


# --- Politica RF-2.3 ------------------------------------------------------


def test_el_user_agent_se_identifica_y_no_finge_ser_un_navegador(monkeypatch):
    """Disfrazarse de Chrome seria evasion, y RF-2.3 lo prohibe."""
    from backend.nucleo.config import obtener_config

    monkeypatch.setenv("SCRAPER_CONTACTO_EMAIL", "contacto@ejemplo.invalid")
    obtener_config.cache_clear()
    try:
        ua = obtener_config().scraper.user_agent_completo
        assert "sgl-ito-serviu" in ua
        assert "contacto@ejemplo.invalid" in ua
        for finge in ("Mozilla", "Chrome", "Safari", "AppleWebKit", "Edg/"):
            assert finge not in ua, f"el user-agent finge ser un navegador: {finge}"
    finally:
        obtener_config.cache_clear()


def test_apagado_no_consulta_y_dice_como_encenderlo(monkeypatch):
    """Apagado es configuracion, no un error: debe explicarse, no fallar."""
    monkeypatch.setenv("SCRAPER_HABILITADO", "false")
    obtener_config.cache_clear()
    reiniciar_portal()
    try:
        ficha = NavegadorPortal().obtener_ficha("1234-5-LP26")
        assert ficha.estado is EstadoConsulta.DESHABILITADO
        assert "SCRAPER_HABILITADO" in (ficha.mensaje or "")
        assert ficha.texto is None
    finally:
        obtener_config.cache_clear()
        reiniciar_portal()


def test_respeta_el_tope_diario(monkeypatch):
    """El tope es politica del proyecto: no se consulta mas alla de el."""
    monkeypatch.setenv("SCRAPER_HABILITADO", "true")
    monkeypatch.setenv("SCRAPER_MAX_LICITACIONES_DIA", "2")
    monkeypatch.setenv("SCRAPER_DELAY_SEG", "0")
    obtener_config.cache_clear()
    try:
        portal = NavegadorPortal()
        assert portal._consumir_cupo("a") is None
        assert portal._consumir_cupo("b") is None
        mensaje = portal._consumir_cupo("c")
        assert mensaje is not None
        assert "tope" in mensaje.lower()
    finally:
        obtener_config.cache_clear()


def test_el_403_no_se_reintenta_con_otra_identidad():
    """El portal reserva los anexos a una persona. Eso se informa, no se rodea.

    Si alguien agrega un reintento con user-agent distinto, este test no lo
    detecta solo: lo que fija es que el estado exista y viaje al usuario con
    su explicacion, para que la respuesta del portal sea visible.
    """
    ficha = FichaPortal(
        codigo="1234-5-LP26",
        estado=EstadoConsulta.ANEXOS_BLOQUEADOS,
        url_ficha="https://www.mercadopublico.cl/x",
        mensaje="403",
    )
    assert ficha.estado.etiqueta.startswith("El portal reserva")
    assert ficha.texto is None


# --- Contrato -------------------------------------------------------------


def test_el_conector_cumple_el_contrato():
    portal = obtener_portal()
    assert isinstance(portal, PortalProvider)
    assert hasattr(portal, "obtener_ficha")
    assert hasattr(portal, "disponible")


def test_fallar_visiblemente_nunca_en_silencio(monkeypatch):
    """Un fallo del navegador vuelve como estado ERROR con su causa."""
    monkeypatch.setenv("SCRAPER_HABILITADO", "true")
    monkeypatch.setenv("SCRAPER_DELAY_SEG", "0")
    obtener_config.cache_clear()
    try:
        portal = NavegadorPortal()
        monkeypatch.setattr(
            portal, "_leer", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        )
        ficha = portal.obtener_ficha("1234-5-LP26")
        assert ficha.estado is EstadoConsulta.ERROR
        assert "boom" in (ficha.mensaje or "")
    finally:
        obtener_config.cache_clear()


# --- Descarga de anexos (decision 0008) -----------------------------------


def test_nunca_se_usa_el_boton_de_descarga_masiva():
    """Ese boton exige resolver un captcha. El de cada fila no exige nada.

    Si alguien "optimiza" la descarga apuntando al boton masivo, el sistema
    quedaria obligado a resolver un captcha para funcionar. Este test fija el
    selector para que ese cambio no pase inadvertido.
    """
    from backend.conectores.portal.navegador import _BOTON_FILA

    # Los botones de fila viven en la grilla y terminan en _search.
    assert "DWNL_grdId_" in _BOTON_FILA
    assert _BOTON_FILA.endswith("_search']")
    # El boton masivo es DWNL$ctl11 y su caja de captcha DWNL$ctl10.
    for masivo in ("ctl11", "ctl10", "Captcha"):
        assert masivo not in _BOTON_FILA


def test_el_403_devuelve_ritmo_y_no_reintenta(monkeypatch):
    """Un 403 es una senal sobre el ritmo, no un obstaculo que rodear."""
    from backend.conectores.portal.base import EstadoConsulta as E

    assert E.RITMO.etiqueta.lower().startswith("el portal pidió bajar el ritmo")


def test_descarga_apagada_explica_como_encenderla(monkeypatch):
    monkeypatch.setenv("SCRAPER_HABILITADO", "false")
    obtener_config.cache_clear()
    try:
        r = NavegadorPortal().descargar_anexos("1234-5-LP26")
        assert r.estado is EstadoConsulta.DESHABILITADO
        assert "SCRAPER_HABILITADO" in (r.mensaje or "")
        assert r.descargados == 0
    finally:
        obtener_config.cache_clear()


def test_la_descarga_tambien_falla_visiblemente(monkeypatch):
    monkeypatch.setenv("SCRAPER_HABILITADO", "true")
    monkeypatch.setenv("SCRAPER_DELAY_SEG", "0")
    obtener_config.cache_clear()
    try:
        portal = NavegadorPortal()
        monkeypatch.setattr(
            portal, "_bajar", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("pum"))
        )
        r = portal.descargar_anexos("1234-5-LP26")
        assert r.estado is EstadoConsulta.ERROR
        assert "pum" in (r.mensaje or "")
    finally:
        obtener_config.cache_clear()


def test_la_descarga_respeta_el_tope_diario(monkeypatch):
    monkeypatch.setenv("SCRAPER_HABILITADO", "true")
    monkeypatch.setenv("SCRAPER_MAX_LICITACIONES_DIA", "1")
    monkeypatch.setenv("SCRAPER_DELAY_SEG", "0")
    obtener_config.cache_clear()
    try:
        portal = NavegadorPortal()
        monkeypatch.setattr(portal, "_bajar", lambda *a, **k: _vacio())
        assert portal.descargar_anexos("a").estado is not EstadoConsulta.ERROR
        segunda = portal.descargar_anexos("b")
        assert segunda.estado is EstadoConsulta.ERROR
        assert "tope" in (segunda.mensaje or "").lower()
    finally:
        obtener_config.cache_clear()


def _vacio():
    from backend.conectores.portal.base import ResultadoDescarga

    return ResultadoDescarga(codigo="a", estado=EstadoConsulta.OK)


# --- Cuadro de ofertas ------------------------------------------------------


def test_el_cuadro_sabe_cuando_hay_itemizado_de_verdad():
    from backend.conectores.portal import Comparativa, EstadoConsulta, LineaPortal

    una = Comparativa(
        codigo="x", estado=EstadoConsulta.OK, lineas=(LineaPortal(numero=1),)
    )
    assert una.itemizada is False

    varias = Comparativa(
        codigo="x",
        estado=EstadoConsulta.OK,
        lineas=(LineaPortal(numero=1), LineaPortal(numero=2)),
    )
    assert varias.itemizada is True


def test_el_cuadro_no_lleva_rut_en_su_contrato():
    """El RUT se descarta dentro del conector y no cruza su borde.

    Muchos oferentes del rubro son personas naturales. Si `OfertaPortal`
    tuviera un campo de RUT, tarde o temprano alguien lo llenaria.
    """
    from backend.conectores.portal import OfertaPortal

    campos = set(OfertaPortal.__dataclass_fields__)
    assert not {c for c in campos if "rut" in c.lower() or "run" in c.lower()}
    assert "proveedor" in campos, "el nombre si se guarda: sin el no se compara"
