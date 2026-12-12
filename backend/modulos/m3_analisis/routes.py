"""Rutas de M3 - analisis y chat."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from backend.conectores.ia import obtener_llm
from backend.modulos.m3_analisis import services
from backend.nucleo.catalogo import buscar, listar
from backend.nucleo.db import dependencia_sesion, sesion
from backend.nucleo.logging import obtener_logger
from backend.plantillas import plantillas

log = obtener_logger(__name__)

router = APIRouter(tags=["M3 Análisis"])


def _contexto_base(codigo: str, s: Session) -> dict:
    codigo = codigo.strip().upper()
    docs = buscar("documentos_texto", codigo)
    return {
        "codigo": codigo,
        "licitacion": buscar("licitacion", codigo),
        "documentos": docs,
        "analisis": services.analisis_de(s, codigo),
        "llm": obtener_llm().estado(),
    }


@router.get("/", response_class=HTMLResponse)
def elegir(
    request: Request, q: str = Query(""), s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    """Elegir sobre qué licitación trabajar.

    Primero las que ya tienen documentos cargados: son las únicas sobre las
    que el análisis y el chat pueden decir algo.
    """
    from sqlalchemy import select

    from backend.modulos.m3_analisis.models import Analisis

    # Quien tiene los documentos publica el índice; este módulo no lo conoce.
    indice = listar("documentos_indice")
    analizadas = {
        a.licitacion_codigo: a for a in s.execute(select(Analisis)).scalars().all()
    }

    filas = []
    for ficha_doc in sorted(indice, key=lambda f: -f.datos.get("total", 0)):
        codigo = ficha_doc.clave
        ficha = buscar("licitacion", codigo)
        filas.append({
            "codigo": codigo,
            "titulo": ficha.titulo if ficha else codigo,
            "organismo": (ficha.datos.get("organismo") if ficha else "") or "",
            "documentos": ficha_doc.datos.get("total", 0),
            "con_texto": ficha_doc.datos.get("con_texto", 0),
            "analisis": analizadas.get(codigo),
        })
    if q:
        aguja = q.strip().lower()
        filas = [f for f in filas
                 if aguja in f["codigo"].lower() or aguja in f["titulo"].lower()]

    return plantillas.TemplateResponse(
        request, "paginas/analisis_elegir.html",
        {"filas": filas, "q": q, "llm": obtener_llm().estado(),
         "titulo": "Análisis y chat"},
    )


@router.get("/{codigo}", response_class=HTMLResponse)
def ficha(
    request: Request, codigo: str, s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    ctx = _contexto_base(codigo, s)
    ctx.update({
        "datos": services.datos_de(s, codigo),
        "conversacion": services.conversacion_de(s, codigo),
        "evaluacion": services.evaluacion_de(s, codigo),
        "ofertas": services.ofertas_de(s, codigo),
        "cuadro": services.cuadro_de(s, codigo),
        "discrepancias": services.discrepancias_de_monto(
            services.cuadro_de(s, codigo), services.ofertas_de(s, codigo)
        ),
        "titulo": f"Análisis · {ctx['codigo']}",
    })
    return plantillas.TemplateResponse(request, "paginas/analisis.html", ctx)


@router.post("/{codigo}/analizar")
def lanzar_analisis(codigo: str, tareas: BackgroundTasks) -> RedirectResponse:
    """Lanza el análisis en segundo plano.

    El modelo tarda y el adaptador espacia las llamadas para no chocar con el
    límite por minuto: dentro de la petición, el navegador parecería colgado.
    """
    tareas.add_task(_analizar_en_segundo_plano, codigo.strip().upper())
    return RedirectResponse(f"/analisis/{codigo.strip().upper()}?lanzado=1", status_code=303)


def _analizar_en_segundo_plano(codigo: str) -> None:
    try:
        with sesion() as s:
            services.analizar(s, codigo)
    except Exception:
        log.exception("el análisis falló", extra={"codigo": codigo})


@router.post("/{codigo}/preguntar")
def preguntar(
    codigo: str, pregunta: str = Form(...), s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    """El chat sí responde dentro de la petición: una sola llamada al modelo,
    y el usuario está esperando la respuesta en pantalla."""
    services.preguntar(s, codigo, pregunta)
    return RedirectResponse(f"/analisis/{codigo.strip().upper()}#chat", status_code=303)


@router.post("/{codigo}/chat/borrar")
def borrar_chat(codigo: str, s: Session = Depends(dependencia_sesion)) -> RedirectResponse:
    services.borrar_conversacion(s, codigo)
    return RedirectResponse(f"/analisis/{codigo.strip().upper()}#chat", status_code=303)


@router.post("/{codigo}/dato/{dato_id}/corregir")
def corregir(
    codigo: str, dato_id: int, valor: str = Form(...),
    s: Session = Depends(dependencia_sesion),
) -> RedirectResponse:
    services.corregir_dato(s, dato_id, valor)
    return RedirectResponse(f"/analisis/{codigo.strip().upper()}", status_code=303)


@router.post("/{codigo}/dato/{dato_id}/descartar")
def descartar(
    codigo: str, dato_id: int, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    services.descartar_dato(s, dato_id)
    return RedirectResponse(f"/analisis/{codigo.strip().upper()}", status_code=303)


@router.post("/{codigo}/evaluacion")
def lanzar_evaluacion(codigo: str, tareas: BackgroundTasks) -> RedirectResponse:
    """Reconstruye criterios, pesos y el puntaje de cada oferente.

    Separado del analisis general a proposito: el analisis sirve ANTES de
    postular (que piden, cuanto, que plazo) y esto sirve DESPUES (como
    repartieron los puntos). Son dos preguntas distintas y dos llamadas al
    modelo distintas, y una no deberia esperar por la otra.
    """
    tareas.add_task(_evaluacion_en_segundo_plano, codigo.strip().upper())
    return RedirectResponse(
        f"/analisis/{codigo.strip().upper()}?evaluando=1", status_code=303
    )


def _evaluacion_en_segundo_plano(codigo: str) -> None:
    try:
        with sesion() as s:
            services.extraer_evaluacion(s, codigo)
            s.commit()
    except Exception:
        log.exception("la evaluacion fallo", extra={"codigo": codigo})


@router.get("/competencia/historial", response_class=HTMLResponse)
def historial_competencia(
    request: Request, s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    """Lo aprendido de todas las evaluaciones leidas, junto.

    Una licitacion sola dice por que se perdio esa. Varias dicen donde se
    pierde siempre, y cuanto pesa de verdad el precio en este rubro.
    """
    resumen = services.resumen_competencia(s)
    return plantillas.TemplateResponse(
        request,
        "paginas/competencia.html",
        {**resumen, "titulo": "Competencia · histórico"},
    )


@router.post("/{codigo}/cuadro")
def lanzar_cuadro(codigo: str, tareas: BackgroundTasks) -> RedirectResponse:
    """Trae del portal quien ofertó cuánto y el desglose por línea.

    Es dato duro: no pasa por el modelo. Va en segundo plano porque el cuadro
    de ofertas son varias páginas del portal y el conector las espacia.
    """
    tareas.add_task(_cuadro_en_segundo_plano, codigo.strip().upper())
    return RedirectResponse(
        f"/analisis/{codigo.strip().upper()}?cuadro=1", status_code=303
    )


def _cuadro_en_segundo_plano(codigo: str) -> None:
    try:
        with sesion() as s:
            services.traer_cuadro_de_ofertas(s, codigo)
            s.commit()
    except Exception:
        log.exception("el cuadro de ofertas falló", extra={"codigo": codigo})
