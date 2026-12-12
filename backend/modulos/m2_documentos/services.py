"""Servicios de M2 - recepcion de archivos y extraccion de texto.

QUE HACE: recibe los archivos de una licitacion vengan de donde vengan
(subidos a mano hoy, descargados automaticamente manana), los guarda
versionados por hash y les saca el texto para que la IA y la busqueda puedan
trabajar sobre ellos.

POR QUE ASI: el camino de entrada es lo unico que esta pendiente de decidir
—si el portal admite que un navegador automatico baje los anexos—, y es
deliberadamente la parte mas pequena. Todo lo que viene despues es identico en
los dos casos, asi que se construye una sola vez y no se toca cuando se decida.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.conectores.archivos import obtener_storage
from backend.conectores.portal import obtener_portal
from backend.modulos.m2_documentos.models import (
    Anexo,
    ConsultaPortal,
    EstadoTexto,
    OrigenAnexo,
    TipoAnexo,
)
from backend.nucleo.auditoria import registrar
from backend.nucleo.errors import ReglaDeNegocioViolada
from backend.nucleo.eventos import BUS, Eventos
from backend.nucleo.logging import obtener_logger
from backend.nucleo.modelo_base import ahora_utc
from backend.nucleo.texto import normalizar

log = obtener_logger(__name__)

#: Extensiones admitidas. No es una lista blanca por capricho: evita que
#: alguien suba un ejecutable a la carpeta de documentos de la empresa.
EXTENSIONES_PERMITIDAS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".odt", ".ods",
    ".txt", ".rtf", ".csv", ".zip", ".rar", ".7z",
    ".jpg", ".jpeg", ".png", ".dwg", ".dxf",
}

#: De donde se puede sacar texto hoy. El resto se guarda igual, pero sin texto.
EXTENSIONES_CON_TEXTO = {".pdf", ".txt", ".csv"}

#: Tope por archivo. El portal no deja descargar mas de 20 MB de una vez, asi
#: que un anexo mayor a 50 MB es casi seguro un error.
MAX_BYTES = 50 * 1024 * 1024


@dataclass
class ResultadoCarga:
    """Lo que paso al guardar un archivo."""

    anexo: Anexo | None = None
    nombre: str = ""
    es_nuevo: bool = False
    es_nueva_version: bool = False
    duplicado: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.error == ""


# --- Clasificacion -----------------------------------------------------------

#: Palabras que delatan el tipo de documento. Se evalua EN ORDEN: la primera
#: que calza gana, por eso "bases tecnicas" va antes que "bases".
PISTAS_TIPO: tuple[tuple[tuple[str, ...], TipoAnexo], ...] = (
    (("bases administrativas", "bases admin", "bal", "bae"),
     TipoAnexo.BASES_ADMINISTRATIVAS),
    (("bases tecnicas", "especificaciones tecnicas", "eett", "ett"),
     TipoAnexo.BASES_TECNICAS),
    (("formulario", "formato"), TipoAnexo.FORMULARIO),
    (("aclaracion", "respuesta", "consulta", "adenda", "modificacion"), TipoAnexo.ACLARACION),
    (("resolucion", "rex", "decreto", "aprueba"), TipoAnexo.RESOLUCION),
    (("plano", "lamina", "croquis"), TipoAnexo.PLANO),
    (("anexo", "instructivo"), TipoAnexo.ANEXO),
)


def clasificar(nombre: str, descripcion: str = "") -> TipoAnexo:
    """Adivina el tipo de documento por su nombre.

    Es una ayuda, no un dictamen: el campo es editable en la ficha. El portal
    no entrega esta clasificacion y los organismos nombran los archivos como
    quieren, asi que acertar siempre es imposible.
    """
    # Los separadores pasan a espacio ANTES de comparar: los archivos llegan
    # como "BASES_ADMINISTRATIVAS_GENERALES.pdf" o "624_REX_3DF-0-s.pdf", y sin
    # esto "rex" no calza dentro de "624_REX_3DF".
    texto = " " + re.sub(r"[_\-./]+", " ", normalizar(f"{nombre} {descripcion}")) + " "
    texto = re.sub(r"\s+", " ", texto)

    for pistas, tipo in PISTAS_TIPO:
        # Con espacios alrededor para que la pista sea una palabra entera y no
        # un trozo de otra: "ett" no debe calzar dentro de "proyecto".
        if any(f" {p} " in texto for p in pistas):
            return tipo
    return TipoAnexo.OTRO


def _extension(nombre: str) -> str:
    m = re.search(r"(\.[A-Za-z0-9]{1,8})$", nombre.strip())
    return m.group(1).lower() if m else ""


def _ruta_logica(codigo: str, nombre: str) -> str:
    """PRD RF-2.4: /licitaciones/{codigo}/anexos/{archivo}."""
    seguro = re.sub(r"[^A-Za-z0-9._\- ]", "_", nombre).strip() or "anexo"
    return f"licitaciones/{codigo.upper()}/anexos/{seguro}"


# --- Extraccion de texto -----------------------------------------------------


def extraer_texto(datos: bytes, extension: str) -> tuple[str, int | None, EstadoTexto, str]:
    """Saca el texto de un archivo. Devuelve (texto, paginas, estado, error).

    Nunca lanza: un archivo ilegible no puede impedir que se guarde. El estado
    dice que paso, y la pantalla lo muestra, en vez de dejar un hueco mudo.
    """
    if extension not in EXTENSIONES_CON_TEXTO:
        return "", None, EstadoTexto.NO_APLICA, ""

    if extension in {".txt", ".csv"}:
        for codificacion in ("utf-8", "cp1252", "latin-1"):
            try:
                return datos.decode(codificacion), None, EstadoTexto.EXTRAIDO, ""
            except UnicodeDecodeError:
                continue
        return "", None, EstadoTexto.ERROR, "no se pudo decodificar el texto"

    try:
        from pypdf import PdfReader

        lector = PdfReader(io.BytesIO(datos))
        paginas = len(lector.pages)
        partes = []
        for n, pagina in enumerate(lector.pages, 1):
            try:
                t = pagina.extract_text() or ""
            except Exception:
                t = ""
            if t.strip():
                # El marcador de pagina no es decorativo: la regla dura de IA
                # exige poder decir de que pagina salio cada dato extraido.
                partes.append(f"\n\n--- pagina {n} ---\n{t}")
        texto = "".join(partes).strip()

        if not texto:
            # PDF escaneado. Son frecuentes en las bases (PRD RF-2.5) y
            # necesitan OCR, que todavia no esta conectado.
            return "", paginas, EstadoTexto.SIN_TEXTO, ""
        return texto, paginas, EstadoTexto.EXTRAIDO, ""

    except Exception as exc:
        return "", None, EstadoTexto.ERROR, f"{type(exc).__name__}: {exc}"


# --- Alta de archivos --------------------------------------------------------


def guardar_archivo(
    s: Session,
    codigo_licitacion: str,
    nombre: str,
    datos: bytes,
    *,
    origen: OrigenAnexo = OrigenAnexo.MANUAL,
    descripcion: str = "",
    url_origen: str = "",
) -> ResultadoCarga:
    """Guarda un archivo de una licitacion. Es el unico camino de entrada.

    Da igual si lo subio una persona o lo trajo un proceso automatico: ambos
    pasan por aqui, y por eso el dia que se active la descarga automatica no
    hay que reimplementar nada de esto.
    """
    codigo_licitacion = codigo_licitacion.strip().upper()
    nombre = (nombre or "").strip()

    if not nombre:
        return ResultadoCarga(error="el archivo no tiene nombre")
    if not datos:
        return ResultadoCarga(nombre=nombre, error="el archivo esta vacio")
    if len(datos) > MAX_BYTES:
        return ResultadoCarga(
            nombre=nombre,
            error=f"pesa {len(datos) / 1024 / 1024:.1f} MB y el maximo son "
                  f"{MAX_BYTES // 1024 // 1024} MB",
        )

    extension = _extension(nombre)
    if extension not in EXTENSIONES_PERMITIDAS:
        return ResultadoCarga(
            nombre=nombre,
            error=f"la extension {extension or '(ninguna)'} no esta permitida",
        )

    # El almacenamiento ya versiona por hash: si el contenido es identico no
    # duplica, y si cambio crea version nueva. Aqui solo se interpreta.
    ruta = _ruta_logica(codigo_licitacion, nombre)
    guardado = obtener_storage().guardar(ruta, datos)

    existente = s.execute(
        select(Anexo).where(
            Anexo.licitacion_codigo == codigo_licitacion, Anexo.ruta == ruta
        )
    ).scalar_one_or_none()

    if existente is not None and guardado.contenido_identico:
        return ResultadoCarga(
            anexo=existente, nombre=nombre, duplicado=True
        )

    texto, paginas, estado, error = extraer_texto(datos, extension)

    if existente is not None:
        # RF-2.4: mismo archivo, contenido distinto. Casi siempre es adenda.
        existente.reemplaza_hash = existente.hash_sha256
        existente.hash_sha256 = guardado.hash_sha256
        existente.version = guardado.version
        existente.tamano_bytes = guardado.tamano_bytes
        existente.es_nueva_version = True
        existente.texto_extraido = texto or None
        existente.paginas = paginas
        existente.estado_texto = estado
        existente.error_extraccion = error or None
        existente.descargado_en = ahora_utc()

        registrar(
            s, accion="nueva_version", entidad="Anexo", entidad_id=existente.id,
            campo="hash_sha256", valor_anterior=existente.reemplaza_hash,
            valor_nuevo=guardado.hash_sha256,
            motivo=f"{nombre} cambio de contenido (posible adenda)",
            modulo="m2_documentos",
        )
        BUS.emitir(
            Eventos.ANEXO_NUEVA_VERSION, origen="m2_documentos",
            codigo=codigo_licitacion, anexo=nombre, version=guardado.version,
        )
        log.warning("anexo cambio de contenido",
                    extra={"codigo": codigo_licitacion, "anexo": nombre[:50]})
        return ResultadoCarga(anexo=existente, nombre=nombre, es_nueva_version=True)

    anexo = Anexo(
        licitacion_codigo=codigo_licitacion,
        nombre=nombre,
        tipo=clasificar(nombre, descripcion),
        descripcion=descripcion or None,
        origen=origen,
        ruta=ruta,
        hash_sha256=guardado.hash_sha256,
        tamano_bytes=guardado.tamano_bytes,
        version=guardado.version,
        extension=extension,
        descargado_en=ahora_utc(),
        url_origen=url_origen or None,
        estado_texto=estado,
        texto_extraido=texto or None,
        paginas=paginas,
        error_extraccion=error or None,
    )
    s.add(anexo)
    s.flush()

    BUS.emitir(
        Eventos.ANEXO_DESCARGADO, origen="m2_documentos",
        codigo=codigo_licitacion, anexo=nombre, tipo=str(anexo.tipo),
    )
    log.info("anexo guardado", extra={
        "codigo": codigo_licitacion, "anexo": nombre[:50],
        "tipo": str(anexo.tipo), "texto": estado,
    })
    return ResultadoCarga(anexo=anexo, nombre=nombre, es_nuevo=True)


# --- Consultas ---------------------------------------------------------------


def anexos_de(s: Session, codigo: str) -> list[Anexo]:
    return list(
        s.execute(
            select(Anexo)
            .where(Anexo.licitacion_codigo == codigo.strip().upper())
            .order_by(Anexo.tipo, Anexo.nombre)
        )
        .scalars()
        .all()
    )


def resumen_de(s: Session, codigo: str) -> dict:
    """Contadores para la ficha: cuantos archivos, cuanto texto, que falta."""
    anexos = anexos_de(s, codigo)
    return {
        "total": len(anexos),
        "con_texto": sum(1 for a in anexos if a.tiene_texto),
        "escaneados": sum(1 for a in anexos if a.estado_texto == EstadoTexto.SIN_TEXTO),
        "palabras": sum(a.palabras for a in anexos),
        "bytes": sum(a.tamano_bytes for a in anexos),
        "con_adenda": sum(1 for a in anexos if a.es_nueva_version),
    }


def eliminar_anexo(s: Session, anexo_id: int) -> str:
    anexo = s.get(Anexo, anexo_id)
    if anexo is None:
        raise ReglaDeNegocioViolada("el anexo no existe")
    nombre = anexo.nombre
    registrar(
        s, accion="eliminar", entidad="Anexo", entidad_id=anexo_id,
        valor_anterior=f"{nombre} ({anexo.licitacion_codigo})",
        motivo="eliminado desde la ficha", modulo="m2_documentos",
    )
    s.delete(anexo)
    return nombre


def texto_completo(s: Session, codigo: str) -> str:
    """Todo el texto de una licitacion, con el nombre del archivo delante.

    Es lo que se le pasara al modelo cuando se active el analisis: el nombre
    tiene que ir, porque sin saber de que documento salio un dato no se puede
    cumplir la regla de mostrarlo con su fuente.
    """
    partes = []
    for a in anexos_de(s, codigo):
        if a.tiene_texto:
            partes.append(f"\n\n===== {a.nombre} =====\n{a.texto_extraido}")
    return "".join(partes).strip()


# --- Consulta a la ficha publica del portal (RF-2.3) ----------------------


def consulta_portal_de(s: Session, codigo: str) -> ConsultaPortal | None:
    """La ultima consulta guardada para esta licitacion, si existe."""
    codigo = codigo.strip().upper()
    return s.execute(
        select(ConsultaPortal).where(ConsultaPortal.licitacion_codigo == codigo)
    ).scalar_one_or_none()


def consultar_portal(s: Session, codigo: str) -> ConsultaPortal:
    """Va a la ficha publica, guarda lo leido y devuelve la fila.

    Falla visiblemente: si el portal rechaza la consulta, el estado y el
    mensaje quedan guardados y se muestran en pantalla. No se reintenta con
    otra identidad.
    """
    codigo = codigo.strip().upper()
    ficha = obtener_portal().obtener_ficha(codigo)

    fila = consulta_portal_de(s, codigo)
    if fila is None:
        fila = ConsultaPortal(licitacion_codigo=codigo)
        s.add(fila)

    fila.estado = str(ficha.estado)
    fila.mensaje = ficha.mensaje
    fila.url_ficha = ficha.url_ficha
    # Un enlace nuevo reemplaza al viejo; si esta vez no vino, se conserva el
    # anterior: sigue siendo mejor que nada para el operador.
    if ficha.url_anexos:
        fila.url_anexos = ficha.url_anexos
    if ficha.texto:
        fila.texto_ficha = ficha.texto
        fila.recortes_personales = ficha.recortes_personales
    if ficha.reclamos_pago_12m is not None:
        fila.reclamos_pago_12m = ficha.reclamos_pago_12m
    if ficha.datos:
        fila.campos = dict(ficha.datos)
    fila.consultado_en = ficha.consultado_en or ahora_utc()

    s.flush()
    registrar(
        s,
        accion="consultar_portal",
        entidad="licitacion",
        entidad_id=codigo,
        campo="ficha_portal",
        valor_nuevo=str(ficha.estado),
        motivo=(
            f"{len(ficha.datos)} campos leidos, "
            f"{ficha.recortes_personales} datos de contacto omitidos"
        ),
        modulo="m2_documentos",
    )
    log.info(
        "ficha del portal consultada",
        extra={
            "codigo": codigo,
            "estado": str(ficha.estado),
            "campos": len(ficha.datos),
        },
    )
    return fila


@dataclass(slots=True)
class ResultadoDescargaPortal:
    """Que se trajo del portal y que no. Se muestra tal cual en pantalla."""

    estado: str = ""
    listados: int = 0
    guardados: int = 0
    duplicados: int = 0
    nuevas_versiones: int = 0
    errores: list[str] = None  # type: ignore[assignment]
    mensaje: str | None = None

    def __post_init__(self) -> None:
        if self.errores is None:
            self.errores = []

    @property
    def hubo_adenda(self) -> bool:
        return self.nuevas_versiones > 0


def descargar_anexos_del_portal(
    s: Session, codigo: str, *, maximo: int | None = None
) -> ResultadoDescargaPortal:
    """Baja los anexos publicos y los mete por la puerta de siempre.

    Cada archivo pasa por `guardar_archivo`, igual que si lo hubiera soltado
    una persona: versionado por hash, deteccion de adendas, extraccion de
    texto y clasificacion salen gratis.
    """
    codigo = codigo.strip().upper()
    descarga = obtener_portal().descargar_anexos(codigo, maximo=maximo)

    salida = ResultadoDescargaPortal(
        estado=str(descarga.estado),
        listados=descarga.listados,
        mensaje=descarga.mensaje,
        errores=list(descarga.omitidos),
    )

    for archivo in descarga.archivos:
        resultado = guardar_archivo(
            s,
            codigo,
            archivo.nombre,
            archivo.datos,
            origen=OrigenAnexo.PORTAL,
            descripcion=archivo.descripcion,
            url_origen=f"portal:{archivo.tipo_portal}",
        )
        if resultado.error:
            salida.errores.append(f"{archivo.nombre}: {resultado.error}")
        elif resultado.duplicado:
            salida.duplicados += 1
        else:
            salida.guardados += 1
            if resultado.es_nueva_version:
                salida.nuevas_versiones += 1

    registrar(
        s,
        accion="descargar_anexos",
        entidad="licitacion",
        entidad_id=codigo,
        campo="anexos_portal",
        valor_nuevo=f"{salida.guardados} guardados de {salida.listados} listados",
        motivo=f"estado={salida.estado}; {len(salida.errores)} con problema",
        modulo="m2_documentos",
    )
    log.info(
        "anexos traidos del portal",
        extra={
            "codigo": codigo,
            "listados": salida.listados,
            "guardados": salida.guardados,
            "duplicados": salida.duplicados,
        },
    )
    return salida
