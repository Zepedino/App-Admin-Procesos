"""Comparacion profunda entre oferentes.

El puntaje total dice quien gano. Esto prueba lo que dice DONDE se gano y si
habia forma de darlo vuelta, que es lo que sirve para la proxima propuesta.
"""

from backend.modulos.m3_analisis import filtro

CRITERIOS = [
    {"codigo": "EP", "nombre": "EXPERIENCIA PROFESIONAL (EP)", "ponderacion": 15.0},
    {"codigo": "MPT", "nombre": "Metodologia y plan de trabajo", "ponderacion": 20.0},
    {"codigo": "POE", "nombre": "Precio oferta economica", "ponderacion": 10.0},
]


def _ofertas(**cambios):
    base = [
        {
            "nombre": "Oferente A",
            "adjudicado": True,
            "puntaje_total": 85.20,
            "monto_ofertado": 452_173_913,
            "puntajes": {"EP": 15.0, "MPT": 20.0, "POE": 9.95},
        },
        {
            "nombre": "Oferente B",
            "adjudicado": False,
            "puntaje_total": 67.50,
            "monto_ofertado": 450_000_000,
            "puntajes": {"EP": 2.25, "MPT": 20.0, "POE": 10.0},
        },
    ]
    base[1].update(cambios)
    return base


# --- Donde se decidio -------------------------------------------------------


def test_senala_el_criterio_donde_se_abrio_la_distancia():
    c = filtro.comparar(CRITERIOS, _ofertas())
    donde = c.donde_se_decidio
    assert donde[0].codigo == "EP"
    assert donde[0].brecha == 12.75


def test_un_criterio_empatado_no_cuenta_como_decisivo():
    """MPT da 20 a los dos: no explica nada de la derrota."""
    c = filtro.comparar(CRITERIOS, _ofertas())
    assert "MPT" not in [f.codigo for f in c.donde_se_decidio]


def test_el_ganador_es_el_adjudicado_aunque_no_tenga_el_puntaje_mas_alto():
    """Pasa cuando el acta adjudica por otra via; manda lo que dice el acta."""
    ofertas = _ofertas(adjudicado=False)
    ofertas[0]["puntaje_total"] = 60.0
    ofertas[0]["adjudicado"] = True
    c = filtro.comparar(CRITERIOS, ofertas)
    assert c.ganador == "Oferente A"


# --- La pregunta que todos hacen despues de perder --------------------------


def test_avisa_cuando_bajar_el_precio_no_habria_alcanzado():
    """El rival ya tenia el maximo en precio: no quedaba nada que ganar ahi.

    Es la conclusion que cambia la estrategia, porque dice que hay que
    invertir en la propuesta tecnica y no en el margen.
    """
    c = filtro.comparar(CRITERIOS, _ofertas())
    assert c.puntos_de_precio_en_juego == 0.0
    assert c.el_precio_no_alcanzaba is True
    assert "no habria bastado" in c.veredicto


def test_no_avisa_cuando_el_precio_si_podia_dar_vuelta_la_licitacion():
    ofertas = _ofertas(puntaje_total=82.0, puntajes={"EP": 15.0, "MPT": 20.0, "POE": 2.0})
    c = filtro.comparar(CRITERIOS, ofertas)
    assert c.puntos_de_precio_en_juego == 8.0  # 10 de techo menos los 2 que saco
    assert c.el_precio_no_alcanzaba is False  # la brecha era 3.2


def test_dice_que_el_mas_barato_perdio_igual():
    c = filtro.comparar(CRITERIOS, _ofertas())
    assert c.rival_mas_barato is True
    assert c.diferencia_monto == 2_173_913
    assert "perdio igual" in c.veredicto


# --- Bordes -----------------------------------------------------------------


def test_con_un_solo_oferente_no_se_inventa_un_rival():
    """Que nadie mas se presentara dice algo, pero no hay con quien comparar."""
    c = filtro.comparar(CRITERIOS, _ofertas()[:1])
    assert c.ganador == ""
    assert c.filas == []


def test_sin_puntajes_por_criterio_lo_dice_en_vez_de_callar():
    ofertas = [dict(o, puntajes={}) for o in _ofertas()]
    c = filtro.comparar(CRITERIOS, ofertas)
    assert c.filas == []
    assert "solo se puede comparar el total" in c.veredicto


def test_un_puntaje_que_no_es_numero_se_ignora_sin_romper():
    ofertas = _ofertas(puntajes={"EP": "no aplica", "MPT": 20.0})
    c = filtro.comparar(CRITERIOS, ofertas)
    assert "EP" not in [f.codigo for f in c.donde_se_decidio]


def test_reconoce_el_criterio_de_precio_por_su_nombre():
    assert filtro.es_criterio_de_precio("Precio oferta economica")
    assert filtro.es_criterio_de_precio("EVALUACION ECONOMICA")
    assert not filtro.es_criterio_de_precio("Experiencia profesional")


# --- La guarda del borde: que no entren personas ----------------------------


def test_del_equipo_se_guarda_cuantos_y_de_que_especialidad_nunca_quienes():
    """El acta nombra al equipo completo de cada competidor, con titulo y a
    veces RUT. El prompt pide omitirlo, pero un prompt es una peticion: la
    guarda esta antes de guardar."""
    from backend.modulos.m3_analisis.services import _perfil_limpio

    perfil = _perfil_limpio(
        {
            "nombre": "CONSULTORA EJEMPLO LTDA 11.111.111-1",
            "anos_experiencia": 12,
            "equipo": [
                {
                    "especialidad": "Ingeniero civil",
                    "cantidad": 2,
                    "dedicacion": "jornada completa",
                    "nombre": "Juan Perez",
                    "rut": "22.222.222-2",
                }
            ],
            "metodologia": "Propuesta de Juan Perez 22.222.222-2",
        }
    )
    assert perfil["equipo"] == [
        {
            "especialidad": "Ingeniero civil",
            "cantidad": 2,
            "dedicacion": "jornada completa",
        }
    ]
    assert "22.222.222-2" not in str(perfil)
    assert "11.111.111-1" not in perfil["nombre"]
    assert perfil["profesionales"] == 2


def test_un_campo_inventado_por_el_modelo_no_llega_a_la_base():
    """Lista blanca: si el modelo agrega una clave, se descarta."""
    from backend.modulos.m3_analisis.services import _perfil_limpio

    perfil = _perfil_limpio({"nombre": "X", "telefono_contacto": "+56 9 1234 5678"})
    assert "telefono_contacto" not in perfil


def test_un_numero_que_no_viene_queda_en_null_y_no_en_cero():
    """Cero significaria 'sin experiencia', que es una afirmacion distinta
    de 'el acta no lo dice'."""
    from backend.modulos.m3_analisis.services import _perfil_limpio

    perfil = _perfil_limpio({"nombre": "X", "anos_experiencia": "no indica"})
    assert perfil["anos_experiencia"] is None
