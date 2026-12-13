"""Pruebas de M4 - equipo, capacidad y caja.

Lo que se fija aqui es sobre todo lo que NO debe pasar: que esta tabla
guarde datos sensibles de la propia gente, que los nombres puedan llegar a
la IA, y que una lista vacia se confunda con "no hay nadie disponible".
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.modulos.m3_analisis.filtro import Criterio, evaluar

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


# --- Lo que no se guarda ----------------------------------------------------


def test_el_trabajador_no_tiene_donde_guardar_datos_sensibles():
    """Sin campo donde ponerlos, no hay descuido posible.

    Los costos de personal son de Gerencia (PRD seccion 3). Si no estan en
    esta tabla, no hay que proteger el acceso a esta pantalla.
    """
    from backend.modulos.m4_pipeline.models import Trabajador

    columnas = set(Trabajador.__table__.columns.keys())
    prohibidos = {
        "rut", "sueldo", "remuneracion", "salario", "direccion",
        "telefono", "email", "correo", "fecha_nacimiento",
    }
    assert not (columnas & prohibidos), (
        f"la tabla de trabajadores no debe tener estos campos: "
        f"{columnas & prohibidos}"
    )


def test_la_capacidad_viaja_como_numeros_y_no_como_nombres():
    """Regla dura n.1 del PRD: ningun dato de trabajadores va al LLM.

    El resto del sistema recibe la capacidad por el catalogo. Si ahi hubiera
    nombres, cualquier modulo podria pasarlos a un prompt sin saberlo.
    """
    from backend.modulos.m4_pipeline import services as m4
    from backend.modulos.m4_pipeline.jobs import _capacidad_del_equipo
    from backend.nucleo.db import sesion

    with sesion() as s:
        m4.agregar_trabajador(s, "Nombre Que No Debe Salir", "AFTO")
        s.commit()

    ficha = _capacidad_del_equipo("equipo")
    assert ficha is not None
    plano = repr(ficha.datos) + ficha.titulo
    assert "Nombre Que No Debe Salir" not in plano
    assert set(ficha.datos) >= {"total", "activos", "libres"}


# --- Falta de dato vs mala noticia ------------------------------------------


def test_sin_equipo_cargado_el_catalogo_no_dice_cero_libres():
    """Devolver "0 libres" haria que toda licitacion puntuara mal por un dato
    que nadie ha cargado todavia. No es lo mismo no tener gente que no
    haberlo dicho."""
    from backend.modulos.m4_pipeline.jobs import _capacidad_del_equipo

    assert _capacidad_del_equipo("equipo") is None


def test_la_caja_en_cero_es_sin_configurar_no_sin_plata():
    from backend.modulos.m4_pipeline import services as m4
    from backend.modulos.m4_pipeline.jobs import _capacidad_del_equipo
    from backend.nucleo.db import sesion

    with sesion() as s:
        m4.agregar_trabajador(s, "Alguien", "AFTO")
        m4.guardar_caja(s, 0)
        s.commit()

    ficha = _capacidad_del_equipo("equipo")
    assert ficha is not None
    assert ficha.datos["caja_disponible"] is None

    criterios = [Criterio("caja", "Caja", 100, "caja")]
    r = evaluar(criterios, {"caja_disponible": None, "monto": 100_000_000})
    assert r.notas[0].nota is None
    assert r.notas[0].origen == "sin_dato"


# --- La aritmetica de la capacidad ------------------------------------------


@pytest.mark.parametrize(
    ("libres", "necesita", "esperado"),
    [
        (0, 1, 0.0),    # nadie: es un no
        (1, 1, 70.0),   # lo justo: se puede, sin colchon
        (2, 1, 100.0),  # el doble: holgado
        (1, 2, 25.0),   # por debajo de lo que pide
    ],
)
def test_la_nota_de_capacidad_distingue_se_puede_de_no_se_puede(
    libres, necesita, esperado
):
    criterios = [Criterio("capacidad", "Capacidad", 100, "capacidad",
                          {"necesita": necesita})]
    r = evaluar(criterios, {"personas_libres": libres, "personas_activas": 6})
    assert r.notas[0].nota == esperado


def test_quien_esta_asignado_sigue_activo_pero_no_libre(sesion_prueba):
    from backend.modulos.m4_pipeline import services as m4

    t = m4.agregar_trabajador(sesion_prueba, "Ocupado", "AFTO")
    m4.agregar_trabajador(sesion_prueba, "Disponible", "AFTO")
    m4.cambiar_estado(sesion_prueba, t.id, asignado=True)

    c = m4.capacidad(sesion_prueba)
    assert (c.total, c.activos, c.libres) == (2, 2, 1)


def test_dar_de_baja_quita_del_conteo_de_activos(sesion_prueba):
    from backend.modulos.m4_pipeline import services as m4

    t = m4.agregar_trabajador(sesion_prueba, "De baja", "AFTO")
    m4.cambiar_estado(sesion_prueba, t.id, activo=False)

    c = m4.capacidad(sesion_prueba)
    assert (c.activos, c.libres) == (0, 0)


def test_no_se_puede_agregar_a_alguien_sin_nombre(sesion_prueba):
    from backend.modulos.m4_pipeline import services as m4

    with pytest.raises(ValueError):
        m4.agregar_trabajador(sesion_prueba, "   ")


# --- Auditoria --------------------------------------------------------------


def test_cada_cambio_del_equipo_queda_auditado(sesion_prueba):
    from sqlalchemy import select

    from backend.modulos.m4_pipeline import services as m4
    from backend.nucleo.auditoria import RegistroAuditoria

    t = m4.agregar_trabajador(sesion_prueba, "Auditado", "AFTO")
    m4.cambiar_estado(sesion_prueba, t.id, asignado=True)
    m4.guardar_caja(sesion_prueba, 50_000_000, 2, "simulada")
    sesion_prueba.flush()

    acciones = {
        r.accion
        for r in sesion_prueba.execute(
            select(RegistroAuditoria).where(
                RegistroAuditoria.modulo == "m4_pipeline"
            )
        ).scalars()
    }
    assert {"agregar_trabajador", "cambiar_trabajador", "guardar_caja"} <= acciones


# --- La pantalla ------------------------------------------------------------


def test_la_pantalla_del_equipo_funciona_vacia(cliente):
    r = cliente.get("/pipeline/")
    assert r.status_code == 200
    assert "Todavía no hay nadie cargado" in r.text


def test_los_botones_del_equipo_hacen_lo_que_dicen(cliente):
    import re

    cliente.post("/pipeline/agregar", data={"nombre": "Fulano", "rol": "AFTO"})
    assert "Fulano" in cliente.get("/pipeline/").text

    ident = re.search(
        r'action="/pipeline/(\d+)/estado"', cliente.get("/pipeline/").text
    ).group(1)

    cliente.post(f"/pipeline/{ident}/estado",
                 data={"campo": "asignado", "valor": "1"})
    assert "en un contrato" in cliente.get("/pipeline/").text

    cliente.post(f"/pipeline/{ident}/quitar")
    assert "Fulano" not in cliente.get("/pipeline/").text


def test_la_caja_se_guarda_desde_la_pantalla(cliente, sesion_prueba):
    from backend.modulos.m4_pipeline import services as m4

    cliente.post("/pipeline/caja",
                 data={"monto": "75000000", "meses_sin_cobrar": "3"})
    sesion_prueba.expire_all()
    assert m4.caja(sesion_prueba).monto == 75_000_000
