"""Suscripciones de M2.

No tiene tareas programadas todavia: los archivos entran cuando alguien los
carga. Lo que si hace es publicar su texto en el catalogo del nucleo, para que
M3 pueda analizarlo sin importar este modulo.
"""

from __future__ import annotations

from backend.nucleo.catalogo import FichaResumen
from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)


def _texto_de_licitacion(codigo: str) -> FichaResumen | None:
    """Publica el texto de todos los documentos de una licitacion.

    Devuelve el texto con el nombre de cada archivo delante: sin saber de que
    documento salio un dato, M3 no podria mostrar su fuente, que es justo lo
    que exige la regla dura numero 3.
    """
    from backend.conectores.archivos import obtener_storage
    from backend.modulos.m2_documentos.models import EstadoTexto
    from backend.modulos.m2_documentos.services import anexos_de, texto_completo
    from backend.nucleo.db import sesion

    with sesion() as s:
        anexos = anexos_de(s, codigo)
        texto = texto_completo(s, codigo)
        con_texto = sum(1 for a in anexos if a.tiene_texto)

        # Los escaneados no tienen texto que dar, pero el modelo puede leerlos
        # si se le mandan como PDF. Se publican aparte para que quien analice
        # decida: el texto es barato, el PDF cuesta muchos mas tokens.
        escaneados = []
        almacen = obtener_storage()
        for a in anexos:
            if a.estado_texto != EstadoTexto.SIN_TEXTO:
                continue
            try:
                escaneados.append(
                    {
                        "nombre": a.nombre,
                        "datos": almacen.leer(a.ruta),
                        # Un escaneado va CIEGO al modelo: su procedencia es
                        # la unica garantia de que es publico (regla dura n.1).
                        "origen": str(a.origen),
                    }
                )
            except Exception:
                log.exception("no se pudo leer un escaneado",
                              extra={"anexo": a.nombre[:50]})

    return FichaResumen(
        clave=codigo.strip().upper(),
        titulo=f"{len(anexos)} documento(s)",
        existe=bool(anexos),
        url_interna=f"/documentos/{codigo.strip().upper()}",
        datos={
            "texto": texto,
            "documentos": con_texto,
            "total": len(anexos),
            "palabras": len(texto.split()),
            "escaneados": escaneados,
        },
    )


def _licitaciones_con_documentos() -> list[FichaResumen]:
    """Que licitaciones tienen archivos cargados, y cuantos.

    Lo consume la pantalla de analisis para ofrecer donde trabajar. Sin esto,
    M3 tendria que importar el modelo de M2 para contar sus filas.
    """
    from sqlalchemy import func, select

    from backend.modulos.m2_documentos.models import Anexo
    from backend.nucleo.db import sesion

    with sesion() as s:
        filas = s.execute(
            select(
                Anexo.licitacion_codigo,
                func.count(Anexo.id),
                func.sum(Anexo.tamano_bytes),
            ).group_by(Anexo.licitacion_codigo)
        ).all()
        con_texto = dict(
            s.execute(
                select(Anexo.licitacion_codigo, func.count(Anexo.id))
                .where(Anexo.texto_extraido.is_not(None))
                .group_by(Anexo.licitacion_codigo)
            ).all()
        )

    return [
        FichaResumen(
            clave=codigo,
            titulo=f"{total} documento(s)",
            url_interna=f"/documentos/{codigo}",
            datos={
                "total": total,
                "con_texto": con_texto.get(codigo, 0),
                "bytes": int(bytes_ or 0),
            },
        )
        for codigo, total, bytes_ in filas
    ]


def _ficha_del_portal(codigo: str):
    """Lo que M2 leyó de la ficha pública y otro módulo puede necesitar.

    En concreto, los reclamos por incumplir el plazo de pago: es riesgo de
    contraparte y la matriz de decisión de M3 lo usa. Va por el catálogo
    porque M3 no puede importar M2.
    """
    from sqlalchemy import select

    from backend.modulos.m2_documentos.models import ConsultaPortal
    from backend.nucleo.catalogo import FichaResumen
    from backend.nucleo.db import sesion

    codigo = codigo.strip().upper()
    with sesion() as s:
        c = s.execute(
            select(ConsultaPortal).where(ConsultaPortal.licitacion_codigo == codigo)
        ).scalar_one_or_none()
        if c is None:
            return None
        return FichaResumen(
            clave=codigo,
            titulo=f"Ficha del portal · {codigo}",
            url_interna=f"/documentos/{codigo}",
            url_externa=c.url_ficha or "",
            datos={
                "reclamos_pago_12m": c.reclamos_pago_12m,
                "estado": c.estado,
                "consultado_en": c.consultado_en,
            },
        )


def registrar_suscripciones() -> None:
    from backend.nucleo.catalogo import registrar_buscador, registrar_listador

    registrar_buscador("documentos_texto", _texto_de_licitacion)
    registrar_buscador("ficha_portal", _ficha_del_portal)
    registrar_listador("documentos_indice", _licitaciones_con_documentos)
