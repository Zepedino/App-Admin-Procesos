"""Pantalla del equipo: quien hay y quien esta libre."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from backend.modulos.m4_pipeline import services
from backend.nucleo.db import dependencia_sesion
from backend.nucleo.logging import obtener_logger
from backend.plantillas import plantillas

log = obtener_logger(__name__)
router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def ficha_equipo(
    request: Request, s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    return plantillas.TemplateResponse(
        request,
        "paginas/equipo.html",
        {
            "trabajadores": services.listar_trabajadores(s),
            "capacidad": services.capacidad(s),
            "caja": services.caja(s),
            "necesita": services.PERSONAS_POR_LICITACION,
            "titulo": "Equipo",
        },
    )


@router.post("/agregar")
async def agregar(
    request: Request, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    f = await request.form()
    try:
        services.agregar_trabajador(
            s, str(f.get("nombre") or ""), str(f.get("rol") or "")
        )
        s.commit()
    except ValueError:
        pass
    return RedirectResponse("/pipeline/", status_code=303)


@router.post("/{trabajador_id}/estado")
async def cambiar(
    request: Request, trabajador_id: int, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    f = await request.form()
    campo = str(f.get("campo") or "")
    valor = str(f.get("valor") or "") == "1"
    if campo in ("activo", "asignado"):
        services.cambiar_estado(s, trabajador_id, **{campo: valor})
        s.commit()
    return RedirectResponse("/pipeline/", status_code=303)


@router.post("/{trabajador_id}/quitar")
def quitar(
    trabajador_id: int, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    services.quitar_trabajador(s, trabajador_id)
    s.commit()
    return RedirectResponse("/pipeline/", status_code=303)


@router.post("/caja")
async def guardar_caja(
    request: Request, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    f = await request.form()
    try:
        services.guardar_caja(
            s,
            int(str(f.get("monto") or 0) or 0),
            int(str(f.get("meses_sin_cobrar") or 2) or 2),
            str(f.get("notas") or ""),
        )
        s.commit()
    except (TypeError, ValueError):
        pass
    return RedirectResponse("/pipeline/", status_code=303)

