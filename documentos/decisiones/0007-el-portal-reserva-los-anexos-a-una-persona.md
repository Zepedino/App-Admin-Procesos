# 0007 — El portal reserva los anexos a una persona, y eso se respeta

**Estado:** ⚠️ **SUPERADA por [0008](0008-descarga-de-anexos-de-a-uno.md)**
**Afecta a:** `backend/conectores/portal/`, M2 documentos, PRD RF-2.2 y RF-2.3

> **Esta decisión partió de una medición mal hecha.** El HTTP 403 que se
> observó en la página de anexos no era un bloqueo deliberado a clientes
> automatizados: era limitación por frecuencia, provocada por las propias
> pruebas, lanzadas una tras otra en pocos minutos. Al espaciarlas, la página
> responde 200 y lista los anexos.
>
> Se conserva el documento, en vez de reescribirlo, porque el error es la
> parte útil: **un 403 repetido no prueba una política; puede ser solo
> ritmo.** La forma de distinguirlos es esperar y volver a medir, que es
> exactamente lo que no se hizo aquí.
>
> Lo que sí sigue vigente de este documento: la revisión de los términos de
> uso, y la regla de no rodear ningún control del portal.

## Contexto

El objetivo era que el sistema descargara solo las bases y anexos de una
licitación. Antes de construirlo había dos preguntas abiertas: si los términos
de uso del portal lo permiten, y si técnicamente se puede.

### Lo que dicen los términos de uso

Revisados en `chilecompra.gob.cl/terminos-y-condiciones`:

- **No prohíben** automatizar. Las palabras «robot», «spider», «scraping» y
  «crawler» no aparecen.
- La información de los procesos es pública: *«su acceso y uso por parte del
  público en general, no se encuentra restringido»*.
- **Sí** es causal de bloqueo indefinido de un proveedor *«si se realizan
  operaciones mediante BOT en el sistema que puedan comprometer la seguridad
  y/o disponibilidad de la plataforma»*.
- **Sí** prohíben *«sobrecargar, deteriorar, impedir o limitar su
  funcionamiento»*.
- `mercadopublico.cl/robots.txt` responde 404: no hay ninguna ruta bloqueada.

Conclusión: lo prohibido no es automatizar, es hacerlo a un ritmo que afecte al
portal. Esa es exactamente la política que RF-2.3 ya exigía.

### Lo que dice el portal cuando se le pregunta

Medido con un navegador real (Playwright) y nuestro user-agent identificable
`sgl-ito-serviu/0.1 (+mailto:…)`, sin disfraz:

| Página | Respuesta |
|---|---|
| Ficha pública (`DetailsAcquisition.aspx`) | **HTTP 200**, 14.072 caracteres |
| Lista de anexos (`ViewAttachment.aspx`) | **HTTP 403** |

Probado dos veces y en dos licitaciones. El 403 es consistente. La misma
página abierta en un navegador de persona sí lista los 14 archivos.

El portal, entonces, **distingue a propósito**: entrega la ficha a un cliente
automatizado y reserva los anexos a un navegador de persona.

## Decisión

**No se rodea el 403.** Concretamente, no se usa stealth, ni user-agent
falsificado, ni proxies, ni servicios de resolución de captchas, ni se
reintenta la petición con otra identidad.

Se construye el conector `backend/conectores/portal/` que:

1. Lee la **ficha pública**, que el portal sí entrega, y de ahí saca datos que
   la API no da: plazos de pago, etapas, toma de razón, moneda y los
   **reclamos por incumplir plazo de pago** del organismo (RF-6.6).
2. Extrae de esa misma ficha el **enlace directo a la lista de anexos** y lo
   deja a un clic en la pantalla de documentos.
3. Si el portal responde 403, lo **informa en pantalla** con su explicación.

La descarga la hace el operador: un clic abre la lista, baja los archivos y los
suelta en la zona de carga. Todo lo que viene después —versionado por hash,
detección de adendas, extracción de texto, análisis con IA, chat— ya es
automático y no cambia.

## Consecuencias

**A favor**

- Cero zona gris: no se evita ningún control del portal.
- El riesgo de bloqueo de la cuenta de la consultora no se toca.
- La parte cara ya está construida y es la misma venga el archivo de donde
  venga.
- El conector queda listo: si ChileCompra autoriza el acceso automatizado, se
  enchufa la descarga sin tocar M2.

**En contra**

- Quedan ~1 minuto de trabajo manual por licitación que de verdad interesa.
  Se asume: solo se hace para las que pasan el filtro, no para las 1.200
  diarias.

**Obligaciones que esto impone**

- El user-agent **nunca** finge ser un navegador de persona. Hay un test que
  falla si alguien pone «Mozilla» o «Chrome» en él.
- Cola secuencial, delay configurable (5 s) y tope diario bajo (10).
- Los datos de contacto de funcionarios que trae la ficha se recortan **antes
  de guardar**, no al mostrar (PRD §4.4.1 y Ley 21.719).

## Camino para levantar la restricción

Pedir acceso autorizado a ChileCompra, mesa de ayuda **600 0061 211**,
explicando el caso de uso y el ritmo. Es la vía correcta para automatizar la
descarga completa, y no requiere cambiar el diseño.
