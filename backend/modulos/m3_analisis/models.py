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


class EvaluacionLicitacion(ModeloBase, Auditable):
    """Como se evaluo una licitacion: los criterios y lo que pesaba cada uno.

    Esto no sale de la API, que solo entrega el monto adjudicado y el numero
    de oferentes. Sale del acta de evaluacion, que es publica y esta entre los
    anexos. Es lo que permite responder "por que perdimos" en vez de "perdimos".
    """

    __tablename__ = "evaluaciones"
    __table_args__ = (
        Index("ix_evaluaciones_codigo", "licitacion_codigo", unique=True),
    )

    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)

    #: [{codigo, nombre, ponderacion, fuente:{documento,pagina,fragmento}}]
    criterios: Mapped[list | None] = mapped_column(JSON)
    formula_precio: Mapped[str | None] = mapped_column(Text)
    observaciones: Mapped[str | None] = mapped_column(Text)
    #: Una frase sobre que define de verdad la adjudicacion en este
    #: organismo. Sale del acta, no de una regla nuestra.
    que_pesa: Mapped[str | None] = mapped_column(Text)

    modelo: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
    extraido_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC)

    @property
    def peso_del_precio(self) -> float | None:
        """Cuanto pesaba el precio. Suele sorprender lo poco que es."""
        for c in self.criterios or []:
            nombre = (c.get("nombre") or "").lower()
            if any(p in nombre for p in ("econ", "precio", "oferta econ")):
                try:
                    return float(c.get("ponderacion"))
                except (TypeError, ValueError):
                    return None
        return None

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Evaluacion {self.licitacion_codigo} {len(self.criterios or [])} criterios>"


class OfertaEvaluada(ModeloBase, Auditable):
    """Un oferente y como quedo en cada criterio.

    NO se guarda el RUT. El nombre hace falta para comparar entre licitaciones
    (saber contra quien competimos de verdad); el RUT no aporta nada a eso y
    muchos oferentes del rubro son personas naturales.
    """

    __tablename__ = "ofertas_evaluadas"
    __table_args__ = (Index("ix_ofertas_codigo", "licitacion_codigo"),)

    licitacion_codigo: Mapped[str] = mapped_column(String(40), nullable=False)

    nombre: Mapped[str] = mapped_column(String(300), nullable=False)
    adjudicado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    monto_ofertado: Mapped[int | None] = mapped_column(Integer)
    plazo_ofertado: Mapped[str | None] = mapped_column(String(120))
    puntaje_total: Mapped[float | None] = mapped_column(Float)
    #: {codigo_criterio: puntaje}
    puntajes: Mapped[dict | None] = mapped_column(JSON)
    #: Perfil competitivo: con que experiencia, equipo y metodologia se
    #: presento. El puntaje dice cuanto saco; esto dice con que.
    #: NUNCA lleva nombres de personas: del equipo se guardan cuantos y
    #: de que especialidad. El acta suele nombrarlos, y son terceros.
    perfil: Mapped[dict | None] = mapped_column(JSON)

    #: Documento, pagina y fragmento de donde salio (regla dura n.3).
    fuente_documento: Mapped[str | None] = mapped_column(String(300))
    fuente_pagina: Mapped[int | None] = mapped_column(Integer)
    fuente_fragmento: Mapped[str | None] = mapped_column(Text)

    @property
    def verificable(self) -> bool:
        return bool(self.fuente_documento and self.fuente_pagina)

    @property
    def fuente_legible(self) -> str:
        if not self.verificable:
            return "sin fuente"
        return f"{self.fuente_documento}, p. {self.fuente_pagina}"

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Oferta {self.nombre[:28]} {self.puntaje_total}>"


class CuadroDeOfertas(ModeloBase):
    """Lo que el portal publica tras la apertura: quien oferto cuanto.

    Separado de `EvaluacionLicitacion` a proposito. El cuadro de ofertas es
    dato duro del portal; la evaluacion la extrae un modelo del acta. Si se
    mezclaran en una tabla no se podria saber cual dato viene de donde, y la
    regla es que ningun dato de IA se muestre sin su origen al lado.
    """

    __tablename__ = "cuadros_de_ofertas"

    licitacion_codigo: Mapped[str] = mapped_column(String(40), index=True, unique=True)
    estado: Mapped[str] = mapped_column(String(30), default="ok")
    mensaje: Mapped[str] = mapped_column(Text, default="")
    # [{proveedor, total, estado, anexos: [...]}]
    ofertas: Mapped[list] = mapped_column(JSON, default=list)
    # [{numero, nombre, cantidad, especificaciones, precios: [...]}]
    lineas: Mapped[list] = mapped_column(JSON, default=list)
    recortes_personales: Mapped[int] = mapped_column(Integer, default=0)
    traido_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC, default=None)

    @property
    def itemizado(self) -> bool:
        """Varias lineas: el desglose dice algo que el total no dice."""
        return len(self.lineas or []) > 1

    @property
    def mas_barato(self) -> str:
        con_total = [o for o in (self.ofertas or []) if o.get("total")]
        if not con_total:
            return ""
        return min(con_total, key=lambda o: o["total"])["proveedor"]


# --- Matriz de decisión go/no-go (RF-3.4) -----------------------------------


class MatrizDecision(ModeloBase, Auditable):
    """La matriz con la que se puntúa si conviene postular.

    Los pesos los pone la empresa, no el sistema. Los umbrales también: lo que
    para una consultora es «conviene» para otra es «mirar».
    """

    __tablename__ = "matrices_decision"

    nombre: Mapped[str] = mapped_column(String(120))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    activa: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    umbral_conviene: Mapped[float] = mapped_column(Float, default=70.0)
    umbral_descarta: Mapped[float] = mapped_column(Float, default=40.0)


class CriterioDecision(ModeloBase, Auditable):
    """Un criterio con su peso. Editable sin tocar código (RF-3.4)."""

    __tablename__ = "criterios_decision"
    __table_args__ = (Index("ix_criterio_matriz_codigo", "matriz_id", "codigo"),)

    matriz_id: Mapped[int] = mapped_column(Integer, index=True)
    codigo: Mapped[str] = mapped_column(String(40))
    nombre: Mapped[str] = mapped_column(String(160))
    peso: Mapped[float] = mapped_column(Float, default=0.0)
    #: Nombre de la regla automática en `filtro.REGLAS`. Vacío = lo pone una persona.
    regla: Mapped[str] = mapped_column(String(40), default="")
    parametros: Mapped[dict] = mapped_column(JSON, default=dict)
    #: Qué mirar al puntuarlo a mano. Sin esto, cada persona puntúa otra cosa.
    ayuda: Mapped[str] = mapped_column(Text, default="")
    orden: Mapped[int] = mapped_column(Integer, default=0)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def automatico(self) -> bool:
        return bool(self.regla)


class NotaDecision(ModeloBase, Auditable):
    """La nota que una persona le puso a un criterio en una licitación.

    Solo las manuales se guardan. Las automáticas se recalculan cada vez: si
    se congelaran, cambiar un peso o traer un dato nuevo del portal dejaría
    notas viejas conviviendo con nuevas y nadie sabría cuál está mirando.
    """

    __tablename__ = "notas_decision"
    __table_args__ = (
        Index("ix_nota_licitacion_criterio", "licitacion_codigo", "criterio_codigo"),
    )

    licitacion_codigo: Mapped[str] = mapped_column(String(40), index=True)
    criterio_codigo: Mapped[str] = mapped_column(String(40))
    nota: Mapped[float] = mapped_column(Float)
    comentario: Mapped[str] = mapped_column(Text, default="")


class DecisionLicitacion(ModeloBase, Auditable):
    """Qué se decidió y por qué. El score sugiere; la persona decide."""

    __tablename__ = "decisiones_licitacion"

    licitacion_codigo: Mapped[str] = mapped_column(String(40), index=True, unique=True)
    #: "postular" | "descartar". Vacío mientras no se decide.
    decision: Mapped[str] = mapped_column(String(20), default="")
    #: Obligatorio al decidir: una decisión sin motivo no se puede revisar después.
    motivo: Mapped[str] = mapped_column(Text, default="")
    #: La nota al momento de decidir, para poder contrastarla con el resultado.
    nota_al_decidir: Mapped[float | None] = mapped_column(Float, default=None)
    cobertura_al_decidir: Mapped[float | None] = mapped_column(Float, default=None)
    decidido_en: Mapped[datetime | None] = mapped_column(FechaHoraUTC, default=None)

    @property
    def decidida(self) -> bool:
        return bool(self.decision)
