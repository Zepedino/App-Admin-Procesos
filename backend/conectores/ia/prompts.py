"""Instrucciones que se le dan al modelo.

Viven aparte del adaptador porque son lo que mas se va a ajustar, y porque
cambiarlas cambia los resultados: cada una lleva version, y esa version se
guarda junto al analisis para poder saber con que instrucciones se obtuvo un
dato que luego resulto estar mal (RF-3.6).

LA REGLA QUE ATRAVIESA TODAS: ningun dato sin su origen. El PRD lo exige
—"ningun monto o fecha generado por el modelo se muestra sin el dato original
al lado"— y aqui se traduce en que cada campo extraido debe traer el documento,
la pagina y el fragmento literal. Un monto sin fuente no se puede verificar, y
un monto equivocado que llega a una oferta se paga.
"""

from __future__ import annotations

VERSION_RESUMEN = "resumen/1.0"
VERSION_DATOS = "datos_clave/1.1"
VERSION_DOCUMENTOS = "documentos_exigidos/1.0"
VERSION_CHAT = "chat/1.0"
VERSION_EVALUACION = "evaluacion_comparativa/1.0"


#: Preambulo comun. Se repite en cada tarea a proposito: el modelo atiende
#: mejor a lo que esta cerca de la instruccion concreta.
_REGLAS = """Eres un asistente que lee bases de licitaciones públicas chilenas
para una consultora de inspección técnica de obra (ITO).

REGLAS QUE NO PUEDES ROMPER:
1. Solo puedes afirmar lo que está escrito en el texto que se te entrega.
2. Cada dato que extraigas debe incluir el documento, la página y el fragmento
   literal donde aparece:
   - "documento": el nombre del archivo. El texto trae cada documento
     precedido de "===== nombre del archivo =====". Copia ese nombre exacto.
   - "pagina": el número del marcador "--- pagina N ---" más cercano por encima.
   - "fragmento": la frase literal, copiada tal cual.
3. Si un dato no está en el texto, devuelve null. NO lo deduzcas, NO lo
   estimes, NO lo completes con lo que suele ser habitual.
4. No conviertas ni calcules montos. Copia la cifra tal como aparece.
5. Responde únicamente con el JSON pedido, sin texto alrededor."""


PROMPT_DATOS_CLAVE = """{reglas}

TAREA: extrae los datos clave de estas bases. Son los que la API de Mercado
Público no entrega y que hoy hay que buscar a mano.

Devuelve este JSON exacto:
{{
  "monto": {{"valor": "cifra tal como aparece, o null",
             "moneda": "CLP|UF|USD|null",
             "naturaleza": "presupuesto_disponible|precio_referencial|null",
             "documento": "nombre del archivo", "pagina": N o null,
             "fragmento": "la frase literal donde aparece, o null"}},
  "visita_terreno": {{"hay": true|false|null,
                      "obligatoria": true|false|null,
                      "fecha": "texto tal cual, o null",
                      "lugar": "texto, o null",
                      "documento": "nombre del archivo", "pagina": N o null,
                      "fragmento": "frase literal o null"}},
  "garantias": [
    {{"tipo": "seriedad_oferta|fiel_cumplimiento|otra",
      "monto": "texto tal cual (puede ser % o cifra)",
      "vigencia": "texto o null",
      "documento": "nombre del archivo", "pagina": N, "fragmento": "frase literal"}}
  ],
  "plazo_ejecucion": {{"valor": "texto o null", "documento": "nombre", "pagina": N o null,
                       "fragmento": "frase literal o null"}},
  "forma_pago": {{"descripcion": "texto o null", "documento": "nombre", "pagina": N o null,
                  "fragmento": "frase literal o null"}},
  "experiencia_minima": {{"descripcion": "texto o null", "documento": "nombre", "pagina": N o null,
                          "fragmento": "frase literal o null"}},
  "criterios_evaluacion": [
    {{"nombre": "texto", "ponderacion": "texto tal cual", "documento": "nombre", "pagina": N}}
  ]
}}

DOCUMENTO: {referencia}

TEXTO:
{texto}"""


PROMPT_RESUMEN = """{reglas}

TAREA: resume estas bases para alguien que debe decidir en dos minutos si vale
la pena postular. Sé concreto: cifras, plazos y condiciones, no generalidades.

Devuelve este JSON:
{{
  "objeto": "qué se licita, en una o dos frases",
  "resumen": "5 a 8 frases con lo que de verdad importa para decidir",
  "puntos_atencion": ["cosas que podrían hacer inviable o arriesgada la postulación"],
  "a_favor": ["razones por las que podría convenir"]
}}

DOCUMENTO: {referencia}

TEXTO:
{texto}"""


PROMPT_DOCUMENTOS = """{reglas}

TAREA: lista TODOS los documentos que el oferente debe presentar. Es la lista
con la que se arma la carpeta de la oferta, así que si falta uno, se pierde la
licitación por un papel.

Devuelve este JSON:
{{
  "documentos": [
    {{"nombre": "cómo lo llaman las bases",
      "categoria": "administrativo|tecnico|economico",
      "obligatorio": true|false,
      "formato": "texto o null (firmado, notarial, original...)",
      "firma_electronica_avanzada": true|false|null,
      "documento": "nombre del archivo", "pagina": N,
      "fragmento": "frase literal donde se exige"}}
  ]
}}

DOCUMENTO: {referencia}

TEXTO:
{texto}"""


PROMPT_CHAT = """Eres un asistente que responde preguntas sobre una licitación
pública chilena, usando ÚNICAMENTE los documentos que se te entregan abajo.

REGLAS QUE NO PUEDES ROMPER:
1. Responde solo con lo que está en los documentos.
2. Cita SIEMPRE el documento y la página: «(02 Bases Administrativas.pdf, p. 4)».
   El texto trae marcadores "--- pagina N ---" y cada documento empieza con
   "===== nombre del archivo =====".
3. Si la respuesta no está en los documentos, dilo claramente: "No encuentro
   eso en los documentos cargados". NO la deduzcas ni la completes con lo que
   suele ser habitual en otras licitaciones.
4. Si el dato aparece pero es ambiguo o parcial, dilo en vez de elegir una
   interpretación.
5. Responde en español, breve y directo.

LICITACIÓN: {referencia}

DOCUMENTOS:
{contexto}

PREGUNTA: {pregunta}

RESPUESTA:"""


_TAREAS: dict[str, tuple[str, str]] = {
    "datos_clave": (PROMPT_DATOS_CLAVE, VERSION_DATOS),
    "resumen": (PROMPT_RESUMEN, VERSION_RESUMEN),
    "documentos_exigidos": (PROMPT_DOCUMENTOS, VERSION_DOCUMENTOS),
    # "evaluacion" se registra al final: su plantilla se define abajo.
}


def construir_prompt(tarea: str, texto: str, referencia: str = "") -> str:
    plantilla, _ = _TAREAS.get(tarea, (PROMPT_DATOS_CLAVE, VERSION_DATOS))
    return plantilla.format(
        reglas=_REGLAS, texto=texto, referencia=referencia or "sin nombre"
    )


def version_de(tarea: str) -> str:
    return _TAREAS.get(tarea, (None, VERSION_DATOS))[1]


def tareas_disponibles() -> list[str]:
    return sorted(_TAREAS)


PROMPT_EVALUACION = """{reglas}

TAREA: reconstruye COMO SE EVALUO esta licitacion y COMO QUEDO CADA OFERENTE.

Esto no es el resumen de la licitacion. Lo que interesa es la comparacion:
que criterios se usaron, cuanto pesaba cada uno, y que puntaje saco cada
oferente en cada criterio. Es lo que explica por que gano quien gano.

Busca sobre todo en el acta de evaluacion y en el acta de adjudicacion.

Devuelve EXACTAMENTE este JSON:

{{
  "criterios": [
    {{"codigo": "A", "nombre": "Metodologia y plan de trabajo",
      "ponderacion": 20.0, "fuente": {{"documento": "...", "pagina": 2,
      "fragmento": "..."}}}}
  ],
  "oferentes": [
    {{"nombre": "...",
      "adjudicado": true,
      "monto_ofertado": "452173913",
      "plazo_ofertado": "1140 dias corridos",
      "puntaje_total": 85.2,
      "puntajes": {{"A": 15.0, "B": 26.25}},
      "fuente": {{"documento": "...", "pagina": 9, "fragmento": "..."}}}}
  ],
  "formula_precio": "...o null si no se describe",
  "observaciones": "...o null"
}}

PRECISIONES:
- "ponderacion" en porcentaje, como numero. Si la tabla dice 20%, pon 20.0.
- "puntajes" usa como clave el MISMO "codigo" de la lista de criterios.
- Si un oferente no tiene puntaje en un criterio, omite esa clave. No pongas 0.
- "monto_ofertado": solo digitos, sin puntos ni simbolo de peso.
- NO incluyas el RUT de ningun oferente, ni siquiera si aparece en el acta.
- Si no hay acta de evaluacion entre los documentos, devuelve listas vacias y
  explica en "observaciones" que falta ese documento.

TEXTO:
{texto}
"""


_TAREAS["evaluacion"] = (PROMPT_EVALUACION, VERSION_EVALUACION)
