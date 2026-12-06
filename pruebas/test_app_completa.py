"""Recorrido completo de la aplicacion.

No comprueba logica de negocio —de eso van los otros archivos— sino que la
aplicacion SIRVA: que cada pantalla responda, que cada boton haga lo que dice,
y que lo que se guarda quede guardado.

Es el test que evita prometer algo que al pulsarlo no pasa nada.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.nucleo.db import sesion

pytestmark = pytest.mark.usefixtures("bd")


@pytest.fixture
def cliente():
    from backend.app import crear_app

    app = crear_app(iniciar_planificador=False)
    with TestClient(app) as c:
        yield c


def _pdf(lineas: list[str]) -> bytes:
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for linea in lineas:
        c.drawString(70, 790, linea)
        c.showPage()
    c.save()
    return buf.getvalue()


# --- Todas las pantallas responden -------------------------------------------


@pytest.mark.parametrize(
    "ruta",
    [
        "/", "/salud",
        "/radar/", "/radar/licitaciones", "/radar/perfiles",
        "/radar/organismos", "/radar/sincronizaciones",
        "/procesos/", "/procesos/revision-semanal",
        "/analisis/",
        "/sistema/modulos", "/sistema/jobs", "/sistema/auditoria",
    ],
)
def test_cada_pantalla_responde(cliente, ruta):
    r = cliente.get(ruta)
    assert r.status_code == 200, f"{ruta} devolvio {r.status_code}"


def test_las_pantallas_de_una_licitacion_responden(cliente):
    """Incluso una que no existe: la app no puede romperse por eso."""
    for ruta in ("/documentos/NO-EXISTE-1", "/analisis/NO-EXISTE-1"):
        assert cliente.get(ruta).status_code == 200, ruta


# --- Los botones hacen lo que dicen ------------------------------------------


def test_subir_documento_guarda_y_se_puede_descargar(cliente):
    """El ciclo entero: subir, verlo listado, abrirlo, y leer su texto."""
    from backend.modulos.m2_documentos.models import Anexo

    datos = _pdf(["BASES ADMINISTRATIVAS", "Monto disponible: $10.000.000"])
    r = cliente.post(
        "/documentos/5555-1-LE26/subir",
        files=[("archivos", ("bases.pdf", datos, "application/pdf"))],
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "guardados=1" in r.headers["location"]

    with sesion() as s:
        anexo = s.execute(
            select(Anexo).where(Anexo.licitacion_codigo == "5555-1-LE26")
        ).scalar_one()
        assert anexo.tiene_texto, "el texto deberia haberse extraido al subir"
        anexo_id = anexo.id

    # Aparece listado
    pagina = cliente.get("/documentos/5555-1-LE26")
    assert "bases.pdf" in pagina.text

    # Se puede abrir el archivo guardado
    archivo = cliente.get(f"/documentos/5555-1-LE26/archivo/{anexo_id}")
    assert archivo.status_code == 200
    assert archivo.content == datos, "lo descargado debe ser idéntico a lo subido"

    # Y ver su texto
    texto = cliente.get(f"/documentos/5555-1-LE26/texto/{anexo_id}")
    assert texto.status_code == 200
    assert "10.000.000" in texto.text


def test_cambiar_el_tipo_de_un_documento_se_guarda(cliente):
    from backend.modulos.m2_documentos.models import Anexo

    cliente.post(
        "/documentos/5556-1-LE26/subir",
        files=[("archivos", ("algo.pdf", _pdf(["x"]), "application/pdf"))],
    )
    with sesion() as s:
        anexo_id = s.execute(
            select(Anexo).where(Anexo.licitacion_codigo == "5556-1-LE26")
        ).scalar_one().id

    cliente.post(
        f"/documentos/5556-1-LE26/archivo/{anexo_id}/tipo",
        data={"tipo": "bases_tecnicas"}, follow_redirects=False,
    )
    with sesion() as s:
        assert s.get(Anexo, anexo_id).tipo == "bases_tecnicas"


def test_eliminar_documento_lo_quita(cliente):
    from backend.modulos.m2_documentos.models import Anexo

    cliente.post(
        "/documentos/5557-1-LE26/subir",
        files=[("archivos", ("x.pdf", _pdf(["y"]), "application/pdf"))],
    )
    with sesion() as s:
        anexo_id = s.execute(
            select(Anexo).where(Anexo.licitacion_codigo == "5557-1-LE26")
        ).scalar_one().id

    cliente.post(f"/documentos/5557-1-LE26/archivo/{anexo_id}/eliminar",
                 follow_redirects=False)
    with sesion() as s:
        assert s.get(Anexo, anexo_id) is None


def test_una_licitacion_con_documentos_aparece_para_analizar(cliente):
    """Si no sale aquí, el usuario no puede llegar al análisis ni al chat."""
    cliente.post(
        "/documentos/5558-1-LE26/subir",
        files=[("archivos", ("bases.pdf", _pdf(["Monto $1"]), "application/pdf"))],
    )
    pagina = cliente.get("/analisis/")
    assert "5558-1-LE26" in pagina.text


def test_el_chat_sin_documentos_explica_en_vez_de_fallar(cliente):
    """Un mensaje claro vale más que un error: el usuario tiene que saber
    que le falta cargar las bases."""
    from backend.modulos.m3_analisis.models import MensajeChat

    r = cliente.post("/analisis/5559-1-LE26/preguntar",
                     data={"pregunta": "¿cuál es el monto?"},
                     follow_redirects=False)
    assert r.status_code == 303

    with sesion() as s:
        m = s.execute(
            select(MensajeChat).where(MensajeChat.licitacion_codigo == "5559-1-LE26")
        ).scalar_one()
        assert m.error and "documentos" in m.error.lower()


def test_descartar_una_licitacion_exige_motivo(cliente):
    """RF-1.5: sin motivo tipificado el descarte no sirve para analizar nada."""
    from backend.conectores.mercado_publico.base import LicitacionDetalle
    from backend.modulos.m1_radar.models import EstadoSeguimiento, Licitacion
    from backend.modulos.m1_radar.services import guardar_detalle

    crudo = {
        "CodigoExterno": "6660-1-LE26", "Nombre": "Inspeccion tecnica",
        "CodigoEstado": 5, "Tipo": "LE",
        "Comprador": {"CodigoOrganismo": "1", "NombreOrganismo": "X"},
        "Fechas": {"FechaCierre": "2027-01-01T15:00:00"},
        "Items": {"Cantidad": 0, "Listado": []},
    }
    with sesion() as s:
        guardar_detalle(s, LicitacionDetalle.desde_api(crudo))

    # "Otro" sin explicación debe rechazarse
    r = cliente.post("/radar/licitaciones/6660-1-LE26/descartar",
                     data={"motivo": "otro", "detalle_texto": ""})
    assert r.status_code == 400

    # Con motivo válido, se guarda
    cliente.post("/radar/licitaciones/6660-1-LE26/descartar",
                 data={"motivo": "monto_insuficiente", "detalle_texto": ""},
                 follow_redirects=False)
    with sesion() as s:
        lic = s.execute(
            select(Licitacion).where(Licitacion.codigo == "6660-1-LE26")
        ).scalar_one()
        assert lic.estado_seguimiento == EstadoSeguimiento.DESCARTADA
        assert lic.motivo_descarte == "monto_insuficiente"


def test_marcar_interesa_cambia_el_estado(cliente):
    from backend.conectores.mercado_publico.base import LicitacionDetalle
    from backend.modulos.m1_radar.models import EstadoSeguimiento, Licitacion
    from backend.modulos.m1_radar.services import guardar_detalle

    crudo = {
        "CodigoExterno": "6661-1-LE26", "Nombre": "Inspeccion tecnica",
        "CodigoEstado": 5, "Tipo": "LE",
        "Comprador": {"CodigoOrganismo": "1", "NombreOrganismo": "X"},
        "Fechas": {"FechaCierre": "2027-01-01T15:00:00"},
        "Items": {"Cantidad": 0, "Listado": []},
    }
    with sesion() as s:
        guardar_detalle(s, LicitacionDetalle.desde_api(crudo))

    cliente.post("/radar/licitaciones/6661-1-LE26/interesa", follow_redirects=False)
    with sesion() as s:
        lic = s.execute(
            select(Licitacion).where(Licitacion.codigo == "6661-1-LE26")
        ).scalar_one()
        assert lic.estado_seguimiento == EstadoSeguimiento.INTERESA


def test_guardar_un_perfil_de_interes_se_persiste(cliente):
    from backend.modulos.m1_radar.models import PerfilInteres

    with sesion() as s:
        s.add(PerfilInteres(nombre="prueba", activo=True,
                            palabras_clave=["a"], palabras_excluidas=[]))
    with sesion() as s:
        pid = s.execute(select(PerfilInteres)).scalars().first().id

    cliente.post(f"/radar/perfiles/{pid}", data={
        "nombre": "ITO y FTO", "activo": "true",
        "palabras_clave": "fiscalizacion tecnica\nITO",
        "palabras_excluidas": "suministro",
        "categorias_unspsc": "", "regiones": "", "tipos_licitacion": "",
        "monto_minimo": "", "monto_maximo": "", "umbral_interes": "0.5",
    }, follow_redirects=False)

    with sesion() as s:
        p = s.get(PerfilInteres, pid)
        assert p.nombre == "ITO y FTO"
        assert "fiscalizacion tecnica" in p.palabras_clave
        assert "suministro" in p.palabras_excluidas


def test_la_auditoria_registra_lo_que_pasa(cliente):
    """Si una acción no deja rastro, no se puede auditar nada."""
    from backend.nucleo.auditoria import RegistroAuditoria

    cliente.post(
        "/documentos/6662-1-LE26/subir",
        files=[("archivos", ("bases.pdf", _pdf(["z"]), "application/pdf"))],
    )
    with sesion() as s:
        assert s.execute(
            select(RegistroAuditoria).where(RegistroAuditoria.modulo == "m2_documentos")
        ).first() is not None


def test_el_estado_de_la_ia_se_refleja_en_pantalla(cliente):
    """Sin clave, la pantalla debe decirlo en vez de ofrecer botones muertos."""
    pagina = cliente.get("/analisis/")
    assert pagina.status_code == 200
    texto = pagina.text.lower()
    assert "gemini" in texto or "ia activa" in texto
