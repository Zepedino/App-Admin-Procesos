# Procedimiento — M2 Documentos de la licitacion

**Version:** 1.0 · **Responsable:** Encargado de licitaciones · **Ultima revision:** 2026-12-05

Documento exigido por RF-0.1: cada flujo del sistema tiene un procedimiento
escrito, versionado y accesible desde la pantalla correspondiente.

## Objetivo

Que las bases y anexos de una licitacion que interesa esten dentro del sistema,
con su texto leido, para poder analizarlos y para que nadie trabaje sobre una
version vieja sin darse cuenta.

## Como entran los archivos hoy

1. En la ficha de la licitacion, pulsar **Documentos**.
2. Pulsar **Abrir en Mercado Publico**: se abre la ficha publica en el navegador.
3. Pulsar **Ver adjuntos**, marcar los archivos y descargarlos.
4. Arrastrarlos a la zona de carga. Se pueden soltar todos de una vez.

El sistema clasifica cada archivo por su nombre (bases administrativas,
tecnicas, formulario, anexo...), calcula su huella SHA-256 y le extrae el texto.

> **Por que no se descargan solos.** El portal exige un navegador que ejecute
> JavaScript para llegar a la lista de anexos. Un programa que pide la pagina
> directamente recibe una respuesta vacia. Hacerlo con un navegador automatico
> es tecnicamente posible y esta pendiente de decidir si los terminos de uso del
> portal lo permiten. Cuando se decida, los archivos entraran por el mismo
> camino que ahora y no cambia nada de lo demas.

## Que mirar despues de cargar

| En la pantalla | Que significa | Que hacer |
|---|---|---|
| **Con texto leido** | Se pudo leer el PDF | Nada, esta listo para analizar |
| **Escaneado** | El PDF es una imagen | Hace falta OCR, todavia no conectado |
| **vN · cambio** | El archivo cambio de contenido | **Revisar si hay adenda**: puede haber cambiado el monto o la fecha de cierre |
| **error** | No se pudo leer | Descargar de nuevo; si persiste, el archivo puede estar corrupto |

## La deteccion de adendas (RF-2.4)

Si se vuelve a subir un archivo con el mismo nombre:

- **Contenido identico** → no se duplica, no pasa nada.
- **Contenido distinto** → se guarda como version nueva, se marca en rojo y se
  emite un aviso. Casi siempre significa que el organismo publico una adenda.

Por eso conviene volver a descargar los anexos cuando se acerca el cierre, en
vez de dar por hecho que siguen igual.

## Limites

| Que | Cuanto | Por que |
|---|---|---|
| Tamano por archivo | 50 MB | El portal no deja descargar mas de 20 MB de una vez |
| Extensiones | PDF, Word, Excel, planos, ZIP, imagenes | Lista blanca: evita que entre un ejecutable |
| Texto | Solo PDF, TXT y CSV | De Word y Excel todavia no se extrae |

## Que hacer si falla

| Sintoma | Causa probable | Accion |
|---|---|---|
| "la extension no esta permitida" | Archivo fuera de la lista blanca | Comprimirlo en ZIP |
| Todo sale "escaneado" | Las bases son fotos del documento | Pendiente conectar OCR |
| "la licitacion no esta en el sistema" | Los anexos llegaron antes | No es un problema: se enlazan solos cuando entre |

## Bitacora de cambios

| Version | Fecha | Cambio |
|---|---|---|
| 1.0 | 2026-12-05 | Version inicial: carga manual, versionado por hash, extraccion de texto |
