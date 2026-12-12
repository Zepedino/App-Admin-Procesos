"""Lectura de la ficha pública con un navegador real (Playwright).

Por qué hace falta un navegador: la ficha se arma con JavaScript. Con `httpx`
se reciben 5 KB sin contenido; con el motor de un navegador, los 14 KB
completos. No se usa para esconderse — el user-agent sigue siendo el nuestro,
con correo de contacto.

Lo que este módulo **no** hace, a propósito:

- No se disfraza de Chrome ni de ningún navegador de persona.
- No usa stealth, proxies ni servicios de resolución de captchas.
- No pulsa «Descargar seleccionados», que exige resolver un captcha. Baja los
  anexos de a uno por su botón de fila, que el portal sirve sin desafío.
- No reintenta un 403 con otra identidad: baja el ritmo y lo informa.
"""

from __future__ import annotations

import pathlib
import re
import threading
import time
from datetime import UTC, datetime
from urllib.parse import urljoin

from backend.conectores.portal.base import (
    AnexoDescargado,
    Comparativa,
    EstadoConsulta,
    FichaPortal,
    LineaPortal,
    OfertaPortal,
    PortalProvider,
    ResultadoDescarga,
    anonimizar_ficha,
)
from backend.nucleo.config import obtener_config
from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)

BASE_PORTAL = "https://www.mercadopublico.cl"

URL_FICHA = (
    "https://www.mercadopublico.cl/Procurement/Modules/RFB/"
    "DetailsAcquisition.aspx?idlicitacion={codigo}"
)

_RE_ANEXOS = re.compile(r"ViewAttachment\.aspx\?enc=([^'\"&\s]+)")
_RE_RECLAMOS = re.compile(r"incumplir plazo de pago:\s*(\d+)")
_RE_CAMPO = re.compile(r"^([A-Z][^:\t]{3,60}):\t(.+)$")

# Campos de la ficha que vale la pena guardar: los que la API no entrega.
_CAMPOS_UTILES = (
    "estado",
    "tipo de convocatoria",
    "toma de razon",
    "plazos de pago",
    "opciones de pago",
    "moneda",
    "etapas del proceso",
    "fecha de publicacion",
    "fecha de cierre",
    "fecha de adjudicacion",
    "visita a terreno",
    "tiempo del contrato",
    "monto estimado",
)


# --- Descarga de anexos ---------------------------------------------------
#
# El boton de descarga de CADA FILA no pide nada. El de "Descargar
# seleccionados" (todos en un zip) exige resolver un captcha: ese no se usa.
# De a uno se obtiene exactamente lo mismo.

_BOTON_FILA = "input[type=image][id^='DWNL_grdId_'][id$='_search']"
_MAX_POR_ARCHIVO = 20 * 1024 * 1024  # el portal corta ahi


def _filas_de_la_tabla(pagina) -> list[dict[str, str]]:
    """Lee la tabla de anexos: nombre, tipo, descripcion, tamano y fecha."""
    filas = []
    for fila in pagina.locator("table tr").all():
        celdas = [c.inner_text().strip() for c in fila.locator("td").all()]
        # Sel. | Anexo | Tipo | Descripcion | Tamano | Fecha | Acciones
        if len(celdas) >= 6 and celdas[1]:
            filas.append(
                {
                    "nombre": celdas[1],
                    "tipo_portal": celdas[2],
                    "descripcion": celdas[3],
                    "tamano": celdas[4],
                    "fecha": celdas[5],
                }
            )
    return filas


class _DescargaMixin:
    """Separado solo para que `NavegadorPortal` no sea un muro de texto."""

    def descargar_anexos(
        self, codigo: str, *, maximo: int | None = None
    ) -> ResultadoDescarga:
        codigo = codigo.strip().upper()

        if not self._cfg.habilitado:
            return ResultadoDescarga(
                codigo=codigo,
                estado=EstadoConsulta.DESHABILITADO,
                mensaje=(
                    "La descarga desde el portal está desactivada. Pon "
                    "SCRAPER_HABILITADO=true en el archivo .env."
                ),
            )
        if not self._playwright_instalado():
            return ResultadoDescarga(
                codigo=codigo,
                estado=EstadoConsulta.ERROR,
                mensaje=(
                    "Falta Playwright. Instálalo con: pip install playwright "
                    "y después python -m playwright install chromium"
                ),
            )

        with self._cerrojo:
            sin_cupo = self._consumir_cupo(codigo)
            if sin_cupo:
                return ResultadoDescarga(
                    codigo=codigo, estado=EstadoConsulta.ERROR, mensaje=sin_cupo
                )
            self._esperar_turno()
            try:
                return self._bajar(codigo, maximo)
            except Exception as exc:  # falla visible, nunca en silencio
                log.exception("la descarga del portal falló", extra={"codigo": codigo})
                return ResultadoDescarga(
                    codigo=codigo,
                    estado=EstadoConsulta.ERROR,
                    mensaje=f"{type(exc).__name__}: {str(exc)[:300]}",
                )

    def _bajar(self, codigo: str, maximo: int | None) -> ResultadoDescarga:
        from playwright.sync_api import sync_playwright

        url = URL_FICHA.format(codigo=codigo)
        archivos: list[AnexoDescargado] = []
        omitidos: list[str] = []

        with sync_playwright() as pw:
            navegador = pw.chromium.launch(headless=True)
            try:
                ctx = navegador.new_context(
                    user_agent=self._cfg.user_agent_completo,
                    locale="es-CL",
                    accept_downloads=True,
                )
                pagina = ctx.new_page()
                pagina.goto(url, wait_until="domcontentloaded", timeout=90_000)
                pagina.wait_for_timeout(3500)

                with ctx.expect_page(timeout=45_000) as info:
                    pagina.locator("#imgAdjuntos").click()
                lista = info.value
                lista.wait_for_load_state("load", timeout=60_000)
                lista.wait_for_timeout(5000)

                if "/403" in lista.url:
                    return ResultadoDescarga(
                        codigo=codigo,
                        estado=EstadoConsulta.RITMO,
                        mensaje=(
                            "El portal respondió 403: se está pidiendo "
                            "demasiado seguido. Espera unos minutos y vuelve "
                            "a intentarlo. No se reintenta con otra identidad."
                        ),
                    )

                filas = _filas_de_la_tabla(lista)
                botones = lista.locator(_BOTON_FILA)
                total = min(botones.count(), len(filas))
                tope = total if maximo is None else min(total, maximo)

                log.info(
                    "anexos listados en el portal",
                    extra={"codigo": codigo, "listados": total, "se_bajaran": tope},
                )

                for i in range(tope):
                    nombre = filas[i]["nombre"]
                    try:
                        # Secuencial y con delay: una descarga a la vez.
                        if i:
                            time.sleep(self._cfg.delay_seg)
                        with lista.expect_download(timeout=120_000) as d:
                            botones.nth(i).click()
                        bajada = d.value
                        datos = pathlib.Path(bajada.path()).read_bytes()
                        if len(datos) > _MAX_POR_ARCHIVO:
                            omitidos.append(f"{nombre} (pesa más de 20 MB)")
                            continue
                        archivos.append(
                            AnexoDescargado(
                                nombre=bajada.suggested_filename or nombre,
                                datos=datos,
                                tipo_portal=filas[i]["tipo_portal"],
                                descripcion=filas[i]["descripcion"],
                                tamano_declarado=filas[i]["tamano"],
                                fecha_portal=filas[i]["fecha"],
                            )
                        )
                    except Exception as exc:
                        omitidos.append(f"{nombre} ({type(exc).__name__})")
                        log.warning(
                            "un anexo no se pudo bajar",
                            extra={"codigo": codigo, "anexo": nombre},
                        )
            finally:
                navegador.close()

        return ResultadoDescarga(
            codigo=codigo,
            estado=EstadoConsulta.OK if archivos else EstadoConsulta.ERROR,
            archivos=tuple(archivos),
            listados=len(filas) if "filas" in dir() else len(archivos),
            omitidos=tuple(omitidos),
            mensaje=None if archivos else "El portal no entregó ningún archivo.",
        )


# El cuadro de ofertas es un frameset: cada zona vive en su propio marco y
# `body` del documento principal no existe. Por eso se busca por URL de marco
# y no por selector de la pagina.
_RE_CUADRO = re.compile(r'id="imgCuadroOferta"[^>]*href="([^"]+)"')
_RE_MONTO = re.compile(r"[\d.]{4,}")
_TIPOS_ANEXO = {
    "EconomicAttachment": "económicos",
    "TechnicalAttachment": "técnicos",
    "AdminAttachment": "administrativos",
    "WarrantyAttachment": "garantías",
    "AffidavitAttachment": "declaración jurada",
}


def _entero(texto: str) -> int | None:
    m = _RE_MONTO.search(texto or "")
    if not m:
        return None
    digitos = m.group(0).replace(".", "")
    return int(digitos) if digitos.isdigit() else None


class _ComparativaMixin:
    """El cuadro de ofertas: quien oferto cuanto, y el desglose por linea."""

    def obtener_comparativa(self, codigo: str) -> Comparativa:
        codigo = codigo.strip().upper()

        if not self._cfg.habilitado:
            return Comparativa(
                codigo=codigo,
                estado=EstadoConsulta.DESHABILITADO,
                mensaje=(
                    "La consulta al portal está desactivada. Pon "
                    "SCRAPER_HABILITADO=true en el archivo .env."
                ),
            )
        if not self._playwright_instalado():
            return Comparativa(
                codigo=codigo,
                estado=EstadoConsulta.ERROR,
                mensaje=(
                    "Falta Playwright. Instálalo con: pip install playwright "
                    "y después python -m playwright install chromium"
                ),
            )

        with self._cerrojo:
            sin_cupo = self._consumir_cupo(codigo)
            if sin_cupo:
                return Comparativa(
                    codigo=codigo, estado=EstadoConsulta.ERROR, mensaje=sin_cupo
                )
            self._esperar_turno()
            try:
                return self._leer_cuadro(codigo)
            except Exception as exc:  # falla visible, nunca en silencio
                log.exception("el cuadro de ofertas falló", extra={"codigo": codigo})
                return Comparativa(
                    codigo=codigo,
                    estado=EstadoConsulta.ERROR,
                    mensaje=f"{type(exc).__name__}: {str(exc)[:300]}",
                )

    def _leer_cuadro(self, codigo: str) -> Comparativa:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            navegador = pw.chromium.launch(headless=True)
            try:
                ctx = navegador.new_context(
                    user_agent=self._cfg.user_agent_completo, locale="es-CL"
                )
                pagina = ctx.new_page()
                pagina.goto(
                    URL_FICHA.format(codigo=codigo),
                    wait_until="domcontentloaded",
                    timeout=90_000,
                )
                pagina.wait_for_timeout(3500)
                m = _RE_CUADRO.search(pagina.content())
                if not m:
                    return Comparativa(
                        codigo=codigo,
                        estado=EstadoConsulta.OK,
                        mensaje=(
                            "El portal todavía no publica el cuadro de ofertas. "
                            "Aparece después de la apertura pública: antes de "
                            "esa fecha no hay nada que comparar."
                        ),
                    )
                destino = BASE_PORTAL + m.group(1)
                pagina.close()

                cuadro = ctx.new_page()
                cuadro.goto(destino, wait_until="networkidle", timeout=90_000)
                cuadro.wait_for_timeout(6000)
                if "/403" in cuadro.url:
                    return Comparativa(
                        codigo=codigo,
                        estado=EstadoConsulta.RITMO,
                        mensaje=(
                            "El portal respondió 403: se está pidiendo demasiado "
                            "seguido. Espera unos minutos y vuelve a intentarlo."
                        ),
                    )

                ofertas, recortes = _ofertas_del_cuadro(cuadro)
                lineas = _lineas_del_cuadro(cuadro)
                return Comparativa(
                    codigo=codigo,
                    estado=EstadoConsulta.OK,
                    ofertas=tuple(ofertas),
                    lineas=tuple(lineas),
                    recortes_personales=recortes,
                )
            finally:
                navegador.close()


def _ofertas_del_cuadro(cuadro) -> tuple[list[OfertaPortal], int]:
    """Resumen de ofertas: total de cada uno y que anexos subio.

    La tabla del portal anida, bajo cada oferente, una segunda tabla con los
    iconos de sus anexos. Esas sub-filas tambien son `tr`, asi que hay que
    quedarse solo con las que traen proveedor y total; si no, cada oferente
    aparece tres veces.
    """
    marco = next((f for f in cuadro.frames if "SupplySummary" in f.url), None)
    if marco is None:
        return [], 0

    ofertas: list[OfertaPortal] = []
    recortes = 0

    for fila in marco.locator("#grdSupplies > tbody > tr").all():
        celdas = [c.strip() for c in fila.locator("td").all_inner_texts()]
        if len(celdas) < 5:
            continue
        proveedor = celdas[1]
        total = _entero(celdas[3])
        if not proveedor or total is None:
            continue  # sub-fila de anexos, no una oferta

        # El RUT va en la primera celda y se descarta aqui: no cruza el borde
        # del conector. Muchos oferentes del rubro son personas naturales.
        if celdas[0]:
            recortes += 1

        # Los anexos se leen DENTRO de la fila, no en toda la pagina: si no,
        # todos los oferentes saldrian con la misma lista.
        propio = fila.inner_html()
        ofertas.append(
            OfertaPortal(
                proveedor=proveedor[:200],
                total=total,
                estado=celdas[4][:60],
                anexos=tuple(
                    etiqueta
                    for clave, etiqueta in _TIPOS_ANEXO.items()
                    if clave in propio
                ),
            )
        )
    return ofertas, recortes


def _lineas_del_cuadro(cuadro) -> list[LineaPortal]:
    """Cuadro comparativo por linea: el desglose, cuando lo hay."""
    cab = next((f for f in cuadro.frames if "OpeningHeader" in f.url), None)
    if cab is None:
        return []
    try:
        cab.locator("#BtnCuadroLinea").click(timeout=12_000)
    except Exception:
        return []
    cuadro.wait_for_timeout(8000)

    marco = next(
        (f for f in cuadro.frames if "ComparativeTableByLine" in f.url), None
    )
    if marco is None:
        return []

    texto = marco.locator("body").inner_text(timeout=12_000)
    lineas: list[LineaPortal] = []
    for numero, bloque in enumerate(
        re.split(r"Clasificación ONU:", texto)[1:], start=1
    ):
        nombre = re.search(r"Nombre:\s*(.+)", bloque)
        cantidad = re.search(r"Cantidad:\s*(.+)", bloque)
        espec = re.search(r"Especificaciones del Comprador:\s*(.+)", bloque)
        precios = []
        for f in bloque.splitlines():
            partes = [c.strip() for c in f.split("\t")]
            # proveedor | oferta | especificaciones | cantidad | unitario | $ | monto
            if len(partes) >= 7 and _entero(partes[-1]):
                precios.append({
                    "proveedor": partes[0][:200],
                    "cantidad": partes[-4][:40],
                    "precio_unitario": _entero(partes[-3]),
                    "moneda": partes[-2][:12],
                    "monto": _entero(partes[-1]),
                })
        lineas.append(
            LineaPortal(
                numero=numero,
                nombre=(nombre.group(1).strip() if nombre else "")[:300],
                cantidad=(cantidad.group(1).strip() if cantidad else "")[:40],
                especificaciones=(espec.group(1).strip() if espec else "")[:900],
                precios=tuple(precios),
            )
        )
    return lineas


class NavegadorPortal(_ComparativaMixin, _DescargaMixin, PortalProvider):
    """Implementación con Playwright, con la política RF-2.3 incorporada.

    La cola es secuencial por diseño: un `Lock` de proceso impide que dos
    consultas salgan a la vez, aunque las pidan dos usuarios distintos.
    """

    def __init__(self) -> None:
        self._cfg = obtener_config().scraper
        self._cerrojo = threading.Lock()
        self._ultima_peticion = 0.0
        self._dia = ""
        self._consultadas_hoy = 0

    # --- política ---------------------------------------------------------

    def disponible(self) -> bool:
        return bool(self._cfg.habilitado) and self._playwright_instalado()

    @staticmethod
    def _playwright_instalado() -> bool:
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            return False
        return True

    def _consumir_cupo(self, codigo: str) -> str | None:
        """Devuelve un mensaje si no hay cupo, o None si se puede seguir."""
        hoy = datetime.now(UTC).date().isoformat()
        if hoy != self._dia:
            self._dia = hoy
            self._consultadas_hoy = 0
        if self._consultadas_hoy >= self._cfg.max_licitaciones_dia:
            return (
                f"Se alcanzó el tope de {self._cfg.max_licitaciones_dia} "
                "licitaciones por día (SCRAPER_MAX_LICITACIONES_DIA). "
                "El tope es una política del proyecto, no del portal."
            )
        self._consultadas_hoy += 1
        log.info(
            "consulta al portal",
            extra={"codigo": codigo, "usadas_hoy": self._consultadas_hoy},
        )
        return None

    def _esperar_turno(self) -> None:
        """Delay entre peticiones. Sin paralelismo (RF-2.3)."""
        transcurrido = time.monotonic() - self._ultima_peticion
        falta = self._cfg.delay_seg - transcurrido
        if falta > 0:
            time.sleep(falta)
        self._ultima_peticion = time.monotonic()

    # --- lectura ----------------------------------------------------------

    def obtener_ficha(self, codigo: str) -> FichaPortal:
        codigo = codigo.strip().upper()
        url = URL_FICHA.format(codigo=codigo)
        ahora = datetime.now(UTC)

        if not self._cfg.habilitado:
            return FichaPortal(
                codigo=codigo,
                estado=EstadoConsulta.DESHABILITADO,
                url_ficha=url,
                mensaje=(
                    "La consulta al portal está desactivada. Para activarla, "
                    "pon SCRAPER_HABILITADO=true y SCRAPER_CONTACTO_EMAIL en "
                    "el archivo .env."
                ),
                consultado_en=ahora,
            )

        if not self._playwright_instalado():
            return FichaPortal(
                codigo=codigo,
                estado=EstadoConsulta.ERROR,
                url_ficha=url,
                mensaje=(
                    "Falta Playwright. Instálalo con: pip install playwright "
                    "y después python -m playwright install chromium"
                ),
                consultado_en=ahora,
            )

        with self._cerrojo:
            sin_cupo = self._consumir_cupo(codigo)
            if sin_cupo:
                return FichaPortal(
                    codigo=codigo,
                    estado=EstadoConsulta.ERROR,
                    url_ficha=url,
                    mensaje=sin_cupo,
                    consultado_en=ahora,
                )
            self._esperar_turno()
            try:
                return self._leer(codigo, url, ahora)
            except Exception as exc:  # falla visible, nunca en silencio
                log.exception("la consulta al portal falló", extra={"codigo": codigo})
                return FichaPortal(
                    codigo=codigo,
                    estado=EstadoConsulta.ERROR,
                    url_ficha=url,
                    mensaje=f"{type(exc).__name__}: {str(exc)[:300]}",
                    consultado_en=ahora,
                )

    def _leer(self, codigo: str, url: str, ahora: datetime) -> FichaPortal:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            navegador = pw.chromium.launch(headless=True)
            try:
                ctx = navegador.new_context(
                    user_agent=self._cfg.user_agent_completo, locale="es-CL"
                )
                pagina = ctx.new_page()
                respuesta = pagina.goto(
                    url, wait_until="domcontentloaded", timeout=90_000
                )
                estado_http = respuesta.status if respuesta else 0
                pagina.wait_for_timeout(3500)

                if estado_http == 403 or "/403" in pagina.url:
                    return FichaPortal(
                        codigo=codigo,
                        estado=EstadoConsulta.ANEXOS_BLOQUEADOS,
                        url_ficha=url,
                        mensaje=(
                            "El portal respondió 403 a la ficha. No se "
                            "reintenta con otra identidad."
                        ),
                        consultado_en=ahora,
                    )

                crudo = pagina.inner_text("body")
                html = pagina.content()
            finally:
                navegador.close()

        texto, recortes = anonimizar_ficha(crudo)
        enlace = _RE_ANEXOS.search(html)
        url_anexos = (
            urljoin(url, "../Attachment/ViewAttachment.aspx?enc=" + enlace.group(1))
            if enlace
            else None
        )
        reclamos = _RE_RECLAMOS.search(crudo)

        return FichaPortal(
            codigo=codigo,
            estado=EstadoConsulta.OK,
            url_ficha=url,
            url_anexos=url_anexos,
            texto=texto,
            reclamos_pago_12m=int(reclamos.group(1)) if reclamos else None,
            datos=_campos_utiles(texto),
            recortes_personales=recortes,
            mensaje=None,
            consultado_en=ahora,
        )


def _campos_utiles(texto: str) -> dict[str, str]:
    """Saca los pares `Etiqueta:\tvalor` que la API no entrega."""
    encontrados: dict[str, str] = {}
    for linea in texto.splitlines():
        m = _RE_CAMPO.match(linea.strip())
        if not m:
            continue
        etiqueta, valor = m.group(1).strip(), m.group(2).strip()
        plano = (
            etiqueta.lower()
            .replace("á", "a")
            .replace("é", "e")
            .replace("í", "i")
            .replace("ó", "o")
            .replace("ú", "u")
        )
        if any(c in plano for c in _CAMPOS_UTILES) and valor and "omitido" not in valor:
            encontrados[etiqueta] = valor[:300]
    return encontrados

