# Qué hace el sistema hoy

Entregable de avance. Aquí solo está **lo que funciona y se puede mostrar**: cada
punto se ha ejecutado contra la API real de Mercado Público, contra el portal real,
contra documentos reales y contra Gemini. Lo que falta se dice al final, con el
mismo detalle, y se distingue lo que depende de una decisión de lo que depende de
un tercero.

---

## El problema que resuelve

Una consultora de inspección técnica de obra que trabaja para el SERVIU tenía
todo el ciclo de una licitación repartido entre el portal de Mercado Público,
correos, planillas y la memoria de las personas. El sistema lo reúne en un solo
lugar: una licitación entra por el radar y sale como contrato, sin volver a
digitarse en ningún punto.

---

## Para qué sirve esto, en concreto

Tres cosas que hoy cuestan trabajo o no se hacen, y que el sistema cambia.

### 1. Dejar de perder licitaciones que ni se vieron

En 8.132 licitaciones de siete días hábiles, el filtro por palabras clave
capturó **cero** del SERVIU, que es el cliente principal. No porque no las
hubiera: el SERVIU las titula «Fiscalización Técnica de Obras», no «inspección
técnica», y algunas se llaman solo «LP 110-2026», que ninguna palabra clave
encontraría jamás.

Con la vigilancia por organismo aparecieron **40 licitaciones** que antes eran
invisibles, y cuesta **13 llamadas de las 10.000** diarias.

Una sola licitación recuperada paga el sistema entero.

### 2. Decidir con el dato, no con la impresión

La API **no entrega el monto en el 69 % de los casos** (94 de 138) y **nunca**
dice si la visita a terreno es obligatoria: el campo existe y llega vacío en
las 138. Las dos cosas están en las bases, y hasta ahora había que leerlas.

Si la visita es obligatoria y no se va, la oferta queda fuera. Eso es una
licitación perdida por no haber abierto un PDF.

### 3. Saber con qué se gana antes de escribir la propuesta

El caso real: se perdió por **17,70 puntos**, el que perdió era **$2,2 millones
más barato**, y **ningún precio habría dado vuelta esa licitación** porque el
precio pesaba 10 % y ya tenía el máximo. La distancia estaba en experiencia
profesional y metodología.

Esa conclusión cambia dónde se invierte el esfuerzo en la próxima propuesta.
Con una sola acta ya es útil; con quince, dice qué pide cada organismo.

---

## Hacia dónde puede crecer

Lo construido es la base de algo más grande, y el diseño ya lo contempla: cada
módulo se agrega creando su paquete y registrándolo, sin tocar el núcleo. Hay
pruebas que fallan si alguien rompe esa regla.

| Lo que viene | Qué habilita | Qué falta |
|---|---|---|
| **Seguimiento de adjudicaciones** | Precio de la competencia al día, sin trabajo manual | Nada técnico: sale de la API que ya se usa |
| **Más actas leídas** | Qué pide cada organismo y cuánto pesa el precio ahí | Volumen: una licitación trabajada a la vez |
| **Puesta en marcha al ganar (M5)** | Que los primeros diez días no dependan de la memoria | Saber qué hacen hoy en esos diez días |
| **Flujo de caja (M6)** | Cuándo entra la plata de cada contrato | Si SERVIU y Servicio de Salud son dos clientes |
| **Multas y descuentos (M7)** | Alerta antes de que venza el plazo, no después | Nada: depende de M5 y M6 |
| **App de terreno (M8)** | El informe de visita se escribe una vez, en obra | Definir retención de datos (Ley 21.719) |

Tres de esas cinco esperan **una conversación**, no código. Esa es la
diferencia entre un sistema a medio construir y uno que está esperando
decisiones del negocio.

---

## Todo lo que hace, en una página

Cada fila es una funcionalidad construida y probada. Más abajo cada una tiene
su propia sección, con el detalle y las cifras.

| # | Funcionalidad | En una frase |
|---|---|---|
| 1 | **Radar** | Sincroniza Mercado Público a diario y filtra lo que calza con el perfil |
| 2 | **Documentos** | Las bases y anexos dentro del sistema, versionados por contenido |
| 3 | **Descarga de anexos** | Baja sola todos los archivos de una licitación desde el portal |
| 4 | **Ficha del portal** | Trae lo que la API no entrega: reclamos de pago, plazos, etapas |
| 5 | **Análisis con IA** | Saca monto, visita obligatoria y garantías de las bases, con su cita |
| 6 | **Por qué ganó quien ganó** | Lee el acta y el cuadro de ofertas: puntajes criterio a criterio |
| 7 | **Con qué se presentó cada oferente** | Equipo, metodología y dónde se abrió la distancia; si el precio podía darlo vuelta |
| 8 | **Matriz de decisión** | La empresa pone los pesos, el sistema puntúa y recomienda |
| 9 | **Ranking por tramos** | Ordena las licitaciones comparándolas dentro de su tramo de monto |
| 10 | **Equipo y capacidad** | Quién está libre y cuánta caja hay, para saber si se puede tomar |
| 11 | **Chat sobre una licitación** | Preguntar en lenguaje normal; responde solo con las bases, citando |
| 12 | **Procesos documentados** | Cada flujo tiene su procedimiento escrito, publicado en la app |
| 13 | **Protecciones** | Cuota, ritmo, secretos, datos personales, auditoría |
| 14 | **Base de datos** | El modelo único que permite que nada se digite dos veces |

---

## Las cifras

Todas medidas contra la API real, el portal real y documentos reales.

| Cifra | Qué significa |
|---|---|
| **8.132** licitaciones revisadas | 7 días hábiles de Mercado Público analizados |
| **0** del SERVIU capturadas por palabras clave | El cliente principal era invisible para el filtro de texto |
| **40** licitaciones del SERVIU recuperadas | Lo que aportó la vigilancia dirigida por organismo |
| **13** llamadas de 10.000 | Lo que cuesta esa vigilancia al día |
| **69 %** de licitaciones sin monto en la API | 94 de 136. El monto suele estar en las bases, y la IA lo saca |
| **100 %** sin fecha de visita a terreno | 136 de 136. La API tiene el campo, pero llega vacío siempre. Si la visita es obligatoria y no se va, la oferta queda fuera |
| **3 segundos** entre llamadas | Medido: con menos, el 85 % de las llamadas fallaba y reintentaba |
| **0,19 segundos** para rankear 136 | El ranking completo, recalculado desde cero |
| **27 tablas, 379 campos** | El modelo de datos |
| **250 pruebas automáticas** | Incluidas las que impiden romper la arquitectura |

---

## Para armar la presentación

Sugerencia de recorrido, que es el mismo que hace una licitación en el sistema:

1. **El problema** — todo repartido entre el portal, correos, planillas y la memoria
2. **Radar** — y el hallazgo del FTO, que es la mejor historia del proyecto
3. **Descarga y documentos** — las bases entran solas
4. **Análisis con IA** — el monto que la API no da, con su página de origen
5. **Matriz y ranking** — qué mirar primero y por qué
6. **Equipo y caja** — si hay con quién tomarla
7. **Competencia** — por qué se perdió una licitación, con los puntajes
8. **Con qué se presentó cada uno** — y por qué bajar el precio no servía
9. **Chat** — preguntarle a la licitación, con la cita al lado
10. **Qué falta** — y la distinción entre lo que espera una decisión y lo que no

Las capturas vienen en dos carpetas: `presentacion/` sigue este recorrido, y
`desarrollo/` tiene las pantallas internas —módulos, jobs, cuota, auditoría,
revisión semanal— que **no van a esta presentación**. Son para quien construye
o mantiene el sistema; en una demostración solo invitan a preguntar por lo que
todavía no está.

Tres diapositivas que vale la pena no saltarse, porque son las que distinguen
esto de una demo bonita:

- **«Un criterio sin dato no vale cero»** (sección 8). Es lo que hace que la
  nota sea honesta en vez de parecer completa.
- **«Bajar el precio no habría bastado»** (sección 7). Convierte una derrota
  en una instrucción concreta para la próxima propuesta.
- **«No encuentro eso en los documentos cargados»** (sección 11). Un chat que
  rellena huecos con lo que suele pasar es peor que no tener chat.

---

## 1. Radar: encuentra las licitaciones que importan

![La bandeja del día: lo que hay que mirar hoy](capturas/presentacion/01-bandeja-del-dia.png)
*La bandeja del día: lo que hay que mirar hoy.*

Sincroniza Mercado Público todos los días y filtra lo que calza con el perfil
de la consultora.

| Qué hace | Detalle |
|---|---|
| Sincronización nocturna | 23:15, dentro de la ventana 22:00–07:00 que exige ChileCompra |
| Refresco de lo que cierra pronto | Cada 4 horas para lo que cierra en menos de 72 h |
| Vigilancia dirigida de organismos | Consulta a los 13 SERVIU cada mañana por su código |
| Aviso de cierres inminentes | Diario, para lo que cierra en menos de 48 h |
| Detección de adendas | Si cambia la fecha de cierre, el monto o el estado, queda el antes y el después |
| Descarte con motivo tipificado | Once motivos, obligatorios; «Otro» exige explicación escrita |
| Lista negra de organismos | Un organismo excluido entra ya descartado, con el motivo registrado |

### El valor agregado, con números

**En 8.132 licitaciones de 7 días hábiles, el filtro por palabras clave capturó
cero licitaciones del SERVIU**, que es el cliente principal. No porque no las
hubiera: el SERVIU las titula *«Fiscalización Técnica de Obras» (FTO)*, no
*«inspección técnica»*. Se perdían 11 del rubro exacto, incluidas varias de los
programas DS49 y DS27.

Hay un segundo problema que las palabras no resuelven: el listado diario de la
API **no dice de qué organismo es cada licitación**, y el SERVIU publica
licitaciones llamadas solo `LP 110-2026`. Ningún filtro de texto las encontraría.

**La vigilancia dirigida lo cierra:** se consulta a cada organismo por su
código y devuelve todo lo que tenga abierto, se llame como se llame. Trajo **40
licitaciones del SERVIU** que antes eran invisibles, a un coste de 13 llamadas
de las 10.000 diarias.

> Detalle que costó encontrarlas: de los 13 SERVIU, **solo uno** se llama
> «SERVIU» en el catálogo de ChileCompra. Los otros doce figuran como «SERVICIO
> DE VIVIENDA Y URBANIZACIÓN». Buscar la sigla encontraba uno de trece.

---

## 2. Documentos: las bases dentro del sistema

![Dónde hay bases cargadas y dónde no](capturas/presentacion/06-documentos.png)
*Dónde hay bases cargadas y dónde no.*

| Qué hace | Detalle |
|---|---|
| Carga manual, para lo que no está en el portal | Arrastrar y soltar varios archivos a la vez (lo del portal lo trae solo la sección 3) |
| Versionado por huella SHA-256 | El mismo contenido no duplica |
| **Detección de adendas** | Si un archivo cambia de contenido, se guarda como versión nueva y se marca en rojo |
| Clasificación automática | Bases administrativas, técnicas, formularios, anexos, resoluciones |
| Extracción de texto | De PDF, con el número de página de cada fragmento |
| Distingue escaneado de error | Un PDF que es una foto no es un archivo roto |
| Descarga y vista del texto | Cada archivo se abre, y su texto se puede revisar |

### El valor agregado

Volver a subir las bases cuando se acerca el cierre **detecta automáticamente si
el organismo publicó una adenda**. Es lo que evita preparar una oferta contra una
versión vieja del pliego.

El texto se guarda con marcadores de página. No es cosmético: es lo que permite
que un dato extraído por IA pueda citar *dónde* lo leyó.

---

## 3. Descarga los anexos del portal, sola

![Los anexos bajados del portal, con su versión y su hash](capturas/presentacion/07-anexos.png)
*Los anexos bajados del portal, con su versión y su hash.*

Un botón en cada licitación baja **todos sus anexos** desde Mercado Público y
los deja dentro de la aplicación, listos para el análisis y el chat.

Probado en una licitación real del SERVIU: **20 anexos listados**, descargados y
guardados con su nombre, tipo, descripción y tamaño del portal. Los tamaños
coinciden con los declarados (2.299 KB → 2.354.616 bytes).

| Qué hace | Detalle |
|---|---|
| Descarga automática | Pulsar un botón; los archivos entran solos |
| De a uno, con pausa | 5 segundos entre archivos, cola secuencial, sin paralelismo |
| En segundo plano | Una licitación con 20 anexos tarda minutos; la pantalla avisa y se puede seguir trabajando |
| Entra por la misma puerta | Versionado por hash, detección de adendas, extracción de texto y clasificación salen gratis |
| Vuelve a bajar = detecta adendas | Si el organismo cambió un archivo, aparece como versión nueva marcada en rojo |

### Por qué de a uno, y no «descargar todo»

La página de anexos tiene dos caminos:

| Control | Qué exige |
|---|---|
| Botón de descarga de **cada fila** | Nada |
| Botón **«Descargar seleccionados»** (zip con todos) | **Resolver un captcha** |

**Se usa el primero y nunca el segundo.** Resolver captchas no es una opción:
es un control de la contraparte. De a uno se obtiene el mismo contenido sin
tocarlo, y reparte la carga en el tiempo en lugar de concentrarla. Hay una
prueba automática que falla si alguien reapunta el código al botón del captcha.

Lo mismo con el user-agent: el sistema se identifica como lo que es, con correo
de contacto, y no finge ser un navegador de persona. Otra prueba falla si
aparece «Mozilla» o «Chrome» en él.

Si el portal responde **HTTP 403** —señal de que se está pidiendo demasiado
seguido—, el sistema lo dice y pide esperar. No reintenta con otra identidad.

Los términos de uso se revisaron antes de construirlo: no prohíben automatizar,
sí prohíben sobrecargar la plataforma. De ahí el delay, la cola secuencial y el
tope de licitaciones por día.

## 4. Y de la ficha: lo que la API no entrega

![La ficha, con enlace directo a Mercado Público](capturas/presentacion/03-ficha-licitacion.png)
*La ficha, con enlace directo a Mercado Público.*

El mismo conector lee la ficha pública y guarda datos que no están en la API:

| Qué trae | Por qué importa |
|---|---|
| **Reclamos por incumplir plazo de pago** | Riesgo de contraparte **antes** de postular (RF-6.6). En la licitación de prueba: **7** en 12 meses |
| Plazos y opciones de pago | «30 días contra la recepción conforme de la factura» |
| Etapas del proceso, toma de razón, moneda, tipo de convocatoria | No vienen en el listado de la API |

### Datos de personas: se recortan antes de guardar

La ficha pública trae nombre, correo y teléfono de los funcionarios
responsables del pago y del contrato. **No se guardan.** En la licitación de
prueba se omitieron **6 datos de contacto** antes de escribir en la base. El
RUT del organismo sí se conserva: identifica a la contraparte, no a una
persona.

---

## 5. Análisis con IA: saca lo que la API no da

![Cada dato con el documento y la página de donde salió](capturas/presentacion/08-analisis-ia.png)
*Cada dato con el documento y la página de donde salió.*

Lee las bases cargadas y extrae lo que no viene en Mercado Público.

| Dato que extrae | Por qué hace falta |
|---|---|
| **Monto y su naturaleza** | **El 69 % de las licitaciones no trae monto en la API** (94 de 136 medidas) |
| **Visita a terreno y si es obligatoria** | El campo existe en la API y viene vacío **siempre**, en las 136 |
| Garantías, con porcentaje y vigencia | Solo están en las bases |
| Plazo de ejecución, forma de pago | Idem |
| Experiencia mínima exigida | Idem |
| Criterios de evaluación y ponderadores | Idem |

### Cada dato lleva su fuente

Esto es lo que separa un asistente útil de uno peligroso. El sistema guarda, por
cada dato:

- el **nombre del archivo** de donde salió,
- la **página**,
- el **fragmento literal**.

Ejemplo real extraído por el sistema:

```
Monto                          = $48.500.000.-
  fuente: 02 Bases Administrativas Especiales EX-SAAM.pdf, p. 1
  cita  : «El monto maximo disponible es de $48.500.000.- (cuarenta y ocho…»

Visita a terreno (OBLIGATORIA) = 12 de diciembre de 2026 a las 10:00 horas
  fuente: 02 Bases Administrativas Especiales EX-SAAM.pdf, p. 2

Garantía fiel cumplimiento     = 5%  (vigencia 24 meses)
  fuente: 02 Bases Administrativas Especiales EX-SAAM.pdf, p. 2
```

Si el modelo afirma algo **sin decir de dónde**, el dato aparece marcado en rojo
como *«sin fuente»*, porque no se puede ir a comprobarlo. Y cualquier dato se
puede corregir a mano: la corrección queda registrada con quién y cuándo, y el
dato deja de marcarse como generado por IA.

### Lee también las bases escaneadas

Muchas bases son fotos del documento, sin texto que extraer. El sistema las
envía al modelo como archivo y **las lee igual**. Comprobado con un PDF sin nada
de texto extraíble: sacó el monto (`$72.300.000.-`) y la garantía (`UF 200`).

Resuelve el problema del OCR sin instalar ni mantener un motor aparte. Solo se
usa esta vía cuando no hay texto, porque consume muchos más recursos.

---

## 6. Por qué ganó quien ganó

![El histórico de la competencia](capturas/presentacion/12-competencia.png)
*El histórico de la competencia.*

La API entrega el titular: quién se adjudicó, por cuánto y cuántos se
presentaron. **El acta de evaluación entrega lo que explica el resultado**, y
está entre los anexos públicos.

Caso real medido, licitación `638-21-LR26` del SERVIU Magallanes:

| Criterio | Peso | Adjudicado | El otro oferente |
|---|---|---|---|
| Metodología y plan de trabajo | 20 % | 15,00 | 10,00 |
| **Experiencia profesional** | **30 %** | **26,25** | **13,50** |
| Entrevista técnica | 20 % | 14,00 | 14,00 |
| Cumplimiento de requisitos formales | 10 % | 10,00 | 10,00 |
| Sello Huella Chile | 5 % | 5,00 | 5,00 |
| Sello Mujer Consultores | 5 % | 5,00 | 5,00 |
| Precio oferta económica | 10 % | 9,95 | **10,00** |
| **TOTAL** | | **85,20** | **67,50** |
| Monto ofertado | | $452.173.913 | **$450.000.000** |

### Lo que esto cambia

**El que perdió era $2,2 millones más barato.** Ganó la comparación de precio
—10,00 contra 9,95— y perdió la licitación por 17,7 puntos, casi todos en
experiencia profesional.

Bajar el precio no habría servido: el precio pesa **10 %** y ya tenía el
máximo. Los 12,75 puntos de diferencia estaban en otra parte.

El sistema extrae también la **fórmula del puntaje de precio** —
`POE = 100 × (1 − (Oferta − Oferta menor) / Oferta menor)` — para poder
calcular cuánto daría bajar la oferta **antes** de decidir si vale la pena.

### Pantalla de competencia

Las actas leídas se acumulan y responden lo que una sola no puede:

- **Cuánto pesa el precio de verdad** en este rubro, en promedio.
- **Cuántas veces ganó el más barato.**
- **En qué criterio se abre más distancia**, en promedio, entre el adjudicado
  y el resto. Es la lista de dónde conviene trabajar.
- **Contra quién se compite**, cuántas veces y con qué oferta media.

### Qué ofertó cada uno, directo del portal

Tras la apertura pública el portal publica un **cuadro de ofertas** que el
sistema trae sin pasar por el modelo:

- El **total de cada oferente** y el estado de su oferta.
- **Qué tipos de anexo subió** cada uno (económicos, técnicos, garantías).
- El **desglose por línea**: precio unitario y monto de cada oferente en cada
  línea de la compra.

Son dos fuentes para el mismo dato —el portal y el acta que lee la IA— y
**cuando no coinciden, la pantalla lo avisa**. Dos fuentes que discrepan es
justo lo que hay que mirar antes de fijar un precio.

### Hasta dónde llega el itemizado

El desglose es **por línea de la compra**, no por partida de presupuesto.

- Si la licitación se publicó con **una sola línea** —como el caso medido— el
  desglose repite el total y no agrega nada. La pantalla lo dice, en vez de
  aparentar un detalle que no existe.
- Si tiene **varias líneas**, se ve cuánto puso cada oferente en cada una.

Qué tan fino sea el detalle depende de los formularios que pidió el comprador,
no del portal: en el caso medido, el formulario de oferta económica del
adjudicado trae un valor global y un plazo, sin partidas.

### Datos de personas

Muchos oferentes del rubro son personas naturales. **El nombre se guarda** —sin
él no se puede saber contra quién se compite— **y el RUT no.** El prompt pide
no incluirlo y, por si el modelo lo devuelve igual, se recorta antes de
guardar.

---

## 7. Con qué se presentó cada oferente

![Dónde se abrió la distancia, y si el precio podía darlo vuelta](capturas/presentacion/13-comparacion-oferentes.png)
*Dónde se abrió la distancia, y si el precio podía darlo vuelta.*

El puntaje dice **cuánto** sacó cada uno. Esto dice **con qué**: qué equipo
propuso, qué metodología ofreció y dónde el acta le objeta algo. Es lo que
sirve para preparar la propuesta siguiente en el mismo organismo.

Primero, una precisión que fija el alcance: **el portal no publica los archivos
que subió cada oferente.** En el cuadro de ofertas aparecen los nombres de las
categorías que presentó —«Anexos Técnicos», «Anexos Económico»— como texto
plano, sin enlace y sin icono de descarga. Se verificó guardando el HTML de la
fila. Lo público es lo que el comprador cuenta de cada propuesta en el acta de
evaluación, y de ahí sale todo esto.

### Dónde se abrió la distancia

El sistema compara criterio por criterio y deja a la vista solo los que
explican el resultado. Caso real, `638-21-LR26`:

| Criterio | Peso | Adjudicado | El otro | Diferencia |
|---|---|---|---|---|
| Experiencia profesional | 30 % | 26,25 | 13,50 | **+12,75** |
| Metodología y plan de trabajo | 20 % | 15,00 | 10,00 | **+5,00** |

Los criterios empatados no aparecen: no explican nada de la derrota.

### La conclusión que cambia la estrategia

> Ganó por 17,70 puntos. Donde más distancia sacó: experiencia profesional
> (+12,75). El otro ofertaba $2.173.913 menos y perdió igual. **Bajar el precio
> no habría bastado:** quedaban 0,00 puntos por ganar ahí y la brecha era de
> 17,70.

Esa última frase es aritmética, no opinión: el precio pesaba 10 % y el que
perdió ya tenía el máximo. **Ningún precio habría dado vuelta esa licitación.**
La inversión va en la propuesta técnica.

La cuenta la hace el sistema, no el modelo: el modelo entrega los puntajes del
acta y la aritmética está en código probado, para que se pueda comprobar con
una calculadora.

### El perfil de cada uno

Por oferente se muestra el monto, el plazo, el puntaje y, extraído del acta:
cuántos profesionales propuso y de qué especialidad, su metodología en dos
frases, y lo que el acta le reconoce o le objeta. Cada ficha cita el documento
y la página.

En el caso real el acta llega hasta el subcriterio: el adjudicado sacó el
máximo en tres cargos y **50 puntos en Asesor de Topografía**; al otro le
faltaban aspectos de las bases técnicas.

### Lo que no se guarda

El acta **nombra al equipo completo** de cada competidor, con título y a veces
RUT. Del equipo se guardan **cuántos y de qué especialidad, nunca quiénes**:
son personas de terceros. El prompt pide omitirlos y, porque un prompt es una
petición y no una garantía, una lista blanca deja pasar solo los campos
previstos y recorta cualquier RUT antes de guardar.

---

## 8. ¿Conviene postular? La matriz de decisión

![La empresa pone los pesos; el sistema puntúa](capturas/presentacion/10-matriz-decision.png)
*La empresa pone los pesos; el sistema puntúa.*

La empresa define **con qué criterios y con qué peso** se puntúa una
licitación. El sistema puntúa solo lo que puede, pide a mano lo que no, y
pone una nota de 0 a 100 con una recomendación.

### Los criterios vienen cargados y se editan en pantalla

| Criterio | Peso inicial | De dónde sale |
|---|---|---|
| Encaje técnico | 20 % | Automático — puntaje del radar |
| Monto | 15 % | Automático — API o bases |
| Experiencia exigida vs la que hay | 15 % | **Lo pone una persona** |
| Tiempo para preparar la oferta | 10 % | Automático — días hasta el cierre |
| El organismo paga a tiempo | 10 % | Automático — reclamos de la ficha del portal |
| Capacidad disponible | 10 % | Automático — gente libre en el equipo |
| Competencia esperada | 5 % | Automático — cuadros de ofertas leídos |
| Plazo de ejecución | 5 % | Automático — de las bases |
| Caja para aguantar hasta cobrar | 5 % | Automático — caja configurada |
| Margen esperado | 5 % | **Lo pone una persona** |

**Ocho de los diez se puntúan solos.** Dos empezaron pidiéndose a mano y
dejaron de hacerlo cuando apareció su fuente: la capacidad, al construirse la
pantalla de equipo, y la caja, al poderse configurar. El sistema las ascendió
solo, sin tocar los pesos — **la fuente del dato es del sistema, el peso es de
la empresa.**

Los pesos son los del PRD, no los de la empresa: **hay que ajustarlos con
Daniela**. Se cambian desde la pantalla, sin tocar código, y las notas se
recalculan solas.

### Dos reglas que hacen que la nota sea honesta

**Un criterio sin dato no vale cero.** Un cero afirma «esto está mal», y haría
que una licitación buena de la que todavía no se sabe el monto apareciera como
mala. Los criterios sin dato se apartan, y la nota **declara qué porcentaje de
los pesos alcanzó a cubrir**.

Caso real medido:

> **57,1 / 100 · hay que mirarla**
> Esta nota cubre el **50 %** de los pesos. Falta puntuar lo de abajo: con
> esta cobertura la nota dice poco.
>
> **Dónde se cae:** Tiempo para preparar la oferta (0,0) · El organismo paga a
> tiempo (0,0)

Tras poner a mano la nota de experiencia, pasó a **61,3 con 65 % de
cobertura**. La nota se mueve, y se ve por qué.

**El score sugiere; la persona decide** (PRD RF-3.4). Los botones son
*Postular* y *Descartar*, y **el motivo es obligatorio**: una decisión sin
motivo no se puede revisar después contra lo que realmente pasó. La decisión
guarda la nota y la cobertura de ese momento, y todo queda en la auditoría.

### Cada nota dice por qué

Ninguna nota es un número suelto:

- *«$452.173.913 contra un mínimo de $50.000.000 y un ideal de $400.000.000»*
- *«El organismo tiene 7 reclamos por incumplir el plazo de pago en 12 meses»*
- *«En este organismo se presentan 2,0 oferentes en promedio»*
- *«Ya cerró»*

### Lo que todavía pone una persona, y por qué

No es falta de código: tres criterios dependen de módulos que aún no existen
—capacidad en M4, margen en M8, caja en M6—. El sistema **pide la nota en vez
de inventarla**, con una ayuda de qué mirar. Cuando el módulo exista, se le
asigna una regla y la matriz no cambia de forma.

Es también la vía para la idea de **cruzarlo con el presupuesto de la
empresa**: el criterio de margen ya está en la matriz con su peso; lo que
falta es la fuente que lo alimente.

---

## 9. Ranking: cuáles mirar primero, por tramo

![Las 138 licitaciones agrupadas por tramo de monto](capturas/presentacion/11-ranking.png)
*Las 138 licitaciones agrupadas por tramo de monto.*

Las licitaciones puntuadas y ordenadas, **agrupadas por tramo de monto**.

Ranquear todo junto no sirve, y esto no es un detalle de presentación: el
criterio de monto hace que las grandes salgan siempre arriba y el orden deja
de decir nada. Una consultoría de tres meses y una de tres años no compiten
por los mismos recursos, así que **se comparan dentro de su tramo**.

| Tramo | Licitaciones | Mejor nota |
|---|---|---|
| Más de $500 millones | 3 | 65,1 |
| $200 a $500 millones | 3 | 77,7 |
| $50 a $200 millones | 9 | 52,2 |
| Hasta $50 millones | 28 | 42,9 |
| Sin monto publicado | 93 | 57,1 |

### El tramo más grande es «sin monto», y no es un error

93 de 136. Es la misma causa de siempre: **la API no entrega el monto en 7 de
cada 10 licitaciones**. Meterlas en el tramo más bajo las haría competir
contra las pequeñas de verdad, así que van aparte. Al cargar sus bases, el
monto aparece y cada una se mueve a su tramo real.

### La cobertura va al lado de la nota, siempre

Un 80 que cubre el 40 % de los pesos dice mucho menos que un 65 que cubre el
90 %. La nota sola invita a confiar en ella; con la cobertura al lado, se ve
cuánto sustento tiene.

El ranking de las 136 se calcula en **0,19 segundos**, porque lo que es igual
para todas —equipo, caja, competencia típica— se lee una vez y no 136.

---

## 10. Equipo y capacidad: ¿hay con quién tomarla?

![Quién está libre y cuánta caja hay](capturas/presentacion/14-equipo-y-caja.png)
*Quién está libre y cuánta caja hay.*

En este rubro una licitación suele necesitar **una persona**. Así que la
capacidad no es un cálculo fino de horas: es cuánta gente activa está libre.

| Qué se ve | Para qué |
|---|---|
| Quién está en el equipo, con su rol | Saber con qué se cuenta |
| Quién está libre y quién en un contrato | De aquí sale la nota de capacidad |
| Caja disponible y meses antes de cobrar | De aquí sale la nota de caja |

Antes de esta pantalla, la capacidad **se pedía a mano teniendo el dato**, que
es justo lo que no hay que hacer. Al conectarla, la nota de una licitación real
pasó de cubrir el 65 % de los pesos a cubrir el **75 %**.

### Qué datos se guardan de la propia gente, y cuáles no

Solo **nombre, rol y estado**. No hay dónde poner RUT, sueldo, dirección ni
teléfono: la tabla no tiene esos campos, y hay una prueba que falla si
alguien los agrega.

Dos razones, y las dos importan:

1. Los **costos de personal son de Gerencia**. Si no están en esta tabla, no
   hay que proteger el acceso a esta pantalla.
2. Es la **única tabla del sistema con personas de la propia empresa**.
   Manteniéndola pobre, no importa si alguien la exporta a Excel o la deja
   abierta en una presentación.

**Nada de aquí llega nunca a la IA.** La capacidad viaja al resto del sistema
como tres números —total, activos, libres—, nunca como nombres. Hay una prueba
que lo comprueba.

### La caja es un número a mano, a propósito

El flujo de caja real es un módulo que todavía no existe. Mientras tanto, este
valor permite **simular** la decisión: cuánto hay que financiar antes de cobrar
el primer estado de pago.

Puesta en $60 millones, una licitación de $452 millones a 1.140 días exige
financiar unos $23,8 millones antes del primer pago. El sistema lo dice así, y
no como un número suelto.

**Cero significa «sin configurar», no «no hay plata»**: el criterio dice «sin
dato» en vez de puntuar cero. No es lo mismo no tener caja que no haberlo dicho.

---

## 11. Chat sobre una licitación

![Responde solo con las bases, y cita documento y página](capturas/presentacion/09-chat-gemini.png)
*Responde solo con las bases, y cita documento y página.*

Se elige una licitación y se le pregunta en lenguaje normal. Responde **solo con
los documentos cargados** y cita documento y página.

Respuestas reales del sistema:

> **P:** ¿Cuánto es la garantía de fiel cumplimiento y qué vigencia tiene?
> **R:** La garantía de fiel cumplimiento es del 5% del valor total del contrato,
> con una vigencia de 24 meses *(02 Bases Administrativas Especiales EX-SAAM.pdf, p. 2)*.

> **P:** ¿Cuál es el plazo para entregar el informe final?
> **R:** No encuentro eso en los documentos cargados.

**La segunda respuesta es la importante.** Un chat que rellena los huecos con lo
que suele pasar en otras licitaciones es peor que no tener chat: aquí lo que se
responde se usa para decidir una oferta. El sistema está construido para admitir
que no sabe.

---

## 12. Procesos documentados

![Cada flujo, escrito y publicado en la app](capturas/presentacion/15-procedimientos.png)
*Cada flujo, escrito y publicado en la app.*

El problema de origen del levantamiento era que los procesos no estaban escritos.

- Cada módulo lleva su procedimiento escrito **junto al código**, y el sistema lo
  publica dentro de la aplicación, en la pantalla donde se usa.
- Cada estado del ciclo de vida tiene responsable y plazo.
- La «revisión de los viernes» es una pantalla con los pendientes vencidos de
  todo el sistema, y deja registro de quién la hizo.

---

## 13. Lo que protege al usuario

| Protección | Cómo funciona |
|---|---|
| **Cuota de la API** | 10.000 llamadas/día contadas y guardadas; al 80 % el sistema degrada y avisa una vez |
| **Ritmo de llamadas** | 3 segundos entre llamadas. Medido: con menos, el 85 % recibía error y había que reintentar |
| **Ventana horaria** | Las cargas masivas solo corren entre 22:00 y 07:00 |
| **Secretos** | Claves y tickets solo por configuración, nunca en el repositorio |
| **Datos personales** | Al exportar datos de ejemplo se eliminan nombres de funcionarios y RUT de personas |
| **Solo documentos públicos a la IA** | Una comprobación automática corta el envío si detecta RUT de personas o remuneraciones |
| **Auditoría** | Quién cambió qué, con énfasis en montos y estados |
| **Ningún proceso falla en silencio** | Reintenta, registra y avisa |

---

## 14. La base de datos del sistema

Todo lo anterior se apoya en un único modelo de datos. El modelo lo diseñó
Carlos Zepeda, como parte de la aplicación conjunta que desarrolla junto a
Javier. No es una pieza de apoyo: es lo que permite que los módulos crezcan
sin pisarse y que nada se digite dos veces.

| Qué tiene | Detalle |
|---|---|
| **27 tablas, 379 campos** | Licitaciones, organismos, anexos y sus versiones, consultas al portal, análisis, datos extraídos, evaluaciones y ofertas comparadas, cuadro de ofertas del portal, matriz de decisión con sus criterios, notas y decisiones, chat, perfiles de interés, procedimientos, revisiones, auditoría, cuota y caché de la API |
| Esquema versionado | Cada cambio del modelo queda como migración. Una instalación nueva y una que ya tenía datos terminan con el mismo esquema, sin tocar nada a mano |
| El mismo código, dos motores | SQLite para trabajar en un computador sin instalar nada; PostgreSQL para producción |
| Fechas siempre en la misma zona | Las fechas se guardan y se comparan en UTC |
| Cada módulo dueño de sus tablas | Ningún módulo lee las tablas de otro: se comunican por eventos y por un catálogo central |

### El valor agregado

**Las decisiones del modelo son las que hacen que el sistema sea reparable.**
Tres ejemplos concretos:

- Los documentos **no dependen de que la licitación ya exista** en el sistema.
  Se pueden cargar las bases de una licitación que llegó por correo antes de
  que el radar la traiga, y se enlazan solas cuando entra.
- Las versiones de un anexo son filas propias, no un archivo que se
  sobrescribe. Por eso se puede mostrar el antes y el después de una adenda.
- Cada dato extraído por IA guarda su archivo, página y cita en campos
  propios, no en un texto libre. Por eso se puede exigir que **ningún dato
  generado por el modelo se muestre sin su fuente al lado**.

Guardar las fechas en una sola zona horaria parece un detalle: sin eso, el
detector de adendas informaba cambios que no habían ocurrido en cada
sincronización.

---

## Cómo se usa

**Doble clic en `Iniciar aplicacion.bat`.** El lanzador prepara el entorno,
instala lo necesario, crea la base de datos, carga los datos de ejemplo y abre
el navegador. La primera vez tarda uno o dos minutos; después, cinco segundos.

No hace falta escribir ningún comando.

### El día a día, paso a paso

Una licitación recorre siempre el mismo camino. Todo se hace con botones; no
hay que escribir comandos.

**1. Abrir la Bandeja del día.** Trae lo que llegó anoche y todavía no se
revisa. Cuando no queda nada aquí, el día está al día. Cada fila muestra
organismo, monto, cuánto falta para el cierre y por qué entró al radar.

**2. Mirar la ficha.** El código enlaza directo a Mercado Público (↗), por si
se quiere ver el original. La ficha del sistema trae además lo que la API no
da: cuántos reclamos por atraso en los pagos acumula ese organismo y en qué
plazo paga.

**3. Si interesa, «Descargar los anexos del portal».** Baja solo todos los
archivos, uno a uno y con pausa entre ellos. Una licitación con 20 anexos
tarda un par de minutos y avisa en pantalla mientras trabaja.

**4. «Analizar con IA».** Saca de las bases el monto, la visita a terreno, la
garantía y los documentos exigidos. Cada dato aparece con **el archivo y la
página** de donde salió, y se puede corregir a mano: la corrección queda
registrada.

**5. Preguntar lo que falte.** El chat responde solo con los documentos
cargados y cita la página. Si algo no está, lo dice.

**6. Mirar la nota de la matriz.** El sistema puntúa con los pesos que puso la
empresa y dice **dónde se cae** y **cuánto peso alcanzó a cubrir**. Los
criterios que todavía no tienen dato se puntúan a mano, con una ayuda de qué
mirar.

**7. Decidir: «Postular» o «Descartar».** El motivo es obligatorio. Sin él no
se puede revisar después, contra lo que pasó de verdad, si la decisión fue
buena.

**8. Después del cierre: «Leer el acta de evaluación».** Reconstruye los
puntajes de cada oferente, y «Leer las propuestas del acta» agrega con qué se
presentó cada uno. Ahí es donde «perdimos» se convierte en «perdimos 12,75
puntos en experiencia profesional».

### Las cuatro pantallas que se usan a diario

| Pantalla | Para qué | Cuándo |
|---|---|---|
| **Bandeja del día** | Lo que llegó y falta revisar | Cada mañana |
| **Ranking** | Cuáles mirar primero, agrupadas por tramo de monto | Al planificar la semana |
| **Matriz de decisión** | Ajustar los pesos cuando cambia la estrategia | De vez en cuando |
| **Competencia** | Con qué se gana en cada organismo | Antes de escribir una propuesta |

### Si algo falla

Ningún trabajo falla en silencio: cada error aparece en pantalla y dice qué
hacer. Para revisar el estado del sistema, un solo comando:

```
python -m backend.consola doctor --probar-api
```

Comprueba el entorno, la cuota del día y que el ticket funcione de verdad —que
no es obvio: **un ticket mal copiado hace que la API responda HTTP 200**, no un
error, así que sin esta prueba el sistema parecería andar bien y simplemente no
traería nada.

### Todas las pantallas abren con contenido

Una instalación nueva no arranca vacía. Se cargan **138 licitaciones reales**
más el trabajo ya hecho sobre ellas, y se verificó pantalla por pantalla sobre
una base creada desde cero:

| Pantalla | Qué trae |
|---|---|
| Licitaciones y bandeja | 138 licitaciones reales, 32 organismos |
| Documentos | El índice, con dónde hay archivos y dónde no |
| Análisis y chat | 2 licitaciones analizadas y **9 preguntas con su respuesta** |
| Competencia | Un acta leída, con los puntajes y el perfil de los dos oferentes |
| Ranking | Los cinco tramos poblados |
| Matriz de decisión | Los 10 criterios, con una decisión registrada |
| Equipo y caja | 5 personas con sus roles y la caja simulada |

El historial de chat se guarda **por licitación**, así que al abrir una ficha
se ve lo que ya se preguntó sobre ella.

### Qué no va al repositorio, y por qué

Los **archivos** de los anexos no se versionan: son casi 10 MB y las actas
traen el equipo completo de cada competidor con nombre y a veces RUT. Lo
derivado de ellos sí va, porque no arrastra nada de eso: el análisis, los
datos extraídos y las citas son texto.

Las **capturas de pantalla sí** están en el repositorio, en
[`capturas/`](capturas/): `presentacion/` con las 15 del recorrido y
`desarrollo/` con las 6 internas.

Y antes de versionarlo, todo pasa por el mismo filtro:

| Qué | Cómo queda |
|---|---|
| RUT de personas | Enmascarados, con y sin puntos |
| RUT de organismos del Estado | **Se conservan**: identifican a la contraparte |
| Oferentes que son personas naturales | «Oferente A», «Oferente B»… |
| Oferentes que son empresas | **Conservan su nombre**: es institucional |
| Funcionarios a cargo | Omitidos |

El seudónimo se aplica **por patrón y no por reemplazo literal**, porque el
mismo oferente aparece escrito de tres formas distintas según de dónde salió
el dato: «Gonzalo A.» en el cuadro del portal, el nombre completo en el acta y
otra variante en el resumen. Reemplazar la cadena exacta dejaba pasar las
demás — es el error que cometió la primera versión, y hay cinco pruebas que
ahora lo impiden.

---

## Estado de construcción

**Operativo:** radar, descarga automática de anexos desde el portal, documentos,
análisis con IA, comparación de ofertas y competencia, matriz de decisión
go/no-go, ranking por tramos, equipo y capacidad, chat, procesos documentados.
**250 pruebas automáticas**, incluidas las que impiden romper la arquitectura.

**Lo que falta, y por qué:**

| Pendiente | Qué lo bloquea |
|---|---|
| Plan de puesta en marcha al ganar | Hace falta saber qué se hace hoy en los primeros 10 días |
| Flujo de caja y estados de pago | Hace falta aclarar si SERVIU y Servicio de Salud son dos clientes |
| Registro de multas | Siguiente fase |
| Control de acceso por usuario | La matriz de permisos existe y está probada; falta el inicio de sesión |

**Las dos primeras no son problemas técnicos**: son decisiones de negocio que
hay que tomar antes de programarlas. Construirlas sin esa información daría un
sistema que no se usa.

El puntaje go/no-go ya **no** está en esta lista: la matriz existe, viene
cargada y se ajusta en pantalla. Lo que queda ahí es calibración, no
construcción — sentarse con Daniela a mover los pesos sobre licitaciones
reales, que es bastante más útil que preguntarle sus criterios en abstracto.


