"""Modelos de M2 - Ficha consolidada y anexos.

PRD seccion 7: Anexo (nombre, tipo, url, hash, version, descargado_en,
texto_extraido).

El hash SHA-256 no es un adorno: es lo que detecta que una adenda modifico las
bases sin que nadie avise (RF-2.4). Si un anexo cambia de hash, se guarda como
version nueva y se alerta.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.nucleo.auditoria import Auditable
from backend.nucleo.modelo_base import FechaHoraUTC, ModeloBase


class OrigenAnexo(StrEnum):
    """Como entro el archivo al sistema.

    Importa para la trazabilidad: un anexo subido a mano y uno descargado
    automaticamente no merecen la misma confianza sobre su completitud.
    """

    MANUAL = "manual"              # lo subio una persona
    PORTAL = "portal"              # descargado de la ficha publica
    CORREO = "correo"              # llego por la ingesta de correo (M10)


class TipoAnexo(StrEnum):
    """Clasificacion util para el checklist (RF-2.6).

    Se deduce del nombre del archivo y es editable: el portal no la entrega y
    los organismos nombran los archivos como quieren.
    """

    BASES_ADMINISTRATIVAS = "bases_administrativas"
    BASES_TECNICAS = "bases_tecnicas"
    FORMULARIO = "formulario"
    ANEXO = "anexo"
    PLANO = "plano"
    ACLARACION = "aclaracion"
    RESOLUCION = "resolucion"
    OTRO = "otro"

    @property
    def etiqueta(self) -> str:
        return {
            "bases_administrativas": "Bases administrativas",
            "bases_tecnicas": "Bases técnicas",
            "formulario": "Formulario",
            "anexo": "Anexo",
            "plano": "Plano",
            "aclaracion": "Aclaración",
            "resolucion": "Resolución",
            "otro": "Otro",
        }[self.value]


class EstadoTexto(StrEnum):
    """En que punto va la extraccion de texto del archivo."""

    PENDIENTE = "pendiente"
    EXTRAIDO = "extraido"
    SIN_TEXTO = "sin_texto"      # PDF escaneado: necesita OCR
    NO_APLICA = "no_aplica"      # xlsx, imagen, zip
    ERROR = "error"

    @property
    def etiqueta(self) -> str:
        return {
            "pendiente": "Pendiente",
            "extraido": "Texto extraído",
            "sin_texto": "Sin texto (escaneado)",
            "no_aplica": "No aplica",
            "error": "Error",
        }[self.value]


class Anexo(ModeloBase, Auditable):
    """Un archivo de una licitacion: bases, formularios, planos, aclaraciones."""

    __tablename__ = "anexos"
    __modulo_auditoria__ = "m2_documentos"
    __auditar_campos__ = {"hash_sha256", "version", "tipo"}
    __table_args__ = (
        Index("ix_anexos_licitacion", "licitacion_codigo"),
        Index("ix_anexos_hash", "hash_sha256"),
    )

    # Se referencia por CODIGO, no por id, y sin clave foranea a propósito.
    #
    # Dos razones. Una: un anexo puede llegar antes que la licitacion (alguien
    # pega las bases de algo que todavia no entro por el radar), y una FK lo
    # impediria. Dos: una FK a la tabla de M1 ataria el esquema de este modulo
    # al de aquel, que es justo el acoplamiento que la arquitectura evita.
    #
    # El codigo externo es la clave natural y estable: lo asigna Mercado
    # Publico y no cambia nunca.
    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)

    nombre: Mapped[str] = mapped_column(String(300), nullable=False)
    tipo: Mapped[str] = mapped_column(String(30), default=TipoAnexo.OTRO, nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text)
    origen: Mapped[str] = mapped_column(String(20), default=OrigenAnexo.MANUAL, nullable=False)

    # Almacenamiento: la ruta logica en el StorageProvider, que ya versiona por hash.
    ruta: Mapped[str] = mapped_column(String(400), nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    tamano_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    extension: Mapped[str | None] = mapped_column(String(10))

    descargado_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC)
    url_origen: Mapped[str | None] = mapped_column(Text)

    # Texto para la IA y la busqueda (RF-2.5)
    estado_texto: Mapped[str] = mapped_column(
        String(20), default=EstadoTexto.PENDIENTE, nullable=False
    )
    texto_extraido: Mapped[str | None] = mapped_column(Text)
    paginas: Mapped[int | None] = mapped_column(Integer)
    error_extraccion: Mapped[str | None] = mapped_column(Text)

    # RF-2.4: si el contenido cambio, casi siempre es una adenda.
    es_nueva_version: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reemplaza_hash: Mapped[str | None] = mapped_column(String(64))

    @property
    def tamano_legible(self) -> str:
        kb = self.tamano_bytes / 1024
        if kb < 1024:
            return f"{kb:.0f} KB"
        return f"{kb / 1024:.1f} MB"

    @property
    def tiene_texto(self) -> bool:
        return bool(self.texto_extraido and self.texto_extraido.strip())

    @property
    def palabras(self) -> int:
        return len(self.texto_extraido.split()) if self.texto_extraido else 0

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Anexo {self.licitacion_codigo} {self.nombre[:40]} v{self.version}>"


class ConsultaPortal(ModeloBase, Auditable):
    """Lo que se leyo de la ficha publica del portal para una licitacion.

    Una fila por licitacion: la ultima consulta reemplaza a la anterior. Lo
    que interesa conservar no es el historial de consultas sino el enlace
    vigente a los anexos y lo que la ficha dijo.

    Sin clave foranea a licitaciones, igual que `Anexo`: se puede consultar
    el portal por un codigo que todavia no entro por el radar.
    """

    __tablename__ = "consultas_portal"
    __table_args__ = (
        Index("ix_consultas_portal_codigo", "licitacion_codigo", unique=True),
    )

    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)

    estado: Mapped[str] = mapped_column(String(30), nullable=False)
    mensaje: Mapped[str | None] = mapped_column(Text)

    url_ficha: Mapped[str | None] = mapped_column(Text)
    # El enlace que el propio portal pone en la ficha. Caduca: se renueva en
    # cada consulta.
    url_anexos: Mapped[str | None] = mapped_column(Text)

    # Texto de la ficha YA anonimizado (ver conectores/portal/base.py).
    texto_ficha: Mapped[str | None] = mapped_column(Text)
    recortes_personales: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # RF-6.6: riesgo de contraparte, visible antes de postular.
    reclamos_pago_12m: Mapped[int | None] = mapped_column(Integer)
    # Pares etiqueta/valor que la API no entrega (plazos de pago, etapas...).
    campos: Mapped[dict | None] = mapped_column(JSON)

    consultado_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC)

    @property
    def anexos_bloqueados(self) -> bool:
        return self.estado == "anexos_bloqueados"

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ConsultaPortal {self.licitacion_codigo} {self.estado}>"
