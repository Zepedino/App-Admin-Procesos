# Procedimiento — M3 Analisis IA y chat

**Version:** 1.0 · **Responsable:** Encargado de licitaciones · **Ultima revision:** 2026-12-05

## Objetivo

Sacar de las bases lo que la API de Mercado Publico no entrega —sobre todo el
monto, que falta en el 69 % de las licitaciones— y poder preguntar sobre una
licitacion sin leerse 200 paginas.

## Antes de empezar

1. Los documentos deben estar cargados (ver el PROCESO de M2).
2. Tiene que haber texto: un PDF escaneado no sirve hasta que haya OCR.
3. Debe haber clave de Gemini en `.env` (`GEMINI_API_KEY`) y
   `LLM_PROVIDER=gemini`.

## Flujo

| Paso | Donde | Que pasa |
|---|---|---|
| Elegir licitacion | `/analisis/` | Salen primero las que tienen documentos |
| Analizar | boton **Analizar bases** | Dos llamadas al modelo, en segundo plano |
| Revisar | tabla de datos extraidos | Cada dato con su documento y pagina |
| Corregir | boton **Corregir** | Queda registrado quien y cuando |
| Preguntar | chat al final | Responde solo con las bases, citando |

## Como leer lo que devuelve

Todo dato lleva una marca **IA** y su fuente: `02 Bases Administrativas.pdf, p. 4`.
Pulsando la fuente se abre el documento para comprobarlo.

> **Ningun monto se usa sin comprobarlo en el documento.** El modelo puede
> equivocarse, y un monto mal leido que llega a una oferta se paga. Por eso la
> fuente va siempre al lado y por eso existe el boton de corregir.

Un dato **sin documento ni pagina** aparece marcado como *no verificable*: el
modelo lo afirmo pero no dijo de donde, asi que no hay forma de contrastarlo.
Tratarlo como dudoso.

## Limites del nivel gratuito

| Limite | Valor | Que pasa al alcanzarlo |
|---|---|---|
| Por minuto | ~10 consultas | El sistema espacia las llamadas solo |
| Por dia | segun el plan | Se detiene y lo dice; se retoma al dia siguiente |
| Texto por consulta | 120.000 caracteres | Se recorta y queda registrado |

Google usa el contenido del nivel gratuito para mejorar sus productos. Por eso
**solo se envian las bases y anexos publicos del portal**, nunca documentos
internos ni datos de trabajadores. La comprobacion es automatica y corta el
envio si detecta RUT de personas o remuneraciones.

## Que hacer si falla

| Sintoma | Causa | Accion |
|---|---|---|
| "El chat necesita una clave de Gemini" | Falta `GEMINI_API_KEY` | Ponerla en `.env` y reiniciar |
| "No hay texto que leer" | Los PDF son escaneos | Pendiente conectar OCR |
| "la clave no es valida" | Clave mal copiada | Revisar en `.env` |
| "tope diario" | Se agotaron las consultas | Esperar al dia siguiente |
| El chat dice "no encuentro eso" | No esta en las bases cargadas | Comprobar que esten todos los anexos |

## Bitacora de cambios

| Version | Fecha | Cambio |
|---|---|---|
| 1.0 | 2026-12-05 | Version inicial: datos clave, resumen y chat con citas |
