"""Tests de M2 - recepcion de archivos y extraccion de texto."""

from __future__ import annotations

import io

import pytest
from sqlalchemy import select

from backend.nucleo.db import sesion

pytestmark = pytest.mark.usefixtures("bd")


def _pdf(paginas: list[str]) -> bytes:
    """PDF con texto de verdad, para probar la extraccion y los marcadores."""
    pytest.importorskip("reportlab", reason="solo para generar PDF de prueba")
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for texto in paginas:
        c.drawString(70, 790, texto)
        c.showPage()
    c.save()
    return buf.getvalue()


# --- Clasificacion -----------------------------------------------------------


@pytest.mark.parametrize(
    "nombre,esperado",
    [
        ("02 Bases Administrativas Especiales.pdf", "bases_administrativas"),
        ("BASES_ADMINISTRATIVAS_GENERALES_2026.pdf", "bases_administrativas"),
        ("Especificaciones Tecnicas EETT.pdf", "bases_tecnicas"),
        ("3 Formulario_Economico_N1.xlsx", "formulario"),
        ("Respuesta a consultas 05-11.pdf", "aclaracion"),
        ("624_REX_3DF-0-s.pdf", "resolucion"),
        ("13 Anexo A Instructivo de Uso.pdf", "anexo"),
        ("archivo_cualquiera.zip", "otro"),
    ],
)
def test_clasifica_por_el_nombre(nombre, esperado):
    """Los organismos nombran los archivos como quieren; esto es una ayuda,
    no un dictamen, y por eso el campo es editable en la ficha."""
    from backend.modulos.m2_documentos.services import clasificar

    assert str(clasificar(nombre)) == esperado


# --- Extraccion --------------------------------------------------------------


def test_extrae_texto_con_marcador_de_pagina():
    """La regla dura de IA exige poder decir de que pagina salio cada dato.

    Sin el marcador no se puede cumplir, asi que esto no es cosmetico.
    """
    from backend.modulos.m2_documentos.services import extraer_texto

    datos = _pdf(["Monto disponible: $48.500.000", "Visita a terreno OBLIGATORIA"])
    texto, paginas, estado, error = extraer_texto(datos, ".pdf")

    assert estado == "extraido", error
    assert paginas == 2
    assert "48.500.000" in texto
    assert "OBLIGATORIA" in texto
    assert "--- pagina 1 ---" in texto
    assert "--- pagina 2 ---" in texto


def test_pdf_escaneado_se_distingue_de_un_error():
    """Un PDF sin texto no es un fallo: es un escaneo que necesita OCR.

    Confundirlos haria que la pantalla dijera 'error' donde deberia decir
    'hace falta OCR', y nadie sabria que el archivo esta bien.
    """
    from pypdf import PdfWriter

    from backend.modulos.m2_documentos.services import extraer_texto

    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    b = io.BytesIO()
    w.write(b)

    _, paginas, estado, error = extraer_texto(b.getvalue(), ".pdf")
    assert estado == "sin_texto"
    assert error == ""
    assert paginas == 1


def test_un_archivo_ilegible_no_impide_guardarlo():
    from backend.modulos.m2_documentos.services import extraer_texto

    _, _, estado, error = extraer_texto(b"esto no es un pdf", ".pdf")
    assert estado == "error"
    assert error


def test_formatos_sin_texto_no_son_error():
    from backend.modulos.m2_documentos.services import extraer_texto

    _, _, estado, _ = extraer_texto(b"\x00\x01", ".xlsx")
    assert estado == "no_aplica"


# --- Alta y versionado -------------------------------------------------------


def test_mismo_contenido_no_duplica_y_contenido_nuevo_marca_adenda():
    """RF-2.4: si un anexo cambia de hash es, casi siempre, una adenda."""
    from backend.modulos.m2_documentos.models import Anexo
    from backend.modulos.m2_documentos.services import guardar_archivo

    datos = _pdf(["Bases originales"])
    cambiado = _pdf(["Bases modificadas por adenda"])
    nombre = "02 Bases Administrativas.pdf"

    with sesion() as s:
        primero = guardar_archivo(s, "1111-1-LE26", nombre, datos)
    assert primero.es_nuevo and not primero.duplicado

    with sesion() as s:
        repetido = guardar_archivo(s, "1111-1-LE26", nombre, datos)
    assert repetido.duplicado, "el mismo contenido no debe crear version nueva"

    with sesion() as s:
        adenda = guardar_archivo(s, "1111-1-LE26", nombre, cambiado)
    assert adenda.es_nueva_version

    with sesion() as s:
        anexos = s.execute(
            select(Anexo).where(Anexo.licitacion_codigo == "1111-1-LE26")
        ).scalars().all()
        assert len(anexos) == 1, "debe ser el mismo anexo con otra version"
        assert anexos[0].version == 2
        assert anexos[0].reemplaza_hash
        assert anexos[0].hash_sha256 != anexos[0].reemplaza_hash


def test_rechaza_lo_que_no_debe_entrar():
    """Una lista blanca de extensiones evita que acabe un ejecutable en la
    carpeta de documentos de la empresa."""
    from backend.modulos.m2_documentos.services import guardar_archivo

    with sesion() as s:
        assert "no esta permitida" in guardar_archivo(
            s, "1111-1-LE26", "virus.exe", b"MZ").error
        assert "vacio" in guardar_archivo(s, "1111-1-LE26", "vacio.pdf", b"").error
        assert "nombre" in guardar_archivo(s, "1111-1-LE26", "", b"x").error


def test_resumen_cuenta_lo_que_la_ficha_muestra():
    from backend.modulos.m2_documentos.services import guardar_archivo, resumen_de

    with sesion() as s:
        guardar_archivo(s, "2222-2-LE26", "bases.pdf", _pdf(["Monto $1.000.000"]))
        guardar_archivo(s, "2222-2-LE26", "planos.zip", b"PK\x03\x04datos")

    with sesion() as s:
        r = resumen_de(s, "2222-2-LE26")
    assert r["total"] == 2
    assert r["con_texto"] == 1
    assert r["palabras"] > 0


def test_texto_completo_lleva_el_nombre_del_documento():
    """Sin saber de que archivo salio un dato no se puede mostrar su fuente,
    que es justo lo que exige la regla dura de IA."""
    from backend.modulos.m2_documentos.services import guardar_archivo, texto_completo

    with sesion() as s:
        guardar_archivo(s, "3333-3-LE26", "bases admin.pdf", _pdf(["Monto $500.000"]))
        guardar_archivo(s, "3333-3-LE26", "tecnicas.pdf", _pdf(["Plazo 180 dias"]))

    with sesion() as s:
        todo = texto_completo(s, "3333-3-LE26")
    assert "bases admin.pdf" in todo
    assert "tecnicas.pdf" in todo
    assert "500.000" in todo and "180 dias" in todo
