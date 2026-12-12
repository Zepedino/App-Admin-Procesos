"""Adaptador de la API de Gemini.

Unico lugar autorizado a hablar con generativelanguage.googleapis.com.

Las cinco reglas duras del PRD seccion 4.4 se aplican en `base.py`, no aqui:
`analizar()` y `conversar()` son concretos alli y llaman a la guarda antes de
tocar este codigo. Es a proposito, para que una implementacion nueva no pueda
saltarsela por descuido.

Lo que SI es responsabilidad de este archivo:
  - respetar el limite de peticiones por minuto del nivel gratuito,
  - contar el consumo del dia y parar cuando se agote,
  - reintentar lo reintentable y fallar visible con lo que no,
  - devolver siempre un ResultadoIA, nunca una excepcion suelta hacia arriba.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from backend.conectores.ia.base import (
    LLMProvider,
    ResultadoIA,
    SolicitudAnalisis,
)
from backend.nucleo.config import obtener_config
from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

#: Codigos que justifican reintentar. 429 es cuota por minuto; 5xx es Google.
HTTP_REINTENTABLES = {429, 500, 502, 503, 504}

#: Tope de caracteres que se envian de una vez. Flash admite mucho mas, pero
#: mandar unas bases completas de 200 paginas gasta la cuota diaria en pocas
#: llamadas y empeora la respuesta: el modelo se pierde entre tanta paja.
MAX_CARACTERES = 120_000


class ProveedorGemini(LLMProvider):
    """Implementacion en vivo. Requiere GEMINI_API_KEY."""

    nombre = "gemini"
    disponible = True

    def __init__(self, cliente: httpx.Client | None = None) -> None:
        cfg = obtener_config()
        self._api_key = cfg.gemini.api_key.strip()
        self._modelo = cfg.gemini.modelo
        self._rpm = max(1, cfg.llm.rpm)
        self._max_dia = cfg.llm.max_requests_dia
        self._usadas_hoy = 0
        self._ultima_llamada = 0.0
        self._cliente = cliente or httpx.Client(timeout=120.0)

    # --- Transporte ----------------------------------------------------------

    def _esperar_turno(self) -> None:
        """Espacia las llamadas para no chocar con el limite por minuto.

        El nivel gratuito ronda las 10-15 peticiones por minuto. Mandarlas
        seguidas devuelve 429 y gasta cuota igual, asi que es mas barato
        esperar que reintentar.
        """
        minimo = 60.0 / self._rpm
        transcurrido = time.monotonic() - self._ultima_llamada
        if transcurrido < minimo:
            time.sleep(minimo - transcurrido)
        self._ultima_llamada = time.monotonic()

    def _pedir(
        self, prompt: str, *, json_esperado: bool = False, adjuntos=None
    ) -> tuple[str, dict]:
        """Una llamada al modelo. Devuelve (texto, metadatos).

        Lanza RuntimeError con un mensaje legible: quien llama lo convierte en
        un ResultadoIA con error, que es lo que ve el usuario.
        """
        if self._usadas_hoy >= self._max_dia:
            raise RuntimeError(
                f"se alcanzo el tope diario de {self._max_dia} consultas a la IA. "
                "Se retoma mañana."
            )

        import base64

        partes: list[dict[str, Any]] = []
        for a in adjuntos or []:
            partes.append({
                "inline_data": {
                    "mime_type": a.mime,
                    "data": base64.b64encode(a.datos).decode(),
                }
            })
        partes.append({"text": prompt})

        cuerpo: dict[str, Any] = {
            "contents": [{"parts": partes}],
            "generationConfig": {
                # Temperatura baja: esto extrae datos de un documento, no
                # escribe prosa. La creatividad aqui se llama inventarse cifras.
                "temperature": 0.1,
                "maxOutputTokens": 4096,
            },
        }
        if json_esperado:
            cuerpo["generationConfig"]["responseMimeType"] = "application/json"

        url = f"{BASE_URL}/{self._modelo}:generateContent"
        ultimo_error = ""

        for intento in range(1, 4):
            self._esperar_turno()
            self._usadas_hoy += 1
            try:
                r = self._cliente.post(
                    url, params={"key": self._api_key}, json=cuerpo,
                    headers={"Content-Type": "application/json"},
                )
            except httpx.HTTPError as exc:
                ultimo_error = f"fallo de red: {exc}"
                log.warning("gemini: fallo de red", extra={"intento": intento})
                time.sleep(2**intento)
                continue

            if r.status_code in HTTP_REINTENTABLES:
                ultimo_error = f"HTTP {r.status_code}"
                log.warning("gemini: respuesta reintentable",
                            extra={"http": r.status_code, "intento": intento})
                time.sleep(2**intento)
                continue

            if r.status_code == 400:
                raise RuntimeError(
                    "Gemini rechazo la peticion. Causa mas habitual: la clave "
                    f"GEMINI_API_KEY no es valida. Detalle: {r.text[:200]}"
                )
            if r.status_code == 403:
                raise RuntimeError(
                    "Gemini denego el acceso (403). Revisa que la clave este "
                    "activa y que la API de Generative Language este habilitada."
                )
            if r.status_code == 404:
                # Google retira modelos sin aviso: el mensaje tiene que decir
                # que hacer, no solo que fallo.
                detalle = ""
                try:
                    detalle = r.json().get("error", {}).get("message", "")
                except Exception:
                    detalle = r.text[:200]
                raise RuntimeError(
                    f"El modelo '{self._modelo}' ya no esta disponible. "
                    f"Cambia GEMINI_MODELO en .env. {detalle[:220]}"
                )
            if r.status_code >= 400:
                raise RuntimeError(f"Gemini respondio HTTP {r.status_code}: {r.text[:200]}")

            datos = r.json()
            candidatos = datos.get("candidates") or []
            if not candidatos:
                motivo = (datos.get("promptFeedback") or {}).get("blockReason", "")
                raise RuntimeError(
                    f"Gemini no devolvio respuesta{f' (bloqueada: {motivo})' if motivo else ''}."
                )

            partes = (candidatos[0].get("content") or {}).get("parts") or []
            texto = "".join(p.get("text", "") for p in partes).strip()
            uso = datos.get("usageMetadata") or {}
            return texto, {
                "tokens_entrada": uso.get("promptTokenCount"),
                "tokens_salida": uso.get("candidatesTokenCount"),
                "modelo": self._modelo,
            }

        raise RuntimeError(f"Gemini no respondio tras 3 intentos ({ultimo_error}).")

    # --- Contrato ------------------------------------------------------------

    def _analizar(self, solicitud: SolicitudAnalisis) -> ResultadoIA:
        """Ejecuta una tarea de extraccion o resumen sobre un documento."""
        from backend.conectores.ia.prompts import construir_prompt, version_de

        texto = solicitud.texto[:MAX_CARACTERES]
        recortado = len(solicitud.texto) > MAX_CARACTERES
        prompt = construir_prompt(solicitud.tarea, texto, solicitud.referencia)

        try:
            salida, meta = self._pedir(
                prompt, json_esperado=True, adjuntos=solicitud.adjuntos
            )
        except RuntimeError as exc:
            log.warning("gemini: analisis fallido", extra={"tarea": solicitud.tarea})
            return ResultadoIA(modelo=self._modelo, error=str(exc))

        resultado = ResultadoIA(
            texto_libre=salida,
            modelo=meta.get("modelo", self._modelo),
            prompt_version=version_de(solicitud.tarea),
            tokens_entrada=meta.get("tokens_entrada"),
            tokens_salida=meta.get("tokens_salida"),
        )
        if recortado:
            log.info("texto recortado para la IA",
                     extra={"original": len(solicitud.texto), "enviado": MAX_CARACTERES})
        return resultado

    def conversar(
        self,
        pregunta: str,
        contexto: str,
        *,
        referencia: str = "",
        adjuntos: list | None = None,
    ) -> ResultadoIA:
        """Responde una pregunta usando SOLO el contexto dado.

        El prompt exige citar documento y pagina, y admitir cuando la respuesta
        no esta. Un chat que completa huecos con lo que le suena es peor que no
        tener chat: aqui lo que se responde se usa para decidir una oferta.
        """
        from backend.conectores.ia.prompts import PROMPT_CHAT, VERSION_CHAT

        prompt = PROMPT_CHAT.format(
            referencia=referencia or "la licitación",
            contexto=contexto[:MAX_CARACTERES],
            pregunta=pregunta.strip(),
        )
        try:
            # Los escaneados van tal cual: sin esto, una licitacion cuyas
            # bases son fotos no se podria consultar en absoluto.
            salida, meta = self._pedir(prompt, adjuntos=adjuntos or [])
        except RuntimeError as exc:
            return ResultadoIA(modelo=self._modelo, error=str(exc))

        return ResultadoIA(
            texto_libre=salida,
            modelo=meta.get("modelo", self._modelo),
            prompt_version=VERSION_CHAT,
            tokens_entrada=meta.get("tokens_entrada"),
            tokens_salida=meta.get("tokens_salida"),
        )

    def estado(self) -> dict[str, Any]:
        return {
            "proveedor": self.nombre,
            "disponible": bool(self._api_key),
            "modelo": self._modelo,
            "usadas_hoy": self._usadas_hoy,
            "tope_dia": self._max_dia,
            "rpm": self._rpm,
        }

    # --- Utilidad ------------------------------------------------------------

    @staticmethod
    def extraer_json(texto: str) -> dict | list | None:
        """Saca el JSON de la respuesta aunque venga envuelto en ```json.

        Con responseMimeType el modelo devuelve JSON limpio, pero no siempre:
        si falla, es mejor rescatarlo que descartar la llamada ya pagada.
        """
        if not texto:
            return None
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            pass
        m = re.search(r"```(?:json)?\s*(.+?)\s*```", texto, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        m = re.search(r"([\[{].*[\]}])", texto, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        return None
