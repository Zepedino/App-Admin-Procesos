# 0008 — Los anexos se bajan de a uno, nunca por el botón con captcha

**Estado:** aceptada
**Supera a:** [0007](0007-el-portal-reserva-los-anexos-a-una-persona.md)
**Afecta a:** `backend/conectores/portal/`, M2 documentos, PRD RF-2.2 y RF-2.3

## Contexto

La decisión 0007 concluyó que el portal reservaba la página de anexos a un
navegador de persona, porque respondía HTTP 403 a nuestro cliente. Esa
conclusión era falsa: el 403 venía de pedir demasiado seguido durante las
propias pruebas. Espaciando las peticiones, la misma página responde **200** y
lista los anexos con nombre, tipo, descripción, tamaño y fecha.

Al mirarla con calma aparece la estructura real de la página:

| Control | Qué exige |
|---|---|
| Botón de descarga de **cada fila** | Nada. Entrega el archivo directamente |
| Botón **«Descargar seleccionados»** (zip con todos) | **Resolver un captcha** |

Medido en `638-21-LR26`: 20 anexos listados; el botón de la primera fila
entregó un PDF de 2.354.616 bytes, coincidente con los 2.299 KB declarados.

## Decisión

**Se bajan los anexos de a uno, por el botón de cada fila. Nunca por el botón
de descarga masiva.**

No porque sea más eficiente —no lo es—, sino porque el camino masivo pasa por
un captcha. Resolver captchas no es una opción, ni a mano ni con servicios
externos: es un control de la contraparte y se respeta. De a uno se obtiene
exactamente el mismo contenido sin tocarlo, y además reparte la carga en el
tiempo en vez de concentrarla.

Entre archivo y archivo se espera `SCRAPER_DELAY_SEG` (5 s por defecto). Una
licitación con 20 anexos tarda un par de minutos, y por eso la descarga corre
en segundo plano y la pantalla lo avisa.

Cada archivo entra por `guardar_archivo`, la misma puerta que usa una persona
al soltarlo. Así el versionado por hash, la detección de adendas, la
extracción de texto y la clasificación no se reimplementan: ya estaban.

### Sobre el 403

Cuando aparece, el sistema devuelve el estado `ritmo` y le dice al operador
que espere unos minutos. **No se reintenta con otra identidad, ni con otro
user-agent, ni desde otra IP.** Un 403 es una señal de la contraparte sobre el
ritmo, no un obstáculo que rodear.

## Consecuencias

**A favor**

- Lo que el usuario pedía funciona: pulsar un botón y que los archivos
  aparezcan dentro de la aplicación, listos para el análisis y el chat.
- No se toca ningún control del portal.
- El ritmo es más suave que el de una persona que pulsa «descargar todo».

**En contra**

- Es lento por diseño: 5 s por archivo.
- Si el portal endurece el control por frecuencia, bajará el rendimiento. Se
  acepta: la alternativa sería acelerar, que es justo lo que los términos de
  uso prohíben.

**Obligaciones que esto impone**

- El user-agent **nunca** finge ser un navegador de persona. Hay un test que
  falla si aparece «Mozilla» o «Chrome» en él.
- El botón de descarga masiva **no se usa**. Hay un test que fija que el
  selector apunta a los botones de fila y no al del captcha.
- Cola secuencial, sin paralelismo, y tope diario bajo.

## La lección que deja 0007

Un 403 repetido no prueba una política de la contraparte. Puede ser solo
ritmo. Antes de concluir que algo está prohibido —y de construir todo el
diseño alrededor de esa conclusión— hay que esperar y volver a medir.
