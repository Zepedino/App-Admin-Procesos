"""Interfaz de linea de comandos.

Es la herramienta de operacion y diagnostico. Todo lo que hace un job se puede
hacer desde aqui a mano, que es lo que se necesita cuando algo falla a las 23:15
y hay que reponer un dia.

    python -m backend.consola doctor
    python -m backend.consola init-db
    python -m backend.consola sync-dia 2026-09-04 --limite 20
    python -m backend.consola traer 425-57-LR26
    python -m backend.consola capturar-fixture 425-57-LR26
    python -m backend.consola importar-procedimientos
    python -m backend.consola run-job m1_radar.pull_liviano
    python -m backend.consola estado
    python -m backend.consola serve
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from backend import __version__
from backend.nucleo.config import obtener_config
from backend.nucleo.logging import configurar_logging, obtener_logger

log = obtener_logger("backend.consola")


def _importar_modelos() -> None:
    from backend.app import _importar_modelos as importar

    importar()


def _parsear_dia(texto: str) -> date:
    """Acepta 2026-09-04 y 04092026, que es el formato de la API."""
    texto = texto.strip()
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return datetime.strptime(texto, "%d%m%Y").date()


# --- Comandos ----------------------------------------------------------------


def cmd_doctor(args: argparse.Namespace) -> int:
    """Verifica que el entorno este en condiciones de operar.

    Se ejecuta antes de culpar al codigo: la mayoria de los problemas de estos
    sistemas son de configuracion, no de logica.
    """
    from sqlalchemy import text

    from backend.conectores.archivos import obtener_storage
    from backend.conectores.ia import obtener_llm
    from backend.conectores.mercado_publico import obtener_proveedor
    from backend.nucleo.db import obtener_motor

    cfg = obtener_config()
    problemas: list[str] = []
    avisos: list[str] = []

    print(f"\n  SGL v{__version__}  ·  entorno: {cfg.env}\n")
    print("  CONFIGURACION")
    print(f"    zona horaria         {cfg.timezone}")
    motor_url = cfg.database_url.split("@")[-1] if "@" in cfg.database_url else cfg.database_url
    print(f"    base de datos        {motor_url}")

    if cfg.es_produccion and cfg.secret_key == "dev-inseguro-cambiar":
        problemas.append("APP_SECRET_KEY sigue con el valor por defecto en produccion")

    print("\n  BASE DE DATOS")
    try:
        with obtener_motor().connect() as c:
            c.execute(text("SELECT 1"))
        print("    conexion             ok")
    except Exception as exc:
        problemas.append(f"no se puede conectar a la base de datos: {exc}")
        print(f"    conexion             FALLA — {exc}")

    try:
        from backend.nucleo.migraciones import hay_migraciones_pendientes, version_actual

        if hay_migraciones_pendientes():
            # Sintoma tipico: "no such column". Vale la pena decirlo antes de
            # que el usuario lo descubra con un error a medio camino.
            problemas.append(
                "el esquema de la base esta desactualizado: ejecuta "
                "'python -m backend.consola init-db' antes de operar"
            )
            print(f"    esquema              DESACTUALIZADO (en {version_actual()})")
        else:
            print(f"    esquema              al dia ({version_actual()})")
    except Exception as exc:
        problemas.append(f"no se pudo verificar el esquema de la base: {exc}")

    print("\n  MERCADO PUBLICO")
    proveedor = obtener_proveedor()
    print(f"    proveedor            {proveedor.nombre}")
    print(f"    datos en vivo        {'si' if proveedor.en_vivo else 'NO (respuestas guardadas)'}")
    if not cfg.mp.hay_ticket:
        avisos.append(
            "MP_TICKET no configurado: se opera con fixtures. "
            "Solicitalo con Clave Unica en https://www.chilecompra.cl/api/ ; llega por correo."
        )
    else:
        # Nunca mostrar el ticket completo: queda en la pantalla, en capturas y
        # en los registros de la terminal. Los ultimos 4 caracteres bastan para
        # distinguir dos tickets sin exponer ninguno.
        if cfg.mp.es_ticket_de_pruebas:
            print("    ticket               PUBLICO DE PRUEBAS (cuota compartida)")
            avisos.append(
                "estas usando el ticket publico de pruebas de ChileCompra: los datos "
                "son reales y en vivo, pero la cuota diaria la comparten todos los que "
                "lo usan. Sirve para desarrollar, no para produccion."
            )
        else:
            print(f"    ticket               configurado (...{cfg.mp.ticket.strip()[-4:]})")

    if getattr(args, "probar_api", False):
        problemas.extend(_probar_api_en_vivo(proveedor))
    elif cfg.mp.hay_ticket:
        print("    prueba en vivo       omitida (usa --probar-api; gasta 1 llamada)")
    try:
        cuota = proveedor.estado_cuota()
        print(f"    cuota hoy            {cuota.usadas} / {cuota.tope} ({cuota.porcentaje:.1f}%)")
        if cuota.degradado:
            avisos.append("cuota en modo degradado: solo se refresca lo que cierra en <48h")
    except Exception as exc:
        problemas.append(f"no se pudo leer la cuota: {exc}")

    from backend.nucleo.tiempo import ahora_local, descripcion_ventana_batch, en_ventana_batch

    print(f"    ventana batch        {descripcion_ventana_batch()} "
          f"(ahora {ahora_local():%H:%M} — {'dentro' if en_ventana_batch() else 'fuera'})")

    print("\n  SCRAPER")
    print(f"    habilitado           {'si' if cfg.scraper.habilitado else 'no'}")
    if cfg.scraper.habilitado and not cfg.scraper.contacto_email:
        problemas.append(
            "el scraper esta habilitado sin SCRAPER_CONTACTO_EMAIL: "
            "RF-2.3 exige user-agent identificable con correo de contacto"
        )

    print("\n  IA")
    llm = obtener_llm()
    print(f"    proveedor            {llm.nombre} ({'disponible' if llm.disponible else 'inactivo'})")

    print("\n  ALMACENAMIENTO")
    try:
        storage = obtener_storage()
        print(f"    backend              {storage.nombre}")
    except Exception as exc:
        problemas.append(f"almacenamiento no disponible: {exc}")

    print("\n  MODULOS")
    from backend.modulos import obtener_registro

    for estado, total in obtener_registro().resumen().items():
        print(f"    {estado:<20} {total}")

    print()
    for aviso in avisos:
        print(f"  [aviso]    {aviso}")
    for problema in problemas:
        print(f"  [PROBLEMA] {problema}")
    if not problemas and not avisos:
        print("  Todo en orden.")
    print()
    return 1 if problemas else 0


def _probar_api_en_vivo(proveedor) -> list[str]:
    """Hace UNA llamada real para comprobar que el ticket funciona de verdad.

    Tener el ticket escrito en .env no garantiza nada: puede estar mal copiado,
    o ChileCompra puede estar caida. Esta es la unica forma de responder
    "esta operando en vivo?" sin ambiguedad, y cuesta 1 de las 10.000 diarias.
    """
    from backend.nucleo.errors import CuotaAgotada, ProveedorNoDisponible, RespuestaInesperada
    from backend.nucleo.tiempo import ahora_local

    if not proveedor.en_vivo:
        print("    prueba en vivo       no aplica (proveedor de fixtures)")
        return []

    # Un dia habil reciente: ayer puede ser domingo y devolver poco, pero
    # cualquier respuesta valida demuestra que el ticket es aceptado.
    dia = ahora_local().date() - timedelta(days=2)
    print(f"    prueba en vivo       consultando el {dia:%d-%m-%Y} ...")
    try:
        listado = proveedor.licitaciones_del_dia(dia)
    except CuotaAgotada as exc:
        return [f"cuota agotada: {exc}"]
    except RespuestaInesperada as exc:
        return [
            (
                "la API respondio algo inesperado. Causa mas habitual: el ticket "
                f"es invalido o esta mal copiado en .env. Detalle: {exc}"
            )
        ]
    except ProveedorNoDisponible as exc:
        return [
            (
                "no se pudo contactar a Mercado Publico tras los reintentos. "
                f"Puede ser caida del portal (es beta) o falta de red. Detalle: {exc}"
            )
        ]
    except Exception as exc:  # el diagnostico nunca puede reventar: debe diagnosticar
        return [f"fallo inesperado al probar la API: {type(exc).__name__}: {exc}"]

    print(f"    resultado            OK, {len(listado)} licitaciones recibidas")
    return []


def cmd_init_db(args: argparse.Namespace) -> int:
    """Crea las tablas y carga los datos semilla imprescindibles."""
    from backend.nucleo.db import obtener_motor
    from backend.nucleo.modelo_base import Base

    _importar_modelos()
    Base.metadata.create_all(obtener_motor())
    print(f"  Tablas creadas: {len(Base.metadata.tables)}")
    for nombre in sorted(Base.metadata.tables):
        print(f"    - {nombre}")

    if args.con_semilla:
        creados = _cargar_semilla()
        print(f"\n  Datos semilla: {creados}")
    return 0


def _cargar_semilla() -> dict:
    """Datos minimos para que el sistema sea usable al primer arranque.

    El perfil de interes se crea a partir de los ejemplos textuales del PRD
    (RF-1.2). Es un punto de partida explicito y editable, no un valor oculto
    en el codigo: hay que ajustarlo con Daniela (pregunta abierta 5).
    """
    from sqlalchemy import select

    from backend.modulos.m0_procesos.models import EstadoCicloVida
    from backend.modulos.m1_radar.models import PerfilInteres
    from backend.nucleo.db import sesion

    creados = {"perfiles": 0, "estados_ciclo": 0}

    with sesion() as s:
        if not s.execute(select(PerfilInteres)).first():
            s.add(
                PerfilInteres(
                    nombre="ITO, FTO y supervision de obras (borrador)",
                    activo=True,
                    descripcion=(
                        "Punto de partida tomado de los ejemplos del PRD RF-1.2. "
                        "AJUSTAR con Daniela: pregunta abierta 5."
                    ),
                    palabras_clave=[
                        # El SERVIU llama FTO a lo que el PRD llamaba ITO.
                        # Medido: sin estas dos primeras, el radar capturaba
                        # CERO licitaciones del cliente principal.
                        "fiscalizacion tecnica de obras",
                        "fiscalizacion tecnica",
                        "FTO",
                        "AFTO",
                        "inspeccion tecnica",
                        "inspeccion tecnica de obra",
                        "ITO",
                        "asesoria a la inspeccion",
                        "asesoria tecnica de obra",
                        "supervision de obras",
                        "revision tecnica de obra",
                    ],
                    # "asesoria tecnica" a secas traia INDAP (agropecuario) y
                    # SERNATUR (turismo): se reemplazo por la version con obra.
                    palabras_excluidas=[
                        "suministro", "arriendo", "provision de", "adquisicion",
                        "aseo", "seguros", "transporte de", "alarma", "luminarias",
                    ],
                    categorias_unspsc=["7213", "8110", "8010"],
                    regiones=[],
                    tipos_licitacion=[],
                    umbral_interes=0.5,
                )
            )
            creados["perfiles"] = 1

        if not s.execute(select(EstadoCicloVida)).first():
            # RF-0.2: cada estado del ciclo de vida (PRD seccion 1) con
            # responsable y SLA. Los SLA son propuestas; se ajustan con el equipo.
            etapas = [
                ("deteccion", "Deteccion", "licitaciones", 1),
                ("evaluacion", "Evaluacion", "licitaciones", 3),
                ("decision", "Decision go/no-go", "gerencia", 2),
                ("preparacion", "Preparacion de oferta", "licitaciones", 7),
                ("ofertada", "Ofertada", "licitaciones", None),
                ("adjudicada", "Adjudicada", "gerencia", 2),
                ("puesta_en_marcha", "Puesta en marcha", "ito", 10),
                ("ejecucion", "Ejecucion", "ito", None),
                ("estados_pago", "Estados de pago", "finanzas", 30),
                ("cierre", "Cierre", "finanzas", 30),
            ]
            for orden, (clave, nombre, rol, sla) in enumerate(etapas, start=1):
                s.add(
                    EstadoCicloVida(
                        clave=clave, nombre=nombre, orden=orden,
                        rol_responsable=rol, sla_dias=sla,
                    )
                )
            creados["estados_ciclo"] = len(etapas)

        creados["criterios_matriz"] = _sembrar_matriz(s)

    return creados


#: Matriz de decisión inicial (PRD RF-3.4). Es un punto de partida explícito y
#: editable desde la aplicación, no un valor escondido en el código.
#:
#: Los pesos son del PRD, no de la empresa: hay que ajustarlos con Daniela. Y
#: varios criterios quedan MANUALES a propósito, porque su fuente son módulos
#: que todavía no existen (capacidad en M4, margen en M8, caja en M6). El
#: sistema pide la nota en vez de inventarla; cuando el módulo exista, se le
#: pone una regla y esta lista no cambia de forma.
_CRITERIOS_INICIALES = [
    {
        "codigo": "encaje_tecnico", "nombre": "Encaje técnico", "peso": 20.0,
        "regla": "encaje_tecnico", "orden": 1,
        "ayuda": "Cuánto se parece al trabajo que la consultora ya hace.",
    },
    {
        "codigo": "monto", "nombre": "Monto", "peso": 15.0, "regla": "monto",
        "parametros": {"minimo": 50_000_000, "ideal": 400_000_000}, "orden": 2,
        "ayuda": "Tamaño del contrato. Ajusta el mínimo y el ideal a la empresa.",
    },
    {
        "codigo": "experiencia", "nombre": "Experiencia que exigen vs la que hay",
        "peso": 15.0, "orden": 3,
        "ayuda": (
            "Mira en las bases la experiencia mínima y el equipo exigido, y "
            "compáralo con lo que la consultora puede acreditar hoy. 100 = se "
            "cumple de sobra; 0 = no se alcanza."
        ),
    },
    {
        "codigo": "dias_para_preparar", "nombre": "Tiempo para preparar la oferta",
        "peso": 10.0, "regla": "dias_para_preparar",
        "parametros": {"justo": 5, "comodo": 20}, "orden": 4,
        "ayuda": "Días hasta el cierre. Poco tiempo es una oferta peor, no solo apuro.",
    },
    {
        "codigo": "reclamos_pago", "nombre": "El organismo paga a tiempo",
        "peso": 10.0, "regla": "reclamos_pago", "parametros": {"tolera": 5},
        "orden": 5,
        "ayuda": "Reclamos por incumplir el plazo de pago, de la ficha del portal.",
    },
    {
        "codigo": "capacidad", "nombre": "Capacidad disponible", "peso": 10.0,
        "regla": "capacidad", "parametros": {"necesita": 1}, "orden": 6,
        "ayuda": "Cuánta gente libre hay. Sale de la pantalla de Equipo.",
    },
    {
        "codigo": "competencia", "nombre": "Competencia esperada", "peso": 5.0,
        "regla": "competencia", "parametros": {"muchos": 8}, "orden": 7,
        "ayuda": "Cuántos suelen presentarse. Sale de los cuadros de ofertas leídos.",
    },
    {
        "codigo": "plazo_ejecucion", "nombre": "Plazo de ejecución", "peso": 5.0,
        "regla": "plazo_ejecucion", "parametros": {"corto": 180, "ideal": 720},
        "orden": 8,
        "ayuda": "Un contrato largo da continuidad de carga al equipo.",
    },
    {
        "codigo": "caja", "nombre": "Caja para aguantar hasta cobrar", "peso": 5.0,
        "regla": "caja", "parametros": {"meses_sin_cobrar": 2}, "orden": 9,
        "ayuda": (
            "Cuánto hay que financiar antes del primer estado de pago, contra "
            "la caja configurada en Equipo. Es un cálculo de M6 simulado a mano."
        ),
    },
    {
        "codigo": "margen", "nombre": "Margen esperado", "peso": 5.0, "orden": 10,
        "ayuda": (
            "Monto contra costo estimado. Lo pone una persona hasta que exista "
            "M8, que es quien tendrá el histórico de horas y costos. No se "
            "simula: un margen inventado parece información y no lo es."
        ),
    },
]


def _sembrar_matriz(s) -> int:
    """Crea la matriz inicial, o le añade los criterios que falten.

    Es idempotente por codigo: si la matriz ya existe, solo agrega los
    criterios nuevos y NO toca los pesos que alguien haya ajustado. Eso puede
    dejar el total por encima de 100, y la pantalla lo avisa — preferible a
    renormalizar en silencio y que los pesos de la empresa cambien solos.
    """
    from sqlalchemy import select

    from backend.modulos.m3_analisis.models import CriterioDecision, MatrizDecision

    matriz = s.execute(select(MatrizDecision)).scalars().first()
    if matriz is None:
        matriz = MatrizDecision(
            nombre="Matriz de decisión (borrador)",
            activa=True,
            descripcion=(
                "Punto de partida con los criterios del PRD RF-3.4. AJUSTAR los "
                "pesos con Daniela: el sistema no sabe qué importa en esta empresa."
            ),
        )
        s.add(matriz)
        s.flush()

    existentes = {
        c.codigo
        for c in s.execute(
            select(CriterioDecision).where(CriterioDecision.matriz_id == matriz.id)
        ).scalars()
    }
    nuevos = [c for c in _CRITERIOS_INICIALES if c["codigo"] not in existentes]
    for c in nuevos:
        s.add(CriterioDecision(matriz_id=matriz.id, **c))

    # Un criterio que se ponia a mano y ahora TIENE regla se asciende solo.
    # Es el caso de capacidad cuando aparecio M4: seguir pidiendola a mano
    # teniendo el dato seria deshonesto. El peso no se toca: ese es de la
    # empresa, la fuente del dato no.
    por_codigo = {c["codigo"]: c for c in _CRITERIOS_INICIALES if c.get("regla")}
    for fila in s.execute(
        select(CriterioDecision).where(CriterioDecision.matriz_id == matriz.id)
    ).scalars():
        receta = por_codigo.get(fila.codigo)
        if receta and not fila.regla:
            fila.regla = receta["regla"]
            fila.parametros = receta.get("parametros") or {}
            fila.ayuda = receta.get("ayuda") or fila.ayuda

    return len(nuevos)


def cmd_sync_dia(args: argparse.Namespace) -> int:
    """Sincroniza un dia. Es el paso 1 del arranque del PRD seccion 12."""
    from backend.modulos.m1_radar.services import sincronizar_dia

    _importar_modelos()
    # "ayer" es el de Chile, no el del reloj del servidor: en un host en UTC
    # (Render lo esta) durante la noche chilena serian dias distintos.
    from backend.nucleo.tiempo import ahora_local

    dia = _parsear_dia(args.dia) if args.dia else (ahora_local().date() - timedelta(days=1))
    resultado = sincronizar_dia(dia, limite_detalles=args.limite)

    print(f"\n  Sincronizacion de {dia.isoformat()}\n")
    print(f"    licitaciones del dia (API)   {resultado.total_api}")
    print(f"    candidatas tras el filtro    {resultado.candidatas}")
    print(f"    detalles pedidos             {resultado.detalles_pedidos}")
    print(f"    nuevas                       {resultado.nuevas}")
    print(f"    actualizadas                 {resultado.actualizadas}")
    print(f"    cambios detectados           {resultado.cambios_detectados}")
    if resultado.omitidas_por_cuota:
        print(f"    omitidas por limite          {resultado.omitidas_por_cuota}")
    for e in resultado.errores:
        print(f"    [error] {e}")
    if resultado.total_api and not resultado.candidatas:
        print(
            "\n    Ninguna candidata. Revisa las palabras clave del perfil en /radar/perfiles."
        )
    print()
    return 1 if resultado.errores else 0


def cmd_traer(args: argparse.Namespace) -> int:
    """RF-5.1: trae una licitacion por codigo, aunque nunca haya pasado por el radar."""
    from backend.modulos.m1_radar.services import importar_por_codigo

    _importar_modelos()
    licitacion = importar_por_codigo(args.codigo)
    print(f"\n  {licitacion.codigo}")
    print(f"    {licitacion.nombre}")
    print(f"    organismo   {licitacion.nombre_organismo}")
    print(f"    estado      {licitacion.estado_texto} ({licitacion.codigo_estado})")
    print(f"    cierre      {licitacion.fecha_cierre}")
    print(f"    monto       {licitacion.monto_estimado}")
    print(f"    puntaje     {licitacion.puntaje_perfil}")
    print()
    return 0


def cmd_capturar_fixture(args: argparse.Namespace) -> int:
    """Guarda una respuesta REAL de la API como fixture.

    Es como se construye el banco de casos de prueba de la fase 0 del PRD:
    5 a 10 licitaciones historicas reales, incluida una adjudicada con sus bases.
    """
    import httpx

    cfg = obtener_config()
    if not cfg.mp.hay_ticket:
        print("  Se necesita MP_TICKET para capturar fixtures desde la API real.")
        return 1

    destino = cfg.ruta("pruebas/fixtures/api")
    destino.mkdir(parents=True, exist_ok=True)

    if args.dia:
        dia = _parsear_dia(args.dia)
        parametros = {"fecha": dia.strftime("%d%m%Y")}
        nombre = f"licitaciones_fecha_{parametros['fecha']}"
    else:
        parametros = {"codigo": args.codigo.strip().upper()}
        nombre = f"licitacion_{parametros['codigo']}"

    with httpx.Client(base_url=cfg.mp.base_url, timeout=cfg.mp.timeout_seg) as cliente:
        respuesta = cliente.get(
            "licitaciones.json", params={**parametros, "ticket": cfg.mp.ticket}
        )
        respuesta.raise_for_status()
        datos = respuesta.json()

    archivo: Path = destino / f"{nombre}.json"
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  Guardado {archivo}  ({archivo.stat().st_size} bytes, "
          f"{len(datos.get('Listado') or [])} registros)")
    return 0


def cmd_importar_procedimientos(args: argparse.Namespace) -> int:
    """RF-0.1: carga el PROCESO.md de cada modulo y lo deja visible en /procesos/."""
    from backend.modulos.m0_procesos.services import importar_desde_paquetes

    _importar_modelos()
    raiz = obtener_config().raiz / "backend" / "modulos"
    resumen = importar_desde_paquetes(raiz)

    print()
    print(
        f"  Procedimientos: {resumen['creados']} creados, "
        f"{resumen['actualizados']} actualizados, "
        f"{resumen['sin_cambios']} sin cambios"
    )
    print()
    for nombre in resumen["archivos"]:
        print(f"    - {nombre}")
    if not resumen["archivos"]:
        print("    Ningun modulo tiene PROCESO.md todavia.")
    print()
    return 0


def cmd_vigilar(args: argparse.Namespace) -> int:
    """Busca organismos por nombre y los marca para vigilancia dirigida.

    Sin --marcar solo muestra lo encontrado: buscar no deberia cambiar nada.
    """
    from backend.modulos.m1_radar.vigilancia import (
        BUSQUEDAS_SERVIU,
        descubrir_organismos,
        marcar_vigilados,
        organismos_vigilados,
    )

    _importar_modelos()

    if args.listar:
        vigilados = organismos_vigilados()
        print()
        print(f"  Organismos vigilados: {len(vigilados)}")
        print()
        for codigo, nombre in vigilados:
            print(f"    {codigo:<10} {nombre}")
        print()
        return 0

    busquedas = [args.buscar] if args.buscar else list(BUSQUEDAS_SERVIU)
    encontrados: dict[str, str] = {}
    for texto in busquedas:
        for org in descubrir_organismos(texto):
            encontrados[org["codigo"]] = org["nombre"]

    print()
    print(f"  Organismos encontrados para {busquedas}: {len(encontrados)}")
    print()
    for codigo, nombre in sorted(encontrados.items(), key=lambda x: x[1]):
        print(f"    {codigo:<10} {nombre}")

    if not args.marcar:
        print()
        print("  (solo listado; agrega --marcar para ponerlos en vigilancia)")
        print()
        return 0

    cambiados = marcar_vigilados(list(encontrados), nombres=encontrados)
    print()
    print(
        f"  Marcados para vigilancia: {cambiados} nuevos "
        f"({len(encontrados) - cambiados} ya estaban)"
    )
    print()
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Exporta o carga los datos de demostracion versionados."""
    from backend.modulos.m1_radar import demo

    _importar_modelos()

    if args.exportar:
        r = demo.exportar(limite=args.limite)
        print()
        print(f"  Exportado a {r['archivo']}")
        print(f"    licitaciones {r['licitaciones']}   organismos {r['organismos']}"
              f"   perfiles {r['perfiles']}   ({r['kb']} KB)")
        print()
        return 0

    r = demo.importar(solo_si_vacio=not args.forzar)
    print()
    if r["omitido"]:
        print("  Omitido: ya hay licitaciones cargadas (usa --forzar para cargar igual)")
    else:
        print(f"  Cargado: {r['licitaciones']} licitaciones, {r['organismos']} organismos, "
              f"{r['perfiles']} perfiles")
    print()
    return 0


def cmd_informe(args: argparse.Namespace) -> int:
    """Genera el informe de avance en HTML, autocontenido."""
    from backend.modulos.m1_radar import informe_html

    _importar_modelos()
    destino = Path(args.salida) if args.salida else (
        obtener_config().raiz / "informe" / "avance.html"
    )
    if args.app:
        from backend.modulos.m1_radar import instantanea_html

        r = instantanea_html.exportar(destino, contenido_solo=args.fragmento)
    else:
        r = informe_html.exportar(destino, contenido_solo=args.fragmento)
    print()
    print(f"  Informe generado: {r['archivo']}  ({r['kb']} KB)")
    print()
    return 0


def cmd_run_job(args: argparse.Namespace) -> int:
    """Ejecuta un job a mano. Para reponer lo que fallo de noche."""
    from backend.app import crear_app
    from backend.nucleo.planificador import PLANIFICADOR

    crear_app(iniciar_planificador=False)

    if not args.job_id:
        print("\n  Jobs disponibles:\n")
        for j in PLANIFICADOR.listar():
            print(f"    {j['id']:<38} {j['descripcion']}")
        print()
        return 0

    ejecucion = PLANIFICADOR.ejecutar(args.job_id)
    print(f"\n  {ejecucion.job_id}: {'ok' if ejecucion.ok else 'FALLO'} "
          f"en {ejecucion.duracion_seg:.1f} s")
    if ejecucion.detalle:
        print(f"    {json.dumps(ejecucion.detalle, ensure_ascii=False, default=str)}")
    if ejecucion.error:
        print(f"    {ejecucion.error}")
    print()
    return 0 if ejecucion.ok else 1


def cmd_estado(args: argparse.Namespace) -> int:
    """Resumen del contenido del sistema."""
    from sqlalchemy import func, select

    from backend.modulos.m1_radar.models import Licitacion, Organismo
    from backend.nucleo.db import sesion

    _importar_modelos()
    with sesion() as s:
        total = s.execute(select(func.count(Licitacion.id))).scalar_one()
        organismos = s.execute(select(func.count(Organismo.id))).scalar_one()
        por_estado = s.execute(
            select(Licitacion.estado_seguimiento, func.count(Licitacion.id)).group_by(
                Licitacion.estado_seguimiento
            )
        ).all()

    print(f"\n  Licitaciones: {total}   Organismos: {organismos}\n")
    for estado, cantidad in por_estado:
        print(f"    {estado:<18} {cantidad}")
    print()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "backend.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_config=None,  # usamos nuestro logging
    )
    return 0


# --- Parser ------------------------------------------------------------------


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sgl",
        description="Sistema Unico de Gestion de Licitaciones y Contratos — ITO / SERVIU",
    )
    parser.add_argument("--version", action="version", version=f"sgl {__version__}")
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("doctor", help="verifica entorno, conectividad y cuota")
    p.add_argument(
        "--probar-api",
        action="store_true",
        help="hace UNA llamada real a Mercado Publico para comprobar que el ticket sirve",
    )
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("init-db", help="crea las tablas")
    p.add_argument("--con-semilla", action="store_true", help="carga perfil y ciclo de vida")
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("sync-dia", help="sincroniza un dia desde Mercado Publico")
    p.add_argument("dia", nargs="?", help="AAAA-MM-DD o DDMMAAAA (por defecto, ayer)")
    p.add_argument("--limite", type=int, default=None, help="maximo de detalles a pedir")
    p.set_defaults(func=cmd_sync_dia)

    p = sub.add_parser("traer", help="trae una licitacion por codigo")
    p.add_argument("codigo")
    p.set_defaults(func=cmd_traer)

    p = sub.add_parser("capturar-fixture", help="guarda una respuesta real como fixture")
    p.add_argument("codigo", nargs="?", default="")
    p.add_argument("--dia", help="capturar el listado de un dia en vez de un codigo")
    p.set_defaults(func=cmd_capturar_fixture)

    p = sub.add_parser(
        "importar-procedimientos", help="carga los PROCESO.md de cada modulo (RF-0.1)"
    )
    p.set_defaults(func=cmd_importar_procedimientos)

    p = sub.add_parser(
        "vigilar", help="descubre organismos y los marca para vigilancia dirigida"
    )
    p.add_argument("--buscar", default="", help="texto a buscar; por defecto, los SERVIU")
    p.add_argument("--marcar", action="store_true", help="marcarlos (sin esto solo lista)")
    p.add_argument("--listar", action="store_true", help="muestra los ya vigilados")
    p.set_defaults(func=cmd_vigilar)

    p = sub.add_parser(
        "demo", help="carga datos de demostracion (o los exporta con --exportar)"
    )
    p.add_argument("--exportar", action="store_true", help="genera el archivo desde esta base")
    p.add_argument("--limite", type=int, default=None, help="maximo de licitaciones a exportar")
    p.add_argument("--forzar", action="store_true", help="cargar aunque ya haya datos")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("informe", help="genera el informe de avance en HTML")
    p.add_argument("--salida", default="", help="ruta del archivo a escribir")
    p.add_argument("--fragmento", action="store_true",
                   help="sin <html>/<head>, para publicarlo como Artifact")
    p.add_argument("--app", action="store_true",
                   help="replica navegable de la aplicacion en vez del resumen")
    p.set_defaults(func=cmd_informe)

    p = sub.add_parser("run-job", help="ejecuta un job a mano (sin argumentos, los lista)")
    p.add_argument("job_id", nargs="?", default="")
    p.set_defaults(func=cmd_run_job)

    p = sub.add_parser("estado", help="resumen del contenido del sistema")
    p.set_defaults(func=cmd_estado)

    p = sub.add_parser("serve", help="levanta la aplicacion web")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    configurar_logging(nivel="INFO")
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\n  Interrumpido.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
