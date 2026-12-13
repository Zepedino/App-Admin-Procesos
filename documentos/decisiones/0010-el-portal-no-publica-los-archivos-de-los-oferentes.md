# 0010 — El portal no publica los archivos de los oferentes

**Estado:** aceptada
**Reemplaza:** la sección «Lo que queda abierto» de
[0009](0009-el-cuadro-de-ofertas-si-esta-publicado.md), que afirmaba lo contrario.

## El error que corrige

La ADR 0009 decía que el cuadro de ofertas «enlaza también los anexos que subió
cada oferente, y se descargan por el mismo botón de fila, sin captcha», y que
no se implementaba por una razón de datos personales.

**Eso no era cierto, y no se había comprobado.** Se afirmó a partir de los
nombres de categoría visibles en la fila, sin abrirla.

## Lo que se verificó

Se guardó el HTML completo de la fila de un oferente en el cuadro de ofertas de
`638-21-LR26` (9.883 caracteres). Resultado:

- Las categorías —«Anexos Administrativos», «Anexos Técnicos», «Anexos
  Económico», «Garantías»— aparecen como **texto plano**. No son enlaces.
- La fila **no contiene ni un solo `<img>`**, así que tampoco hay iconos de
  descarga.
- Los únicos tres controles de la fila son: la ficha del proveedor
  (`verFicha`), su declaración jurada (`ver_declaracion`) y la página de
  garantías (`EnvioVariables`). Ninguno entrega los archivos de la propuesta.
- Los dos primeros abren datos personales del oferente (razón social, RUT), no
  su propuesta.

Conclusión: **la propuesta de cada competidor no es pública.** Lo público es lo
que el comprador cuenta de ella en el acta de evaluación.

## La decisión

La comparación profunda entre oferentes se construye **desde el acta**, no
desde archivos que no existen:

1. `extraer_evaluacion` saca criterios, pesos y el puntaje de cada uno.
2. `extraer_perfiles` (nuevo) saca con qué se presentó cada uno: experiencia
   acreditada, composición del equipo, metodología, fortalezas y debilidades
   según el acta, y qué define la adjudicación en ese organismo.
3. `filtro.comparar` hace la aritmética: dónde se abrió la distancia, cuánto
   más barato era el que perdió, y si bajar el precio habría alcanzado.

El punto 3 es aritmética pura, sin BD ni red, y está en `filtro.py` con trece
pruebas. No lo decide el modelo: el modelo entrega los puntajes del acta y la
cuenta la hacemos nosotros, para que se pueda comprobar con una calculadora.

## Lo que no se guarda

El acta **sí nombra al equipo completo** de cada competidor, con título y a
veces RUT. Del equipo se guardan **cuántos y de qué especialidad**, nunca
quiénes:

- El prompt pide explícitamente no nombrar personas.
- Un prompt es una petición, no una garantía: `_perfil_limpio` es una **lista
  blanca** que deja pasar solo los campos previstos y recorta RUT de cualquier
  texto antes de guardar. Tres pruebas lo fijan, una simulando un modelo que
  devuelve nombre y RUT del equipo.

El nombre del oferente sí se guarda: sin él no se sabe contra quién se compite.

## La lección

Es la segunda vez que una afirmación sobre el portal resulta falsa por no mirar
lo suficiente (la primera fue el supuesto captcha de la ADR 0008). La regla que
queda: **una afirmación sobre lo que el portal publica o no publica se escribe
solo después de guardar el HTML y leerlo**, nunca desde lo que se ve en una
captura.
