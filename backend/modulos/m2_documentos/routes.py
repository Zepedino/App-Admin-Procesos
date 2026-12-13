"""Rutas de M2 - documentos de una licitacion."""

from __future__ import annotations

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Request,
    UploadFile,
)
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from backend.conectores.archivos import obtener_storage
from backend.conectores.portal import obtener_portal
from backend.modulos.m2_documentos import services
from backend.modulos.m2_documentos.models import Anexo, TipoAnexo
from backend.nucleo.catalogo import buscar
from backend.nucleo.db import dependencia_sesion
from backend.nucleo.errors import NoEncontrado
from backend.nucleo.logging import obtener_logger
from backend.plantillas import plantillas

log = obtener_logger(__name__)

router = APIRouter(tags=["M2 Documentos"])


@router.get("/", response_class=HTMLResponse)
def indice(
    request: Request, s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    """Donde hay documentos y donde no.

    Sin esta pantalla habia que saberse el codigo de una licitacion para
    llegar a sus archivos: /documentos/ devolvia 404.
    """
    from backend.nucleo.catalogo import listar

    con_docs = {f.clave: f for f in (listar("documentos_indice") or [])}
    licitaciones = listar("licitacion") or []

    filas = []
    for f in licitaciones:
        docs = con_docs.get(f.clave)
        filas.append(
            {
                "codigo": f.clave,
                "titulo": f.titulo,
                "organismo": f.datos.get("organismo") or "",
                "fecha_cierre": f.datos.get("fecha_cierre"),
                "total": (docs.datos.get("total") if docs else 0),
                "con_texto": (docs.datos.get("con_texto") if docs else 0),
                "bytes": (docs.datos.get("bytes") if docs else 0),
            }
        )

    # Primero las que ya tienen archivos: es donde se puede trabajar.
    filas.sort(key=lambda x: (-x["total"], x["codigo"]))
    return plantillas.TemplateResponse(
        request,
        "paginas/documentos_indice.html",
        {
            "filas": filas,
            "con_documentos": sum(1 for f in filas if f["total"]),
            "titulo": "Documentos",
        },
    )


@router.get("/{codigo}", response_class=HTMLResponse)
def ficha_documentos(
    request: Request, codigo: str, s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    """Todos los archivos de una licitacion, con su estado de texto."""
    # El nucleo resuelve la ficha: este modulo no conoce a M1.
    licitacion = buscar("licitacion", codigo)

    return plantillas.TemplateResponse(
        request,
        "paginas/documentos.html",
        {
            "codigo": codigo.strip().upper(),
            "licitacion": licitacion,
            "anexos": services.anexos_de(s, codigo),
            "resumen": services.resumen_de(s, codigo),
            "portal": services.consulta_portal_de(s, codigo),
            "portal_disponible": obtener_portal().disponible(),
            "tipos": list(TipoAnexo),
            "titulo": f"Documentos · {codigo.strip().upper()}",
        },
    )


@router.post("/{codigo}/subir")
async def subir(
    codigo: str,
    archivos: list[UploadFile] = File(...),
    s: Session = Depends(dependencia_sesion),
) -> RedirectResponse:
    """Recibe uno o varios archivos y los guarda versionados por hash.

    Acepta varios de una vez porque una licitacion trae catorce anexos y
    subirlos de uno en uno seria un castigo.
    """
    guardados = nuevas_versiones = duplicados = 0
    errores: list[str] = []

    for archivo in archivos:
        datos = await archivo.read()
        resultado = services.guardar_archivo(
            s, codigo, archivo.filename or "", datos
        )
        if not resultado.ok:
            errores.append(f"{resultado.nombre or 'archivo'}: {resultado.error}")
        elif resultado.duplicado:
            duplicados += 1
        elif resultado.es_nueva_version:
            nuevas_versiones += 1
        else:
            guardados += 1

    partes = [f"guardados={guardados}", f"versiones={nuevas_versiones}",
              f"duplicados={duplicados}"]
    if errores:
        partes.append("errores=" + "|".join(e[:90] for e in errores[:4]))
    return RedirectResponse(
        f"/documentos/{codigo.strip().upper()}?" + "&".join(partes), status_code=303
    )


@router.get("/{codigo}/archivo/{anexo_id}")
def descargar(
    codigo: str, anexo_id: int, s: Session = Depends(dependencia_sesion)
) -> Response:
    """Devuelve el archivo guardado, para abrirlo desde la ficha."""
    anexo = s.get(Anexo, anexo_id)
    if anexo is None or anexo.licitacion_codigo != codigo.strip().upper():
        raise NoEncontrado("anexo no encontrado", anexo_id=anexo_id)

    datos = obtener_storage().leer(anexo.ruta)
    tipos = {
        ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8",
        ".csv": "text/csv", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".zip": "application/zip",
    }
    return Response(
        content=datos,
        media_type=tipos.get(anexo.extension or "", "application/octet-stream"),
        headers={"Content-Disposition": f'inline; filename="{anexo.nombre}"'},
    )


@router.get("/{codigo}/texto/{anexo_id}", response_class=HTMLResponse)
def ver_texto(
    request: Request, codigo: str, anexo_id: int, s: Session = Depends(dependencia_sesion)
) -> HTMLResponse:
    """El texto extraido, con sus marcadores de pagina.

    Se muestra tal cual para poder comprobar que la extraccion sirve ANTES de
    construir nada encima: si el texto sale mal, cualquier resumen hecho sobre
    el saldra mal y nadie lo notaria.
    """
    anexo = s.get(Anexo, anexo_id)
    if anexo is None:
        raise NoEncontrado("anexo no encontrado", anexo_id=anexo_id)
    return plantillas.TemplateResponse(
        request,
        "paginas/documento_texto.html",
        {"anexo": anexo, "codigo": codigo.strip().upper(),
         "titulo": f"Texto · {anexo.nombre[:40]}"},
    )


@router.post("/{codigo}/archivo/{anexo_id}/tipo")
def cambiar_tipo(
    codigo: str, anexo_id: int, tipo: str = Form(...),
    s: Session = Depends(dependencia_sesion),
) -> RedirectResponse:
    """La clasificacion automatica es una ayuda; esta es la correccion humana."""
    anexo = s.get(Anexo, anexo_id)
    if anexo is not None:
        anexo.tipo = TipoAnexo(tipo)
    return RedirectResponse(f"/documentos/{codigo.strip().upper()}", status_code=303)


@router.post("/{codigo}/archivo/{anexo_id}/eliminar")
def eliminar(
    codigo: str, anexo_id: int, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    services.eliminar_anexo(s, anexo_id)
    return RedirectResponse(f"/documentos/{codigo.strip().upper()}", status_code=303)


@router.post("/{codigo}/traer-del-portal")
def traer_del_portal(
    codigo: str, s: Session = Depends(dependencia_sesion)
) -> RedirectResponse:
    """Lee la ficha publica y deja a mano el enlace a los anexos.

    Lo que el portal entrega a un cliente automatizado se trae solo. Los
    anexos no: el portal los reserva a un navegador de persona (responde 403),
    y eso no se rodea. Lo que se hace es dejar el enlace directo a la lista,
    para que el operador baje los archivos y los suelte aqui mismo.
    """
    services.consultar_portal(s, codigo)
    return RedirectResponse(f"/documentos/{codigo.strip().upper()}", status_code=303)


@router.post("/{codigo}/descargar-anexos")
def descargar_anexos(
    codigo: str,
    tareas: BackgroundTasks,
    s: Session = Depends(dependencia_sesion),
) -> RedirectResponse:
    """Baja los anexos publicos de la licitacion y los guarda.

    Corre en segundo plano: el portal impone un delay entre archivos, asi que
    una licitacion con 20 anexos tarda minutos. Dejar colgada la peticion
    invita a recargar, y recargar lanzaria una segunda descarga encima.
    """
    codigo = codigo.strip().upper()
    tareas.add_task(_descargar_en_segundo_plano, codigo)
    return RedirectResponse(f"/documentos/{codigo}?bajando=1", status_code=303)


def _descargar_en_segundo_plano(codigo: str) -> None:
    from backend.nucleo.db import sesion

    with sesion() as s:
        services.descargar_anexos_del_portal(s, codigo)
        s.commit()
