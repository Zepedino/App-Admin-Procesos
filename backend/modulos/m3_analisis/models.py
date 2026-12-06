"""Modelos de M3 - analisis con IA y conversacion.

LO QUE DEFINE ESTE MODULO: cada dato que extrae el modelo se guarda JUNTO CON
SU FUENTE —documento, pagina y fragmento literal—, porque la regla dura del
PRD seccion 4.4 dice que ningun monto ni fecha generado por IA se muestra sin
el dato original al lado. Aqui eso no es una convencion que haya que recordar:
sin fuente, el campo no sirve, y la pantalla lo marca como no verificable.

Y toda correccion humana queda registrada (regla 5). Con el tiempo esas
correcciones miden que tan fiable es el modelo de verdad, en vez de por
impresion.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.nucleo.auditoria import Auditable
from backend.nucleo.modelo_base import FechaHoraUTC, ModeloBase


class TipoDato(StrEnum):
    """Que dato se extrajo. Son los que la API no entrega."""

    MONTO = "monto"
    VISITA_TERRENO = "visita_terreno"
    GARANTIA = "garantia"
    PLAZO = "plazo"
    FORMA_PAGO = "forma_pago"
    EXPERIENCIA = "experiencia"
    CRITERIO_EVALUACION = "criterio_evaluacion"
    DOCUMENTO_EXIGIDO = "documento_exigido"

    @property
    def etiqueta(self) -> str:
        return {
            "monto": "Monto",
            "visita_terreno": "Visita a terreno",
            "garantia": "Garantía",
            "plazo": "Plazo de ejecución",
            "forma_pago": "Forma de pago",
            "experiencia": "Experiencia mínima",
            "criterio_evaluacion": "Criterio de evaluación",
            "documento_exigido": "Documento exigido",
        }[self.value]


class EstadoAnalisis(StrEnum):
    PENDIENTE = "pendiente"
    EN_CURSO = "en_curso"
    LISTO = "listo"
    ERROR = "error"
    SIN_TEXTO = "sin_texto"

    @property
    def etiqueta(self) -> str:
        return {
            "pendiente": "Sin analizar",
            "en_curso": "Analizando",
            "listo": "Analizado",
            "error": "Error",
            "sin_texto": "Sin texto que leer",
        }[self.value]


class Analisis(ModeloBase, Auditable):
    """Una pasada del modelo sobre los documentos de una licitacion.

    RF-3.6: guarda modelo, version de prompt y fecha, para poder reconstruir
    con que se obtuvo un dato que despues resulte estar mal.
    """

    __tablename__ = "analisis"
    __modulo_auditoria__ = "m3_analisis"
    __table_args__ = (Index("ix_analisis_licitacion", "licitacion_codigo"),)

    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)
    estado: Mapped[str] = mapped_column(
        String(20), default=EstadoAnalisis.PENDIENTE, nullable=False
    )

    resumen: Mapped[str | None] = mapped_column(Text)
    objeto: Mapped[str | None] = mapped_column(Text)
    puntos_atencion: Mapped[list | None] = mapped_column(JSON)
    a_favor: Mapped[list | None] = mapped_column(JSON)

    # Trazabilidad (RF-3.6)
    modelo: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    ejecutado_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC)
    documentos_usados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    palabras_enviadas: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_entrada: Mapped[int | None] = mapped_column(Integer)
    tokens_salida: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)

    @property
    def estado_legible(self) -> str:
        return EstadoAnalisis(self.estado).etiqueta

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Analisis {self.licitacion_codigo} {self.estado}>"


class DatoExtraido(ModeloBase, Auditable):
    """Un dato sacado de las bases, con su fuente y su correccion humana.

    `documento` y `pagina` no son opcionales en la practica: si faltan, la
    pantalla marca el dato como no verificable, porque no se puede ir a
    comprobarlo. Es la traduccion literal de la regla dura numero 3.
    """

    __tablename__ = "datos_extraidos"
    __modulo_auditoria__ = "m3_analisis"
    __auditar_campos__ = {"valor_corregido", "corregido_por", "descartado"}
    __table_args__ = (
        Index("ix_datos_licitacion_tipo", "licitacion_codigo", "tipo"),
    )

    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)
    analisis_id: Mapped[int | None] = mapped_column(Integer)

    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    etiqueta: Mapped[str | None] = mapped_column(String(200))
    valor: Mapped[str | None] = mapped_column(Text)
    detalle: Mapped[dict | None] = mapped_column(JSON)

    # --- La fuente. Sin esto el dato no se puede verificar. ---
    documento: Mapped[str | None] = mapped_column(String(300))
    pagina: Mapped[int | None] = mapped_column(Integer)
    fragmento: Mapped[str | None] = mapped_column(Text)

    # --- Correccion humana (regla dura 5) ---
    valor_corregido: Mapped[str | None] = mapped_column(Text)
    corregido_por: Mapped[str | None] = mapped_column(String(120))
    corregido_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC)
    descartado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    confianza: Mapped[float | None] = mapped_column(Float)

    @property
    def es_de_ia(self) -> bool:
        """Deja de ser output de IA en cuanto un humano lo corrige."""
        return self.corregido_por is None

    @property
    def valor_vigente(self) -> str | None:
        return self.valor_corregido if self.corregido_por else self.valor

    @property
    def verificable(self) -> bool:
        """Si se puede ir a comprobarlo al documento original.

        Un dato sin documento ni pagina no se puede contrastar, y el PRD dice
        que entonces no debe presentarse como si fuera fiable.
        """
        return bool(self.documento and self.pagina)

    @property
    def fuente_legible(self) -> str:
        if not self.documento:
            return "sin fuente"
        return f"{self.documento}, p. {self.pagina}" if self.pagina else self.documento

    def __repr__(self) -> str:  # pragma: no cover
        return f"<DatoExtraido {self.tipo} {str(self.valor)[:30]}>"


class MensajeChat(ModeloBase):
    """Una pregunta y su respuesta sobre una licitacion.

    Se guarda la conversacion entera porque sirve para dos cosas: retomar el
    hilo, y revisar despues si el modelo respondio bien cuando una decision
    salio mal.
    """

    __tablename__ = "mensajes_chat"
    __table_args__ = (Index("ix_chat_licitacion", "licitacion_codigo", "creado_en"),)

    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)
    pregunta: Mapped[str] = mapped_column(Text, nullable=False)
    respuesta: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)

    modelo: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    documentos_usados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_entrada: Mapped[int | None] = mapped_column(Integer)
    tokens_salida: Mapped[int | None] = mapped_column(Integer)

    @property
    def ok(self) -> bool:
        return not self.error

    def __repr__(self) -> str:  # pragma: no cover
        return f"<MensajeChat {self.licitacion_codigo} {self.pregunta[:30]}>"
