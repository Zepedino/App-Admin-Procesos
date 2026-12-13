# 0009 — El cuadro de ofertas sí está publicado, y corrige la decisión anterior

**Estado:** vigente
**Corrige:** una afirmación equivocada que llegó a quedar escrita en
`documentos/FUNCIONALIDADES.md`.

## Qué se había dicho, y por qué estaba mal

Se dijo que *«el desglose itemizado del presupuesto de la competencia no
existe: el portal publica el monto total, no las partidas»*.

Eso se concluyó mirando **solo los anexos del comprador** (`imgAdjuntos`), que
es la zona del portal donde están las bases. Ahí efectivamente no está.

Pero la ficha pública tiene **otras tres zonas** que no se habían abierto, todas
bajo `StepsProcessAward/`:

| Control | Página | Qué trae |
|---|---|---|
| `imgCuadroOferta` | `OpeningFrame.aspx` | **Cuadro de ofertas** |
| `imgAperturaElectronica` | `PreviewElectronicOpening.aspx` | Acta de apertura |
| `imgAdjudicacion` | `PreviewAwardAct.aspx` | Resolución de adjudicación |

El cuadro de ofertas es un **frameset**: el documento principal no tiene
`body`, y leerlo con un selector normal da un *timeout* que es fácil confundir
con «la página no existe». Hay que entrar por los marcos.

Dentro hay dos cosas que sí responden la pregunta:

1. **Resumen de ofertas** (`SupplySummary.aspx`): el total de cada oferente y
   **qué tipos de anexo subió** cada uno (económicos, técnicos, garantías…).
2. **Cuadro Comparativo por Línea** (`ViewComparativeTableByLine.aspx`): por
   cada línea de la compra, el **precio unitario y el monto** de cada oferente.
   También se descarga en Excel desde el portal.

## La lección

Es la segunda vez en este proyecto que una conclusión sobre el portal resulta
falsa por no haber mirado lo suficiente (la primera fue la
[0007](0007-el-portal-reserva-los-anexos-a-una-persona.md), donde un 403 por
ritmo se tomó por una política). **Antes de escribir en el entregable que algo
«no se puede», hay que haber abierto todas las zonas de la ficha, no una.**

## Qué tan itemizado está, de verdad

Conviene no pasarse al otro extremo. El desglose es **por línea de la compra**,
no por partida de presupuesto:

- Si la licitación se publicó con **una sola línea** —como `638-21-LR26`,
  medida— el desglose repite el total y no agrega nada. La pantalla lo dice en
  vez de aparentar un detalle que no hay.
- Si tiene **varias líneas**, se ve cuánto puso cada oferente en cada una.

El Formulario N°7 (oferta económica) del adjudicado se descargó y se leyó: en
este caso trae **un valor global y un plazo**, sin partidas. O sea, el
itemizado fino depende de qué pidió el comprador en sus formularios, no del
portal.

## Decisión

1. El conector gana `obtener_comparativa(codigo)`, con el mismo trato que el
   resto: tope diario, delay entre peticiones, user-agent identificable, y un
   403 se informa como **ritmo**, nunca se reintenta con otra identidad.
2. Se guarda en `cuadros_de_ofertas`, **separado** de la evaluación extraída
   por IA. Mezclarlas impediría saber qué dato vino de dónde, y la regla es que
   ningún dato de IA se muestre sin su origen al lado.
3. Cuando el portal y el acta dan montos distintos, **la pantalla lo avisa**.
   Dos fuentes que discrepan es justo lo que hay que ver antes de ofertar.
4. **El RUT de los oferentes no cruza el borde del conector.** Aparece en el
   resumen de ofertas y se descarta al leerlo; el contrato `OfertaPortal` ni
   siquiera tiene un campo donde ponerlo, y un test lo fija. El nombre sí se
   guarda: sin él no se sabe contra quién se compite.

## Lo que queda abierto, y no es decisión técnica

> **CORREGIDO.** Lo que decía esta sección era falso: el cuadro de ofertas
> **no** enlaza los anexos de cada oferente. Se verificó guardando el HTML de
> la fila. Ver [0010](0010-el-portal-no-publica-los-archivos-de-los-oferentes.md),
> que la reemplaza. El texto original se deja abajo porque el error es parte
> de lo aprendido: se afirmó sin abrir la fila.

<details><summary>Lo que decía (incorrecto)</summary>


El cuadro de ofertas enlaza también los **anexos que subió cada oferente**, y
se descargan por el mismo botón de fila, sin captcha. Entre ellos está el
**plan de trabajo y metodología** del competidor y los **formularios de cada
profesional** de su equipo — es decir, exactamente lo que explica los puntos
que se perdieron en Experiencia Profesional y Metodología.

**No se implementó la descarga de esos anexos**, por dos razones que no se
resuelven programando:

- Son documentos públicos, pero están llenos de **datos personales de
  terceros**: RUT, domicilio, teléfono, certificados de título, CV. La regla
  dura n.º 1 del PRD prohíbe mandar al LLM «datos de trabajadores […] ni
  documentos con nombres», y el currículum de un competidor es justo eso.
- Guardarlos crea una base de datos de personas que no son clientes ni
  trabajadores de la consultora, con la Ley 21.719 pendiente de verificar.

Leer el acta de evaluación —que ya se hace— da los **puntajes** sin necesidad
de guardar el expediente de nadie. Esa es la línea que se mantiene mientras no
haya una decisión explícita en contra.

</details>
