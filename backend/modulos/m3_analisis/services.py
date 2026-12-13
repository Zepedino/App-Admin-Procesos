"""Servicios de M3 - analisis de bases y conversacion.

El texto de los documentos lo entrega M2, pero este modulo no importa a M2:
lo pide al nucleo por el catalogo. Es la misma inversion de siempre, y lo que
permite que M3 funcione aunque M2 cambie por dentro.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.conectores.ia import OrigenDocumento, SolicitudAnalisis, obtener_llm
from backend.conectores.portal import obtener_portal
from backend.modulos.m3_analisis import filtro
from backend.modulos.m3_analisis.models import (
    Analisis,
    CriterioDecision,
    CuadroDeOfertas,
    DatoExtraido,
    DecisionLicitacion,
    EstadoAnalisis,
    EvaluacionLicitacion,
    MatrizDecision,
    MensajeChat,
    NotaDecision,
    OfertaEvaluada,
    TipoDato,
)
from backend.nucleo.auditoria import registrar
from backend.nucleo.catalogo import buscar, listar
from backend.nucleo.contexto import actor_o_sistema
from backend.nucleo.errors import DatoSensibleBloqueado
from backend.nucleo.eventos import BUS, Eventos
from backend.nucleo.logging import obtener_logger
from backend.nucleo.modelo_base import ahora_utc

log = obtener_logger(__name__)


@dataclass
class ResultadoAnalisis:
    analisis: Analisis | None = None
    datos: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.error == ""


def _a_texto(valor) -> str | None:
    """Normaliza lo que devuelve el modelo a texto.

    El prompt pide una cadena, pero los modelos devuelven a veces una lista de
    frases para el mismo campo. Guardar la lista tal cual revienta al escribir
    en la base, y rechazar la respuesta entera por eso seria tirar un analisis
    que por lo demas salio bien.
    """
    if valor is None:
        return None
    if isinstance(valor, str):
        return valor.strip() or None
    if isinstance(valor, (list, tuple)):
        partes = [_a_texto(v) for v in valor]
        return " ".join(p for p in partes if p) or None
    if isinstance(valor, dict):
        return " ".join(str(v) for v in valor.values() if v) or None
    return str(valor)


def _a_lista(valor) -> list:
    """Lo contrario: lo que deberia ser lista a veces llega como una cadena."""
    if valor is None:
        return []
    if isinstance(valor, (list, tuple)):
        return [str(v) for v in valor if v]
    if isinstance(valor, str):
        return [valor] if valor.strip() else []
    return [str(valor)]


def _nombres_de(adjuntos: list) -> str:
    """Texto minimo para que el modelo pueda citar un PDF que va adjunto."""
    if not adjuntos:
        return ""
    lineas = ["Documentos adjuntos (escaneados, léelos directamente):"]
    lineas += [f"===== {a.nombre} =====" for a in adjuntos]
    return chr(10).join(lineas)


def _contexto_documental(codigo: str) -> tuple[str, int, list]:
    """Pide a quien tenga los documentos su texto y sus escaneados.

    Devuelve (texto, cuantos_con_texto, adjuntos). Pasa por el catalogo del
    nucleo, no por un import de M2: este modulo no sabe quien guarda los
    archivos, solo que alguien publica su contenido.

    Los escaneados van como ArchivoAdjunto: no tienen texto que extraer, pero
    el modelo los lee. Solo se incluyen si NO hay texto, porque mandar PDF
    cuesta decenas de veces mas tokens que el mismo contenido en texto.
    """
    from backend.conectores.ia.base import ArchivoAdjunto, OrigenDocumento

    ficha = buscar("documentos_texto", codigo)
    if ficha is None:
        return "", 0, []

    texto = ficha.datos.get("texto", "")
    con_texto = int(ficha.datos.get("documentos", 0))
    adjuntos = []

    if not texto.strip():
        # Solo entonces vale la pena pagar el PDF: sin esto, unas bases
        # escaneadas no se podrian analizar en absoluto.
        for e in (ficha.datos.get("escaneados") or [])[:5]:
            # Solo los que el sistema bajo del portal publico se mandan a
            # ciegas. Uno subido a mano podria ser cualquier cosa, incluida
            # una planilla con nombres: ese lo bloquea la guarda.
            publico = e.get("origen") == "portal"
            adjuntos.append(
                ArchivoAdjunto(
                    nombre=e["nombre"],
                    datos=e["datos"],
                    origen=(
                        OrigenDocumento.PORTAL_PUBLICO
                        if publico
                        else OrigenDocumento.INTERNO
                    ),
                )
            )

    return texto, con_texto, adjuntos


# --- Analisis ----------------------------------------------------------------


def analizar(s: Session, codigo: str) -> ResultadoAnalisis:
    """Lee las bases y extrae los datos que la API no entrega.

    Gasta dos llamadas al modelo: una para los datos clave y otra para el
    resumen. Se podrian juntar, pero separarlas hace que un fallo en una no
    tire la otra, y que el prompt de cada tarea quepa entero en la atencion
    del modelo.
    """
    codigo = codigo.strip().upper()
    texto, n_docs, adjuntos = _contexto_documental(codigo)

    analisis = s.execute(
        select(Analisis).where(Analisis.licitacion_codigo == codigo)
    ).scalar_one_or_none()
    if analisis is None:
        analisis = Analisis(licitacion_codigo=codigo)
        s.add(analisis)

    analisis.ejecutado_en = ahora_utc()
    analisis.documentos_usados = n_docs
    analisis.palabras_enviadas = len(texto.split())

    if not texto.strip() and not adjuntos:
        analisis.estado = EstadoAnalisis.SIN_TEXTO
        analisis.error = (
            "No hay texto que leer. Carga las bases en Documentos; si el PDF "
            "está escaneado hace falta OCR, que todavía no está conectado."
        )
        s.flush()
        return ResultadoAnalisis(analisis=analisis, error=analisis.error)

    llm = obtener_llm()
    analisis.estado = EstadoAnalisis.EN_CURSO
    s.flush()

    from backend.conectores.ia.base import SolicitudAnalisis

    # Las bases son documentos publicos: cumplen la regla dura 1. La guarda de
    # `analizar()` lo comprueba igualmente antes de enviar nada.
    origen = OrigenDocumento.PORTAL_PUBLICO

    try:
        datos_ia = llm.analizar(SolicitudAnalisis(
            tarea="datos_clave",
            # Los nombres van en el texto aunque el contenido vaya adjunto:
            # sin ellos el modelo no sabe como se llama el PDF que esta
            # leyendo y no puede citarlo.
            texto=texto or _nombres_de(adjuntos),
            origen=origen, referencia=codigo, adjuntos=adjuntos))
    except DatoSensibleBloqueado as exc:
        analisis.estado = EstadoAnalisis.ERROR
        analisis.error = f"Bloqueado por seguridad: {exc}"
        s.flush()
        log.error("analisis bloqueado por datos sensibles", extra={"codigo": codigo})
        return ResultadoAnalisis(analisis=analisis, error=analisis.error)

    if not datos_ia.ok:
        analisis.estado = EstadoAnalisis.ERROR
        analisis.error = datos_ia.error
        s.flush()
        return ResultadoAnalisis(analisis=analisis, error=datos_ia.error)

    analisis.modelo = datos_ia.modelo
    analisis.prompt_version = datos_ia.prompt_version
    analisis.tokens_entrada = datos_ia.tokens_entrada
    analisis.tokens_salida = datos_ia.tokens_salida

    cuantos = _guardar_datos(s, codigo, analisis, datos_ia.texto_libre)

    # Resumen: si falla, los datos clave ya estan guardados y siguen sirviendo.
    try:
        resumen_ia = llm.analizar(SolicitudAnalisis(
            tarea="resumen", texto=texto, origen=origen, referencia=codigo,
            adjuntos=adjuntos))
        if resumen_ia.ok:
            from backend.conectores.ia.gemini import ProveedorGemini

            bloque = ProveedorGemini.extraer_json(resumen_ia.texto_libre) or {}
            if isinstance(bloque, dict):
                analisis.objeto = _a_texto(bloque.get("objeto"))
                analisis.resumen = _a_texto(bloque.get("resumen"))
                analisis.puntos_atencion = _a_lista(bloque.get("puntos_atencion"))
                analisis.a_favor = _a_lista(bloque.get("a_favor"))
    except Exception:
        log.exception("el resumen fallo; los datos clave se conservan",
                      extra={"codigo": codigo})

    analisis.estado = EstadoAnalisis.LISTO
    analisis.error = None
    s.flush()

    registrar(
        s, accion="analizar", entidad="Licitacion", entidad_id=codigo,
        valor_nuevo=f"{cuantos} datos extraidos",
        motivo=f"analisis con {analisis.modelo} ({analisis.prompt_version})",
        modulo="m3_analisis",
    )
    BUS.emitir(Eventos.ANALISIS_IA_COMPLETADO, origen="m3_analisis",
               codigo=codigo, datos=cuantos)
    log.info("analisis completado", extra={"codigo": codigo, "datos": cuantos})
    return ResultadoAnalisis(analisis=analisis, datos=cuantos)


def _guardar_datos(s: Session, codigo: str, analisis: Analisis, salida: str) -> int:
    """Convierte el JSON del modelo en filas, descartando lo que no trae fuente."""
    from backend.conectores.ia.gemini import ProveedorGemini

    bloque = ProveedorGemini.extraer_json(salida)
    if not isinstance(bloque, dict):
        log.warning("la IA no devolvio JSON utilizable", extra={"codigo": codigo})
        return 0

    # Se borra lo anterior de esta licitacion: un analisis nuevo reemplaza al
    # viejo. Las correcciones humanas se pierden a proposito, porque se
    # hicieron sobre otra lectura y mezclarlas seria peor.
    for viejo in s.execute(
        select(DatoExtraido).where(DatoExtraido.licitacion_codigo == codigo)
    ).scalars().all():
        s.delete(viejo)

    creados = 0

    def agregar(tipo: TipoDato, etiqueta: str, valor, fuente: dict, detalle=None):
        nonlocal creados
        valor = _a_texto(valor)
        if not valor:
            return
        s.add(DatoExtraido(
            licitacion_codigo=codigo,
            analisis_id=analisis.id,
            tipo=tipo,
            etiqueta=etiqueta,
            valor=valor,
            detalle=detalle,
            documento=(fuente or {}).get("documento"),
            pagina=(fuente or {}).get("pagina"),
            fragmento=(fuente or {}).get("fragmento"),
        ))
        creados += 1

    def fuente_de(d: dict) -> dict:
        return {
            "documento": d.get("documento") or analisis.licitacion_codigo,
            "pagina": d.get("pagina"),
            "fragmento": d.get("fragmento"),
        }

    monto = bloque.get("monto") or {}
    if isinstance(monto, dict):
        agregar(TipoDato.MONTO, "Monto", monto.get("valor"), fuente_de(monto),
                {"moneda": monto.get("moneda"), "naturaleza": monto.get("naturaleza")})

    visita = bloque.get("visita_terreno") or {}
    if isinstance(visita, dict) and visita.get("hay"):
        etq = "Visita a terreno" + (" (OBLIGATORIA)" if visita.get("obligatoria") else "")
        agregar(TipoDato.VISITA_TERRENO, etq,
                visita.get("fecha") or "sí, sin fecha indicada", fuente_de(visita),
                {"obligatoria": visita.get("obligatoria"), "lugar": visita.get("lugar")})

    for g in bloque.get("garantias") or []:
        if isinstance(g, dict):
            agregar(TipoDato.GARANTIA, f"Garantía: {g.get('tipo', 'otra')}",
                    g.get("monto"), fuente_de(g), {"vigencia": g.get("vigencia")})

    for clave, tipo, etq in (
        ("plazo_ejecucion", TipoDato.PLAZO, "Plazo de ejecución"),
        ("forma_pago", TipoDato.FORMA_PAGO, "Forma de pago"),
        ("experiencia_minima", TipoDato.EXPERIENCIA, "Experiencia mínima"),
    ):
        d = bloque.get(clave) or {}
        if isinstance(d, dict):
            agregar(tipo, etq, d.get("valor") or d.get("descripcion"), fuente_de(d))

    for c in bloque.get("criterios_evaluacion") or []:
        if isinstance(c, dict):
            agregar(TipoDato.CRITERIO_EVALUACION, c.get("nombre", "Criterio"),
                    c.get("ponderacion"), fuente_de(c))

    s.flush()
    return creados


def datos_de(s: Session, codigo: str) -> list[DatoExtraido]:
    return list(
        s.execute(
            select(DatoExtraido)
            .where(DatoExtraido.licitacion_codigo == codigo.strip().upper())
            .order_by(DatoExtraido.tipo, DatoExtraido.id)
        ).scalars().all()
    )


def analisis_de(s: Session, codigo: str) -> Analisis | None:
    return s.execute(
        select(Analisis).where(Analisis.licitacion_codigo == codigo.strip().upper())
    ).scalar_one_or_none()


def corregir_dato(s: Session, dato_id: int, nuevo_valor: str) -> DatoExtraido | None:
    """Regla dura 5: la correccion humana queda registrada.

    Con el tiempo, cuantas correcciones hay sobre cuantos datos dice que tan
    fiable es el modelo de verdad, en lugar de por impresion.
    """
    dato = s.get(DatoExtraido, dato_id)
    if dato is None:
        return None
    actor = actor_o_sistema()
    anterior = dato.valor_vigente
    dato.valor_corregido = nuevo_valor.strip() or None
    dato.corregido_por = actor.identificador
    dato.corregido_en = ahora_utc()
    registrar(
        s, accion="corregir_dato_ia", entidad="DatoExtraido", entidad_id=dato_id,
        campo=dato.tipo, valor_anterior=anterior, valor_nuevo=nuevo_valor,
        motivo="corrección humana sobre un dato extraído por IA",
        modulo="m3_analisis",
    )
    return dato


def descartar_dato(s: Session, dato_id: int) -> DatoExtraido | None:
    dato = s.get(DatoExtraido, dato_id)
    if dato is not None:
        dato.descartado = True
        dato.corregido_por = actor_o_sistema().identificador
        dato.corregido_en = ahora_utc()
    return dato


# --- Chat --------------------------------------------------------------------


def preguntar(s: Session, codigo: str, pregunta: str) -> MensajeChat:
    """Responde una pregunta usando solo los documentos de esa licitacion."""
    codigo = codigo.strip().upper()
    pregunta = pregunta.strip()

    mensaje = MensajeChat(licitacion_codigo=codigo, pregunta=pregunta)
    s.add(mensaje)

    if not pregunta:
        mensaje.error = "La pregunta está vacía."
        return mensaje

    texto, n_docs, adjuntos = _contexto_documental(codigo)
    mensaje.documentos_usados = n_docs or len(adjuntos)

    if not texto.strip() and not adjuntos:
        mensaje.error = (
            "No hay documentos cargados para esta licitación. El chat solo "
            "responde con lo que esté en las bases, así que primero hay que "
            "cargarlas en Documentos."
        )
        return mensaje

    if not texto.strip():
        # Las bases son fotos. Se mandan los PDF tal cual y el modelo los lee.
        texto = _nombres_de(adjuntos)

    try:
        r = obtener_llm().conversar_sobre(
            pregunta,
            texto,
            OrigenDocumento.PORTAL_PUBLICO,
            referencia=codigo,
            adjuntos=adjuntos,
        )
    except DatoSensibleBloqueado as exc:
        mensaje.error = f"Bloqueado por seguridad: {exc}"
        log.error("chat bloqueado por datos sensibles", extra={"codigo": codigo})
        return mensaje

    if r.ok:
        mensaje.respuesta = r.texto_libre
        mensaje.modelo = r.modelo
        mensaje.prompt_version = r.prompt_version
        mensaje.tokens_entrada = r.tokens_entrada
        mensaje.tokens_salida = r.tokens_salida
    else:
        mensaje.error = r.error

    s.flush()
    return mensaje


def conversacion_de(s: Session, codigo: str, limite: int = 40) -> list[MensajeChat]:
    filas = list(
        s.execute(
            select(MensajeChat)
            .where(MensajeChat.licitacion_codigo == codigo.strip().upper())
            .order_by(MensajeChat.creado_en.desc())
            .limit(limite)
        ).scalars().all()
    )
    return list(reversed(filas))


def borrar_conversacion(s: Session, codigo: str) -> int:
    filas = s.execute(
        select(MensajeChat).where(
            MensajeChat.licitacion_codigo == codigo.strip().upper())
    ).scalars().all()
    for f in filas:
        s.delete(f)
    return len(filas)


# --- Evaluacion comparativa: por que gano quien gano -------------------------


@dataclass(slots=True)
class Brecha:
    """Donde se decidio la licitacion, criterio a criterio."""

    codigo: str
    nombre: str
    ponderacion: float | None
    nuestro: float | None
    del_ganador: float | None
    diferencia: float

    @property
    def decisiva(self) -> bool:
        return self.diferencia > 0


def evaluacion_de(s: Session, codigo: str) -> EvaluacionLicitacion | None:
    codigo = codigo.strip().upper()
    return s.execute(
        select(EvaluacionLicitacion).where(
            EvaluacionLicitacion.licitacion_codigo == codigo
        )
    ).scalar_one_or_none()


def ofertas_de(s: Session, codigo: str) -> list[OfertaEvaluada]:
    codigo = codigo.strip().upper()
    filas = list(
        s.execute(
            select(OfertaEvaluada).where(OfertaEvaluada.licitacion_codigo == codigo)
        ).scalars()
    )
    # El adjudicado primero; despues por puntaje descendente.
    return sorted(
        filas, key=lambda o: (not o.adjudicado, -(o.puntaje_total or 0))
    )


def _solo_digitos(valor) -> int | None:
    if valor is None:
        return None
    digitos = re.sub(r"[^\d]", "", str(valor))
    return int(digitos) if digitos else None


def extraer_evaluacion(s: Session, codigo: str) -> EvaluacionLicitacion:
    """Reconstruye criterios, pesos y el puntaje de cada oferente.

    Es lo que la API no da: ella entrega el monto adjudicado y cuantos se
    presentaron, pero no COMO se repartieron los puntos. Sin eso, "perdimos"
    no se puede convertir en "perdimos en experiencia profesional".
    """
    codigo = codigo.strip().upper()
    texto, n_docs, adjuntos = _contexto_documental(codigo)

    fila = evaluacion_de(s, codigo)
    if fila is None:
        fila = EvaluacionLicitacion(licitacion_codigo=codigo)
        s.add(fila)
    fila.extraido_en = ahora_utc()
    fila.error = None

    if not texto.strip() and not adjuntos:
        fila.error = (
            "No hay documentos cargados. El acta de evaluacion es la que trae "
            "los puntajes: descargala con «Descargar los anexos del portal»."
        )
        s.flush()
        return fila

    if not texto.strip():
        texto = _nombres_de(adjuntos)

    try:
        r = obtener_llm().analizar(
            SolicitudAnalisis(
                tarea="evaluacion",
                texto=texto,
                origen=OrigenDocumento.PORTAL_PUBLICO,
                referencia=codigo,
                adjuntos=adjuntos,
            )
        )
    except DatoSensibleBloqueado as exc:
        fila.error = f"Bloqueado por seguridad: {exc}"
        log.error("evaluacion bloqueada", extra={"codigo": codigo})
        s.flush()
        return fila

    if not r.ok:
        fila.error = r.error
        s.flush()
        return fila

    datos = obtener_llm().extraer_json(r.texto_libre or "") or {}
    if not isinstance(datos, dict):
        fila.error = "El modelo no devolvio el JSON esperado."
        s.flush()
        return fila

    fila.criterios = datos.get("criterios") or []
    fila.formula_precio = _a_texto(datos.get("formula_precio"))
    fila.observaciones = _a_texto(datos.get("observaciones"))
    fila.modelo = r.modelo
    fila.prompt_version = r.prompt_version

    # Las ofertas se reemplazan enteras: una extraccion parcial mezclada con
    # la anterior daria una comparacion que no corresponde a ningun acta.
    for vieja in ofertas_de(s, codigo):
        s.delete(vieja)
    s.flush()

    for o in datos.get("oferentes") or []:
        fuente = o.get("fuente") or {}
        s.add(
            OfertaEvaluada(
                licitacion_codigo=codigo,
                # El prompt pide no incluir RUT; por si acaso, se recorta.
                nombre=re.sub(
                    r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b", "", str(o.get("nombre") or "")
                ).strip(" -,")[:300]
                or "(sin nombre)",
                adjudicado=bool(o.get("adjudicado")),
                monto_ofertado=_solo_digitos(o.get("monto_ofertado")),
                plazo_ofertado=_a_texto(o.get("plazo_ofertado")),
                puntaje_total=(
                    float(o["puntaje_total"])
                    if isinstance(o.get("puntaje_total"), (int, float))
                    else None
                ),
                puntajes=o.get("puntajes") or {},
                fuente_documento=_a_texto(fuente.get("documento")),
                fuente_pagina=(
                    int(fuente["pagina"])
                    if isinstance(fuente.get("pagina"), (int, float))
                    else None
                ),
                fuente_fragmento=_a_texto(fuente.get("fragmento")),
            )
        )

    s.flush()
    registrar(
        s,
        accion="extraer_evaluacion",
        entidad="licitacion",
        entidad_id=codigo,
        campo="evaluacion",
        valor_nuevo=f"{len(fila.criterios or [])} criterios",
        motivo=f"{len(datos.get('oferentes') or [])} oferentes, {n_docs} documentos",
        modulo="m3_analisis",
    )
    log.info(
        "evaluacion extraida",
        extra={"codigo": codigo, "criterios": len(fila.criterios or [])},
    )
    return fila


# --- Perfil competitivo y comparacion profunda -----------------------------
#
# Hace falta decirlo claro: EL PORTAL NO PUBLICA LOS ARCHIVOS QUE SUBIO CADA
# OFERENTE. En el cuadro de ofertas aparece el nombre de las categorias que
# presento ("Anexos Tecnicos", "Anexos Economico") como texto, sin enlace y
# sin icono: se verifico guardando el HTML de la fila. Lo unico publico sobre
# la propuesta de cada uno es lo que el comprador cuenta en el acta de
# evaluacion. De ahi sale todo esto.


def _perfil_vacio(nombre: str) -> dict:
    return {"nombre": nombre, "sin_datos": True}


def extraer_perfiles(s: Session, codigo: str) -> EvaluacionLicitacion:
    """Con que se presento cada oferente, mas alla del puntaje.

    Segunda llamada al modelo, a proposito: "quien gano" y "con que se gana
    aqui" son dos preguntas distintas y la segunda sirve ANTES de postular.
    Juntarlas en un prompt daria una respuesta peor en las dos.

    Requiere que la evaluacion ya este extraida: los perfiles se enganchan a
    los oferentes por nombre, y sin ellos no hay a quien engancharlos.
    """
    codigo = codigo.strip().upper()
    fila = evaluacion_de(s, codigo)
    ofertas = ofertas_de(s, codigo)

    if fila is None or not ofertas:
        if fila is None:
            fila = EvaluacionLicitacion(licitacion_codigo=codigo)
            s.add(fila)
        fila.error = (
            "Primero hay que extraer la evaluacion: los perfiles se enganchan "
            "a los oferentes que salen del acta."
        )
        s.flush()
        return fila

    texto, n_docs, adjuntos = _contexto_documental(codigo)
    if not texto.strip() and not adjuntos:
        fila.error = (
            "No hay documentos cargados. El acta de evaluacion es la que "
            "describe la propuesta de cada oferente."
        )
        s.flush()
        return fila
    if not texto.strip():
        texto = _nombres_de(adjuntos)

    try:
        r = obtener_llm().analizar(
            SolicitudAnalisis(
                tarea="perfiles",
                texto=texto,
                origen=OrigenDocumento.PORTAL_PUBLICO,
                referencia=codigo,
                adjuntos=adjuntos,
            )
        )
    except DatoSensibleBloqueado as exc:
        fila.error = f"Bloqueado por seguridad: {exc}"
        log.error("perfiles bloqueados", extra={"codigo": codigo})
        s.flush()
        return fila

    if not r.ok:
        fila.error = r.error
        s.flush()
        return fila

    datos = obtener_llm().extraer_json(r.texto_libre or "") or {}
    if not isinstance(datos, dict):
        fila.error = "El modelo no devolvio el JSON esperado para los perfiles."
        s.flush()
        return fila

    fila.error = None
    fila.que_pesa = _a_texto(datos.get("que_pesa_en_este_organismo"))

    # Se cruza por nombre, tolerando mayusculas y espacios: el acta no siempre
    # escribe igual el mismo oferente en dos tablas distintas.
    por_nombre = {_clave_nombre(o.nombre): o for o in ofertas}
    enganchados = 0
    for bruto in datos.get("oferentes") or []:
        nombre = _sin_rut(str(bruto.get("nombre") or ""))
        destino = por_nombre.get(_clave_nombre(nombre))
        if destino is None:
            continue
        destino.perfil = _perfil_limpio(bruto)
        enganchados += 1

    for o in ofertas:
        if not o.perfil:
            o.perfil = _perfil_vacio(o.nombre)

    s.flush()
    registrar(
        s,
        accion="extraer_perfiles",
        entidad="licitacion",
        entidad_id=codigo,
        campo="perfiles",
        valor_nuevo=f"{enganchados} de {len(ofertas)} oferentes",
        motivo=f"{n_docs} documentos",
        modulo="m3_analisis",
    )
    log.info(
        "perfiles extraidos",
        extra={"codigo": codigo, "enganchados": enganchados},
    )
    return fila


def _clave_nombre(valor: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (valor or "").casefold())


def _sin_rut(valor: str) -> str:
    return re.sub(r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b", "", valor).strip(" -,")


def _perfil_limpio(bruto: dict) -> dict:
    """Deja pasar solo los campos previstos, sin nombres de personas.

    El prompt ya pide no nombrar a nadie, pero el modelo lee actas que SI
    nombran al equipo completo de cada competidor. La guarda esta aqui, antes
    de guardar, porque un prompt es una peticion y esto es el borde.
    """
    equipo = []
    for m in bruto.get("equipo") or []:
        if not isinstance(m, dict):
            continue
        cantidad = m.get("cantidad")
        equipo.append(
            {
                "especialidad": _a_texto(m.get("especialidad")) or "sin especificar",
                "cantidad": int(cantidad) if isinstance(cantidad, (int, float)) else None,
                "dedicacion": _a_texto(m.get("dedicacion")),
            }
        )

    def entero(clave):
        v = bruto.get(clave)
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    fuente = bruto.get("fuente") or {}
    return {
        "nombre": _sin_rut(str(bruto.get("nombre") or "")),
        "anos_experiencia": entero("anos_experiencia"),
        "contratos_similares": entero("contratos_similares"),
        "equipo": equipo,
        "profesionales": sum(m["cantidad"] or 0 for m in equipo) or None,
        "metodologia": _sin_rut(_a_texto(bruto.get("metodologia")) or "") or None,
        "fortalezas": [_sin_rut(str(x)) for x in _a_lista(bruto.get("fortalezas"))],
        "debilidades": [_sin_rut(str(x)) for x in _a_lista(bruto.get("debilidades"))],
        "documento": _a_texto(fuente.get("documento")),
        "pagina": (
            int(fuente["pagina"])
            if isinstance(fuente.get("pagina"), (int, float))
            else None
        ),
        "fragmento": _sin_rut(_a_texto(fuente.get("fragmento")) or "") or None,
    }


def comparacion_de(s: Session, codigo: str) -> filtro.Comparacion:
    """Compara los oferentes criterio por criterio. Aritmetica, no modelo."""
    codigo = codigo.strip().upper()
    fila = evaluacion_de(s, codigo)
    ofertas = ofertas_de(s, codigo)
    return filtro.comparar(
        (fila.criterios if fila else None) or [],
        [
            {
                "nombre": o.nombre,
                "adjudicado": o.adjudicado,
                "puntaje_total": o.puntaje_total,
                "monto_ofertado": o.monto_ofertado,
                "puntajes": o.puntajes or {},
            }
            for o in ofertas
        ],
    )


def brechas(
    evaluacion: EvaluacionLicitacion, nuestra: OfertaEvaluada, ganadora: OfertaEvaluada
) -> list[Brecha]:
    """Criterio a criterio, cuanto nos sacaron. Ordenado por donde mas duele."""
    salida = []
    for c in evaluacion.criterios or []:
        cod = str(c.get("codigo") or "")
        nuestro = (nuestra.puntajes or {}).get(cod)
        suyo = (ganadora.puntajes or {}).get(cod)
        if not isinstance(nuestro, (int, float)) or not isinstance(suyo, (int, float)):
            continue
        salida.append(
            Brecha(
                codigo=cod,
                nombre=str(c.get("nombre") or cod),
                ponderacion=(
                    float(c["ponderacion"])
                    if isinstance(c.get("ponderacion"), (int, float))
                    else None
                ),
                nuestro=float(nuestro),
                del_ganador=float(suyo),
                diferencia=round(float(suyo) - float(nuestro), 2),
            )
        )
    return sorted(salida, key=lambda b: -b.diferencia)


def resumen_competencia(s: Session) -> dict:
    """Lo que ensenan juntas todas las evaluaciones leidas.

    Una licitacion sola explica una derrota. Varias muestran el patron: que
    pesa de verdad en el rubro y contra quien se compite siempre.
    """
    evaluaciones = list(s.execute(select(EvaluacionLicitacion)).scalars())
    ofertas = list(s.execute(select(OfertaEvaluada)).scalars())

    # Cuanto pesa el precio, licitacion a licitacion.
    pesos = [e.peso_del_precio for e in evaluaciones if e.peso_del_precio is not None]

    # Contra quien se compite, y cuanto gana cada uno.
    rivales: dict[str, dict] = {}
    for o in ofertas:
        r = rivales.setdefault(
            o.nombre, {"nombre": o.nombre, "veces": 0, "ganadas": 0, "montos": []}
        )
        r["veces"] += 1
        r["ganadas"] += 1 if o.adjudicado else 0
        if o.monto_ofertado:
            r["montos"].append(o.monto_ofertado)

    for r in rivales.values():
        r["monto_medio"] = (
            round(sum(r["montos"]) / len(r["montos"])) if r["montos"] else None
        )

    # En que criterio se abre mas distancia entre el ganador y el resto.
    distancias: dict[str, dict] = {}
    for ev in evaluaciones:
        del_codigo = [o for o in ofertas if o.licitacion_codigo == ev.licitacion_codigo]
        ganadora = next((o for o in del_codigo if o.adjudicado), None)
        if ganadora is None or len(del_codigo) < 2:
            continue
        for otra in del_codigo:
            if otra.adjudicado:
                continue
            for b in brechas(ev, otra, ganadora):
                d = distancias.setdefault(
                    b.nombre, {"nombre": b.nombre, "ponderacion": b.ponderacion,
                               "veces": 0, "total": 0.0}
                )
                d["veces"] += 1
                d["total"] += b.diferencia

    for d in distancias.values():
        d["media"] = round(d["total"] / d["veces"], 2) if d["veces"] else 0.0

    # Diferencia de precio entre el ganador y el mas barato: ¿gana el barato?
    gano_el_mas_barato = 0
    comparables = 0
    for ev in evaluaciones:
        con_monto = [
            o for o in ofertas
            if o.licitacion_codigo == ev.licitacion_codigo and o.monto_ofertado
        ]
        ganadora = next((o for o in con_monto if o.adjudicado), None)
        if ganadora is None or len(con_monto) < 2:
            continue
        comparables += 1
        if ganadora.monto_ofertado == min(o.monto_ofertado for o in con_monto):
            gano_el_mas_barato += 1

    return {
        "evaluaciones": sorted(
            evaluaciones, key=lambda e: e.licitacion_codigo, reverse=True
        ),
        "total_evaluaciones": len(evaluaciones),
        "peso_precio_medio": round(sum(pesos) / len(pesos), 1) if pesos else None,
        "peso_precio_min": min(pesos) if pesos else None,
        "peso_precio_max": max(pesos) if pesos else None,
        "rivales": sorted(rivales.values(), key=lambda r: -r["veces"]),
        "distancias": sorted(distancias.values(), key=lambda d: -d["media"]),
        "comparables": comparables,
        "gano_el_mas_barato": gano_el_mas_barato,
    }


def cuadro_de(s: Session, codigo: str) -> CuadroDeOfertas | None:
    codigo = codigo.strip().upper()
    return s.execute(
        select(CuadroDeOfertas).where(CuadroDeOfertas.licitacion_codigo == codigo)
    ).scalar_one_or_none()


def traer_cuadro_de_ofertas(s: Session, codigo: str) -> CuadroDeOfertas:
    """Trae del portal quien oferto cuanto, y el desglose por linea.

    Dato duro: no pasa por el modelo. Sirve ademas para contrastar lo que la
    IA leyo del acta — si los montos no coinciden, uno de los dos esta mal y
    conviene saberlo antes de usarlo para decidir un precio.
    """
    codigo = codigo.strip().upper()
    c = obtener_portal().obtener_comparativa(codigo)

    fila = cuadro_de(s, codigo)
    if fila is None:
        fila = CuadroDeOfertas(licitacion_codigo=codigo)
        s.add(fila)

    fila.estado = str(c.estado)
    fila.mensaje = c.mensaje
    fila.recortes_personales = c.recortes_personales
    fila.traido_en = ahora_utc()
    fila.ofertas = [
        {
            "proveedor": o.proveedor,
            "total": o.total,
            "estado": o.estado,
            "anexos": list(o.anexos),
        }
        for o in c.ofertas
    ]
    fila.lineas = [
        {
            "numero": ln.numero,
            "nombre": ln.nombre,
            "cantidad": ln.cantidad,
            "especificaciones": ln.especificaciones,
            "precios": [dict(p) for p in ln.precios],
        }
        for ln in c.lineas
    ]
    s.flush()

    registrar(
        s,
        accion="traer_cuadro_de_ofertas",
        entidad="licitacion",
        entidad_id=codigo,
        campo="cuadro_de_ofertas",
        valor_nuevo=f"{len(fila.ofertas)} ofertas, {len(fila.lineas)} líneas",
        motivo=f"estado {c.estado}; {c.recortes_personales} RUT descartados",
        modulo="m3_analisis",
    )
    log.info(
        "cuadro de ofertas traído",
        extra={"codigo": codigo, "ofertas": len(fila.ofertas)},
    )
    return fila


def discrepancias_de_monto(
    cuadro: CuadroDeOfertas | None, ofertas: list[OfertaEvaluada]
) -> list[str]:
    """Montos del portal contra montos que la IA leyó del acta.

    Cuando no coinciden hay que mirar antes de usarlos: el portal es el dato
    duro, pero el acta puede traer un monto distinto (con impuestos, o
    corregido), y esa diferencia suele importar.
    """
    if cuadro is None:
        return []
    del_portal = {
        (o.get("proveedor") or "").strip().lower()[:14]: o.get("total")
        for o in (cuadro.ofertas or [])
        if o.get("total")
    }
    avisos = []
    for o in ofertas:
        if not o.monto_ofertado:
            continue
        clave = (o.nombre or "").strip().lower()[:14]
        suyo = del_portal.get(clave)
        if suyo and suyo != o.monto_ofertado:
            avisos.append(
                f"{o.nombre}: el portal dice ${suyo:,} y el acta ${o.monto_ofertado:,}"
                .replace(",", ".")
            )
    return avisos


# --- Matriz de decisión go/no-go (RF-3.4) -----------------------------------


def matriz_activa(s: Session) -> MatrizDecision | None:
    return s.execute(
        select(MatrizDecision).where(MatrizDecision.activa.is_(True))
    ).scalars().first()


def criterios_de(s: Session, matriz_id: int) -> list[CriterioDecision]:
    return list(
        s.execute(
            select(CriterioDecision)
            .where(
                CriterioDecision.matriz_id == matriz_id,
                CriterioDecision.activo.is_(True),
            )
            .order_by(CriterioDecision.orden, CriterioDecision.id)
        ).scalars()
    )


def _dias_hasta(fecha) -> int | None:
    if not fecha:
        return None
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return (fecha - ahora_utc()).days


def _oferentes_tipicos(s: Session, organismo_id: int | None) -> float | None:
    """Cuántos se presentan, en promedio, en los cuadros ya leídos.

    No se filtra por organismo todavía: con pocos cuadros leídos, filtrar deja
    cero datos y el criterio se apagaría siempre. Cuando haya volumen, aquí es
    donde se acota.
    """
    cuadros = list(s.execute(select(CuadroDeOfertas)).scalars())
    cuentas = [len(c.ofertas or []) for c in cuadros if c.ofertas]
    return round(sum(cuentas) / len(cuentas), 1) if cuentas else None


def datos_para_la_matriz(s: Session, codigo: str) -> dict:
    """Reúne lo que las reglas necesitan, sin que M3 conozca a M1 ni a M2.

    Cada dato viene de donde ya vive: el catálogo publica lo de los otros
    módulos y lo propio sale de las tablas de M3. Lo que no esté, falta — y el
    criterio correspondiente lo dirá en vez de puntuar a ciegas.
    """
    codigo = codigo.strip().upper()
    datos: dict = {"codigo": codigo}

    ficha = buscar("licitacion", codigo)
    if ficha:
        datos["monto"] = ficha.datos.get("monto_estimado")
        datos["dias_para_cierre"] = _dias_hasta(ficha.datos.get("fecha_cierre"))
        datos["puntaje_radar"] = ficha.datos.get("puntaje_radar")
        datos["palabras_radar"] = ficha.datos.get("palabras_radar") or []
        datos["organismo_id"] = ficha.datos.get("organismo_id")

    portal = buscar("ficha_portal", codigo)
    if portal:
        datos["reclamos_pago_12m"] = portal.datos.get("reclamos_pago_12m")

    # Capacidad y caja son de M4. Si no hay equipo cargado el catálogo
    # devuelve None y los criterios lo dirán, en vez de puntuar un cero.
    equipo = buscar("capacidad_equipo", "equipo")
    if equipo:
        datos["personas_libres"] = equipo.datos.get("libres")
        datos["personas_activas"] = equipo.datos.get("activos")
        datos["personas_necesarias"] = equipo.datos.get("necesita")
        datos["caja_disponible"] = equipo.datos.get("caja_disponible")

    # Lo que la IA sacó de las bases pisa al dato de la API: el monto real
    # suele estar solo en las bases, y el plazo nunca viene por API.
    for d in datos_de(s, codigo):
        if d.descartado:
            continue
        crudo = d.valor_corregido or d.valor or ""
        valor = filtro.numero_chileno(crudo)
        if valor is None:
            continue
        if d.tipo == TipoDato.MONTO and filtro.esta_en_pesos(crudo):
            datos["monto"] = valor
        if d.tipo == TipoDato.PLAZO:
            datos["plazo_ejecucion_dias"] = valor

    datos["oferentes_tipicos"] = _oferentes_tipicos(s, datos.get("organismo_id"))
    return datos


def notas_manuales_de(s: Session, codigo: str) -> dict[str, NotaDecision]:
    codigo = codigo.strip().upper()
    return {
        n.criterio_codigo: n
        for n in s.execute(
            select(NotaDecision).where(NotaDecision.licitacion_codigo == codigo)
        ).scalars()
    }


def puntuar(s: Session, codigo: str) -> filtro.Resultado | None:
    """Aplica la matriz activa. Devuelve None si no hay matriz configurada."""
    m = matriz_activa(s)
    if m is None:
        return None
    criterios = [
        filtro.Criterio(
            codigo=c.codigo,
            nombre=c.nombre,
            peso=c.peso,
            regla=c.regla,
            parametros=c.parametros or {},
        )
        for c in criterios_de(s, m.id)
    ]
    manuales = {k: v.nota for k, v in notas_manuales_de(s, codigo).items()}
    return filtro.evaluar(
        criterios,
        datos_para_la_matriz(s, codigo),
        manuales,
        umbral_conviene=m.umbral_conviene,
        umbral_descarta=m.umbral_descarta,
    )


def poner_nota(
    s: Session, codigo: str, criterio_codigo: str, nota: float, comentario: str = ""
) -> NotaDecision:
    """Guarda la nota que una persona le puso a un criterio."""
    codigo = codigo.strip().upper()
    fila = notas_manuales_de(s, codigo).get(criterio_codigo)
    anterior = fila.nota if fila else None
    if fila is None:
        fila = NotaDecision(licitacion_codigo=codigo, criterio_codigo=criterio_codigo)
        s.add(fila)
    fila.nota = max(0.0, min(filtro.TOPE, float(nota)))
    fila.comentario = (comentario or "").strip()[:900]
    s.flush()
    registrar(
        s,
        accion="poner_nota",
        entidad="licitacion",
        entidad_id=codigo,
        campo=f"nota.{criterio_codigo}",
        valor_anterior=str(anterior) if anterior is not None else "",
        valor_nuevo=str(fila.nota),
        motivo=fila.comentario,
        modulo="m3_analisis",
    )
    return fila


def decision_de(s: Session, codigo: str) -> DecisionLicitacion | None:
    codigo = codigo.strip().upper()
    return s.execute(
        select(DecisionLicitacion).where(
            DecisionLicitacion.licitacion_codigo == codigo
        )
    ).scalar_one_or_none()


def decidir(
    s: Session, codigo: str, decision: str, motivo: str
) -> DecisionLicitacion:
    """Registra la decisión humana. El score sugiere; la persona decide.

    El motivo es obligatorio: una decisión sin motivo no se puede revisar
    después, y revisar las decisiones pasadas contra el resultado es justo lo
    que hace que la matriz mejore.
    """
    codigo = codigo.strip().upper()
    motivo = (motivo or "").strip()
    if decision not in ("postular", "descartar"):
        raise ValueError("La decisión solo puede ser «postular» o «descartar».")
    if not motivo:
        raise ValueError("Hay que escribir por qué. Una decisión sin motivo no sirve luego.")

    r = puntuar(s, codigo)
    fila = decision_de(s, codigo)
    if fila is None:
        fila = DecisionLicitacion(licitacion_codigo=codigo)
        s.add(fila)
    anterior = fila.decision
    fila.decision = decision
    fila.motivo = motivo[:1200]
    fila.nota_al_decidir = r.nota_final if r else None
    fila.cobertura_al_decidir = r.cobertura if r else None
    fila.decidido_en = ahora_utc()
    s.flush()

    registrar(
        s,
        accion="decidir",
        entidad="licitacion",
        entidad_id=codigo,
        campo="decision",
        valor_anterior=anterior,
        valor_nuevo=decision,
        motivo=motivo[:400],
        modulo="m3_analisis",
    )
    log.info(
        "decisión registrada",
        extra={"codigo": codigo, "decision": decision, "nota": fila.nota_al_decidir},
    )
    return fila


# --- Ranking por tramos -----------------------------------------------------
#
# Ranquear las 136 juntas no sirve: el criterio de monto hace que las grandes
# salgan siempre arriba y el orden deja de decir nada. Se compara DENTRO del
# tramo, que es como se decide de verdad — una consultoria de 3 meses no
# compite por los mismos recursos que una de tres años.

#: (tope en pesos, etiqueta). El ultimo tramo no tiene tope.
TRAMOS = (
    (50_000_000, "Hasta $50 millones"),
    (200_000_000, "$50 a $200 millones"),
    (500_000_000, "$200 a $500 millones"),
    (None, "Más de $500 millones"),
)
SIN_MONTO = "Sin monto publicado"


def tramo_de(monto: float | None) -> str:
    if not monto:
        return SIN_MONTO
    for tope, etiqueta in TRAMOS:
        if tope is None or monto < tope:
            return etiqueta
    return TRAMOS[-1][1]


@dataclass(slots=True)
class FilaRanking:
    codigo: str
    titulo: str
    organismo: str
    monto: float | None
    dias_para_cierre: int | None
    nota: float | None
    cobertura: float
    recomendacion: str
    decision: str = ""

    @property
    def abierta(self) -> bool:
        return self.dias_para_cierre is not None and self.dias_para_cierre >= 0


def rankear(s: Session, *, solo_abiertas: bool = True) -> dict[str, list[FilaRanking]]:
    """Puntúa todas las licitaciones y las agrupa por tramo de monto.

    Los datos que son iguales para todas —equipo, caja, competencia típica— se
    leen UNA vez y no 136. Sin eso, el ranking tardaba lo suficiente como para
    que nadie lo abriera dos veces.
    """
    m = matriz_activa(s)
    if m is None:
        return {}

    criterios = [
        filtro.Criterio(
            codigo=c.codigo,
            nombre=c.nombre,
            peso=c.peso,
            regla=c.regla,
            parametros=c.parametros or {},
        )
        for c in criterios_de(s, m.id)
    ]

    comunes: dict = {"oferentes_tipicos": _oferentes_tipicos(s, None)}
    equipo = buscar("capacidad_equipo", "equipo")
    if equipo:
        comunes.update(
            personas_libres=equipo.datos.get("libres"),
            personas_activas=equipo.datos.get("activos"),
            personas_necesarias=equipo.datos.get("necesita"),
            caja_disponible=equipo.datos.get("caja_disponible"),
        )

    # Lo propio de cada licitación, también en una pasada por tabla.
    extra: dict[str, dict] = {}
    for d in s.execute(select(DatoExtraido).where(DatoExtraido.descartado.is_(False))).scalars():
        crudo = d.valor_corregido or d.valor or ""
        valor = filtro.numero_chileno(crudo)
        if valor is None:
            continue
        propio = extra.setdefault(d.licitacion_codigo, {})
        if d.tipo == TipoDato.MONTO and filtro.esta_en_pesos(crudo):
            propio["monto"] = valor
        if d.tipo == TipoDato.PLAZO:
            propio["plazo_ejecucion_dias"] = valor

    reclamos: dict[str, int | None] = {}
    for f in listar("ficha_portal") or []:
        reclamos[f.clave] = f.datos.get("reclamos_pago_12m")

    manuales_por_codigo: dict[str, dict[str, float]] = {}
    for n in s.execute(select(NotaDecision)).scalars():
        manuales_por_codigo.setdefault(n.licitacion_codigo, {})[n.criterio_codigo] = n.nota

    decisiones = {
        d.licitacion_codigo: d.decision
        for d in s.execute(select(DecisionLicitacion)).scalars()
    }

    grupos: dict[str, list[FilaRanking]] = {}
    for ficha in listar("licitacion") or []:
        dias = _dias_hasta(ficha.datos.get("fecha_cierre"))
        if solo_abiertas and (dias is None or dias < 0):
            continue

        datos = {
            **comunes,
            "codigo": ficha.clave,
            "monto": ficha.datos.get("monto_estimado"),
            "dias_para_cierre": dias,
            "puntaje_radar": ficha.datos.get("puntaje_radar"),
            "palabras_radar": ficha.datos.get("palabras_radar") or [],
            "reclamos_pago_12m": reclamos.get(ficha.clave),
            **extra.get(ficha.clave, {}),
        }
        r = filtro.evaluar(
            criterios,
            datos,
            manuales_por_codigo.get(ficha.clave),
            umbral_conviene=m.umbral_conviene,
            umbral_descarta=m.umbral_descarta,
        )
        fila = FilaRanking(
            codigo=ficha.clave,
            titulo=ficha.titulo,
            organismo=ficha.datos.get("organismo") or "",
            monto=datos["monto"],
            dias_para_cierre=dias,
            nota=r.nota_final,
            cobertura=r.cobertura,
            recomendacion=r.recomendacion,
            decision=decisiones.get(ficha.clave, ""),
        )
        grupos.setdefault(tramo_de(fila.monto), []).append(fila)

    for filas in grupos.values():
        filas.sort(key=lambda f: (f.nota is None, -(f.nota or 0)))

    # Orden de los tramos: de mayor a menor, y los sin monto al final.
    orden = [e for _, e in reversed(TRAMOS)] + [SIN_MONTO]
    return {e: grupos[e] for e in orden if e in grupos}
