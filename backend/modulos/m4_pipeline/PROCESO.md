# Procedimiento — M4 Equipo y capacidad

**Version:** 1.0 · **Responsable:** Encargado de licitaciones · **Ultima revision:** 2026-12-12

## Objetivo

Saber **si hay con quien** tomar una licitacion antes de postular. En este
rubro una licitacion suele necesitar una persona, asi que la capacidad no es
un calculo fino de horas: es cuanta gente activa esta libre.

De aqui sale el criterio de capacidad de la matriz de decision (M3). Antes de
que existiera esta pantalla, ese criterio se puntuaba a mano teniendo el dato,
que es justo lo que no hay que hacer.

## Antes de empezar

Nada. La pantalla funciona desde el primer arranque, con la lista vacia.

Mientras no haya nadie cargado, la matriz dice **«sin dato»** en el criterio de
capacidad en vez de puntuar cero. Eso es correcto: no es lo mismo no tener
gente que no haberlo dicho.

## Flujo

| Paso | Donde | Que pasa |
|---|---|---|
| Cargar el equipo | `/pipeline/` → **Anadir** | Nombre y rol, nada mas |
| Marcar quien esta ocupado | boton **Asignar** | Sigue activo, pero no libre |
| Dar de baja a alguien | boton **Dar de baja** | Deja de contar como activo |
| Poner la caja | tarjeta **Caja disponible** | Para simular el criterio de caja |

Cada cambio queda en la auditoria: quien, cuando y que valor habia antes.

## Que datos se guardan, y cuales NO

Solo **nombre, rol y estado**. No se guarda RUT, sueldo, direccion ni telefono.

Dos razones, y las dos importan:

1. Los **costos de personal son de Gerencia** (PRD seccion 3). Si no estan en
   esta tabla, no hay que proteger el acceso a esta pantalla.
2. Es la **unica tabla del sistema con personas de la propia empresa**.
   Manteniendola pobre, no importa si alguien la exporta a Excel o la deja
   abierta en una demo.

**Nada de esta tabla se envia nunca a la IA.** La regla dura n.º 1 del PRD
prohibe mandar al modelo datos de trabajadores, y aqui no hay ninguna ruta que
lo permita: la capacidad viaja al resto del sistema como tres numeros (total,
activos, libres), nunca como nombres.

## La caja

Es un numero que se pone a mano, a proposito. El flujo de caja de verdad es
M6, que no esta construido; mientras tanto esto permite **simular** la
decision: cuanto hay que financiar antes de cobrar el primer estado de pago.

**Cero significa «sin configurar»**, no «no hay plata»: el criterio dira «sin
dato» en vez de puntuar cero.

Cuando M6 exista con los estados de pago reales, este valor se calcula solo y
la matriz no cambia de forma.

## Limitaciones conocidas

- La capacidad mira **totales, no fechas**. Cuenta quien esta libre hoy, no
  quien lo estara cuando empiece el contrato. Para eso hace falta el
  calendario de carga, que es el resto de M4 y no esta construido.
- «Una licitacion pide una persona» es un supuesto del rubro, configurable en
  el criterio de la matriz. **Verificarlo con Daniela.**
