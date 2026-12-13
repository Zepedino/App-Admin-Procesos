"""Matriz de decisión go/no-go (RF-3.4).

Lógica pura: entran los datos de una licitación y una matriz de criterios con
sus pesos, sale una nota explicada. Sin base de datos, sin red. Es la pieza
que más se va a ajustar cuando Daniela vea las primeras notas, así que está
aislada a propósito.

DOS REGLAS QUE NO SON NEGOCIABLES, y que explican casi todo el diseño:

1. **El score sugiere; la persona decide** (PRD RF-3.4). La nota nunca
   descarta sola una licitación: ordena y explica. La decisión y su motivo se
   registran aparte.

2. **Un criterio sin dato no vale cero.** Un cero es una afirmación —"esto
   está mal"— y haría que una licitación perfecta de la que todavía no
   sabemos el monto apareciera como mala. Los criterios sin dato se apartan y
   la nota declara qué porcentaje del peso alcanzó a cubrir. Una nota de 82
   que cubre el 40 % de los pesos no es una nota de 82.

Varios criterios del PRD dependen de módulos que aún no existen (capacidad en
M4, margen en M8, caja en M6). Esos se declaran manuales: el sistema pide la
nota en vez de inventarla, y cuando el módulo exista se cambia la fuente sin
tocar esta lógica.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: Nota máxima. 0..100 porque es lo que la gente lee sin traducir.
TOPE = 100.0


@dataclass(frozen=True, slots=True)
class Criterio:
    """Un criterio de la matriz, con su peso y cómo se puntúa."""

    codigo: str
    nombre: str
    peso: float
    regla: str = ""          # "" = lo pone una persona
    parametros: dict[str, Any] = field(default_factory=dict)
    invertido: bool = False  # True: menos es mejor (competencia, reclamos)

    @property
    def automatico(self) -> bool:
        return bool(self.regla)


@dataclass(frozen=True, slots=True)
class Nota:
    """La nota de un criterio, con por qué salió eso."""

    codigo: str
    nombre: str
    peso: float
    nota: float | None
    origen: str          # "automatica" | "manual" | "sin_dato"
    explicacion: str = ""

    @property
    def puntuado(self) -> bool:
        return self.nota is not None

    @property
    def aporte(self) -> float:
        """Cuántos puntos de la nota final pone este criterio."""
        return 0.0 if self.nota is None else round(self.nota * self.peso / 100, 2)


@dataclass(frozen=True, slots=True)
class Resultado:
    notas: tuple[Nota, ...]
    nota_final: float | None
    cobertura: float          # % del peso total que sí se pudo puntuar
    recomendacion: str        # "conviene" | "mirar" | "no_conviene" | "sin_datos"

    @property
    def sin_dato(self) -> tuple[Nota, ...]:
        return tuple(n for n in self.notas if not n.puntuado)

    @property
    def fuertes(self) -> tuple[Nota, ...]:
        """Lo que más empuja hacia arriba: peso alto y nota alta."""
        return tuple(
            sorted(
                (n for n in self.notas if n.puntuado and n.nota >= 60),
                key=lambda n: -n.aporte,
            )
        )

    @property
    def debiles(self) -> tuple[Nota, ...]:
        """Dónde se cae. Ordenado por cuánto peso se está perdiendo ahí."""
        return tuple(
            sorted(
                (n for n in self.notas if n.puntuado and n.nota < 60),
                key=lambda n: -(n.peso * (TOPE - n.nota) / 100),
            )
        )


# --- Reglas automáticas -----------------------------------------------------
#
# Cada regla recibe los datos de la licitación y los parámetros del criterio, y
# devuelve (nota, explicación) o (None, por qué no se pudo). Devolver None es
# una respuesta válida y frecuente: es lo que evita inventar.


def _rampa(valor: float, malo: float, bueno: float) -> float:
    """Nota lineal entre dos puntos. Funciona igual si bueno < malo."""
    if bueno == malo:
        return TOPE if valor >= bueno else 0.0
    bruto = (valor - malo) / (bueno - malo)
    return round(max(0.0, min(1.0, bruto)) * TOPE, 1)


def _regla_monto(datos: dict, p: dict) -> tuple[float | None, str]:
    monto = datos.get("monto")
    if not monto:
        return None, "La licitación todavía no tiene monto. La API no lo trae en 7 de cada 10; suele estar en las bases."
    minimo = float(p.get("minimo") or 0)
    ideal = float(p.get("ideal") or 1)
    nota = _rampa(float(monto), minimo, ideal)
    return nota, f"${monto:,.0f} contra un mínimo de ${minimo:,.0f} y un ideal de ${ideal:,.0f}".replace(",", ".")


def _regla_dias_para_preparar(datos: dict, p: dict) -> tuple[float | None, str]:
    dias = datos.get("dias_para_cierre")
    if dias is None:
        return None, "No se conoce la fecha de cierre."
    if dias < 0:
        return 0.0, "Ya cerró."
    justo = float(p.get("justo") or 5)
    comodo = float(p.get("comodo") or 20)
    return _rampa(float(dias), justo, comodo), (
        f"Quedan {dias} días para presentar. Por debajo de {justo:.0f} va justo; "
        f"desde {comodo:.0f} se prepara con calma."
    )


def _regla_plazo_ejecucion(datos: dict, p: dict) -> tuple[float | None, str]:
    dias = datos.get("plazo_ejecucion_dias")
    if not dias:
        return None, "El plazo de ejecución no está extraído. Suele venir en las bases."
    corto = float(p.get("corto") or 180)
    ideal = float(p.get("ideal") or 720)
    return _rampa(float(dias), corto, ideal), (
        f"{dias:.0f} días de contrato. Un contrato largo da continuidad de carga."
    )


def _regla_reclamos_pago(datos: dict, p: dict) -> tuple[float | None, str]:
    n = datos.get("reclamos_pago_12m")
    if n is None:
        return None, "No se ha leído la ficha pública del portal, que es donde sale este dato."
    tolera = float(p.get("tolera") or 5)
    nota = _rampa(float(n), tolera, 0)
    cuantos = "ningún reclamo" if n == 0 else f"{n} reclamos"
    return nota, f"El organismo tiene {cuantos} por incumplir el plazo de pago en 12 meses."


def _regla_competencia(datos: dict, p: dict) -> tuple[float | None, str]:
    n = datos.get("oferentes_tipicos")
    if n is None:
        return None, "Todavía no hay cuadros de ofertas leídos de este organismo."
    muchos = float(p.get("muchos") or 8)
    return _rampa(float(n), muchos, 1), (
        f"En este organismo se presentan {n:.1f} oferentes en promedio."
    )


def _regla_encaje(datos: dict, p: dict) -> tuple[float | None, str]:
    puntaje = datos.get("puntaje_radar")
    if puntaje is None:
        return None, "El radar no puntuó esta licitación."
    palabras = datos.get("palabras_radar") or []
    detalle = ", ".join(palabras[:4]) if palabras else "sin palabras del perfil"
    return round(float(puntaje) * TOPE, 1), f"Encaje con el perfil: {detalle}."


def _regla_capacidad(datos: dict, p: dict) -> tuple[float | None, str]:
    libres = datos.get("personas_libres")
    if libres is None:
        return None, (
            "No hay equipo cargado. Añade a la gente en Equipo y este criterio "
            "se puntúa solo."
        )
    necesita = float(p.get("necesita") or datos.get("personas_necesarias") or 1)
    activos = datos.get("personas_activas")
    if libres <= 0:
        return 0.0, f"Nadie libre de {activos} personas activas."

    # Por debajo de lo que pide, no alcanza: 0 a 50. Con lo justo ya se puede
    # tomar pero sin colchón: 70. Con el doble o más: 100. El escalón en 70
    # es a propósito — "se puede" y "no se puede" no son un continuo.
    if libres < necesita:
        nota = round(_rampa(float(libres), 0, necesita) * 0.5, 1)
    else:
        nota = round(70 + _rampa(float(libres), necesita, necesita * 2) * 0.3, 1)

    gente = "persona libre" if libres == 1 else "personas libres"
    return nota, (
        f"{libres} {gente} de {activos} activas; esta licitación pide "
        f"{necesita:.0f}."
    )


def _regla_caja(datos: dict, p: dict) -> tuple[float | None, str]:
    """Cuánto hay que financiar antes de cobrar el primer estado de pago."""
    caja = datos.get("caja_disponible")
    if not caja:
        return None, (
            "No hay caja disponible configurada. Ponla en Equipo para que este "
            "criterio se puntúe solo."
        )
    monto = datos.get("monto")
    if not monto:
        return None, "Sin monto no se puede comparar contra la caja."
    meses = float(p.get("meses_sin_cobrar") or 2)
    plazo = float(datos.get("plazo_ejecucion_dias") or 365)
    # Lo que hay que poner de bolsillo antes del primer pago.
    adelanto = float(monto) * (meses * 30) / max(plazo, 30)
    holgura = float(caja) / adelanto if adelanto else 0
    nota = _rampa(holgura, 0.5, 2.0)
    return nota, (
        f"Hay que financiar unos ${adelanto:,.0f} antes de cobrar "
        f"({meses:.0f} meses) y la caja es ${caja:,.0f}."
    ).replace(",", ".")


#: Reglas disponibles. Añadir una es añadir una función y una línea aquí.
REGLAS = {
    "monto": _regla_monto,
    "dias_para_preparar": _regla_dias_para_preparar,
    "plazo_ejecucion": _regla_plazo_ejecucion,
    "reclamos_pago": _regla_reclamos_pago,
    "competencia": _regla_competencia,
    "encaje_tecnico": _regla_encaje,
    "capacidad": _regla_capacidad,
    "caja": _regla_caja,
}


def evaluar(
    criterios: list[Criterio],
    datos: dict,
    manuales: dict[str, float] | None = None,
    *,
    umbral_conviene: float = 70.0,
    umbral_descarta: float = 40.0,
) -> Resultado:
    """Aplica la matriz a una licitación. No decide: puntúa y explica."""
    manuales = manuales or {}
    notas: list[Nota] = []

    for c in criterios:
        if c.codigo in manuales and manuales[c.codigo] is not None:
            notas.append(
                Nota(
                    codigo=c.codigo,
                    nombre=c.nombre,
                    peso=c.peso,
                    nota=max(0.0, min(TOPE, float(manuales[c.codigo]))),
                    origen="manual",
                    explicacion="Lo puso una persona.",
                )
            )
            continue

        if not c.automatico:
            notas.append(
                Nota(
                    codigo=c.codigo,
                    nombre=c.nombre,
                    peso=c.peso,
                    nota=None,
                    origen="sin_dato",
                    explicacion="Este criterio lo pone una persona y todavía no está puntuado.",
                )
            )
            continue

        regla = REGLAS.get(c.regla)
        if regla is None:
            notas.append(
                Nota(
                    codigo=c.codigo,
                    nombre=c.nombre,
                    peso=c.peso,
                    nota=None,
                    origen="sin_dato",
                    explicacion=f"La regla «{c.regla}» no existe. Revisa la matriz.",
                )
            )
            continue

        valor, por_que = regla(datos, c.parametros or {})
        notas.append(
            Nota(
                codigo=c.codigo,
                nombre=c.nombre,
                peso=c.peso,
                nota=valor,
                origen="automatica" if valor is not None else "sin_dato",
                explicacion=por_que,
            )
        )

    peso_total = sum(c.peso for c in criterios) or 1.0
    peso_cubierto = sum(n.peso for n in notas if n.puntuado)
    cobertura = round(peso_cubierto / peso_total * 100, 1)

    if peso_cubierto == 0:
        return Resultado(tuple(notas), None, 0.0, "sin_datos")

    # La nota se normaliza sobre el peso que SÍ se pudo puntuar. Si no, un
    # criterio sin dato se comportaria como un cero encubierto.
    final = round(
        sum(n.nota * n.peso for n in notas if n.puntuado) / peso_cubierto, 1
    )

    if final >= umbral_conviene:
        reco = "conviene"
    elif final < umbral_descarta:
        reco = "no_conviene"
    else:
        reco = "mirar"
    return Resultado(tuple(notas), final, cobertura, reco)


def pesos_cuadran(criterios: list[Criterio]) -> tuple[bool, float]:
    """¿Los pesos suman 100? Se avisa, no se corrige solo.

    Normalizar por detrás haria que editar un peso cambiara en silencio todos
    los demas, y nadie entenderia por que se movio la nota.
    """
    total = round(sum(c.peso for c in criterios), 2)
    return abs(total - 100.0) < 0.01, total


# --- Leer números de lo que el modelo extrajo -------------------------------
#
# Los datos extraídos se guardan como texto, tal como aparecen en el documento
# ("$452.173.913.-", "1.140 DÍAS"). Para puntuar hay que convertirlos, y en
# Chile el punto es separador de miles y la coma es el decimal — al revés que
# en el formato que asume `float()`.


def numero_chileno(texto: str) -> float | None:
    """Saca el primer número de un texto en formato chileno.

    Devuelve None si no hay ninguno, en vez de cero: un cero aquí haría que
    "monto por confirmar" puntuara como "monto de cero pesos".
    """
    if not texto:
        return None
    import re as _re

    m = _re.search(r"\d[\d.]*(?:,\d+)?", str(texto))
    if not m:
        return None
    crudo = m.group(0).replace(".", "").replace(",", ".")
    try:
        return float(crudo)
    except ValueError:
        return None


#: Unidades que NO son pesos. Un monto en UF leído como pesos daría una cifra
#: mil veces menor y una nota absurda, sin que nada lo delate.
_NO_SON_PESOS = ("uf", "unidad", "utm", "usd", "dólar", "dolar", "euro")


def esta_en_pesos(texto: str) -> bool:
    bajo = (texto or "").lower()
    return not any(u in bajo for u in _NO_SON_PESOS)


# ---------------------------------------------------------------------------
# Comparacion profunda entre oferentes
#
# El puntaje total dice quien gano. Esto dice DONDE se gano y si habia forma
# de darlo vuelta. Es aritmetica, no criterio: va aqui, sin BD y sin red, para
# que se pueda probar con numeros a mano.
# ---------------------------------------------------------------------------

#: Un criterio cuenta como de precio si su nombre lo dice. Se usa para
#: responder "¿habria alcanzado con ofertar mas barato?", que es la pregunta
#: que todos hacen despues de perder.
_PALABRAS_PRECIO = ("precio", "economic", "oferta economica", "monto")


def es_criterio_de_precio(nombre: str) -> bool:
    n = (nombre or "").casefold()
    return any(p in n for p in _PALABRAS_PRECIO)


@dataclass(slots=True)
class FilaCriterio:
    """Un criterio, con lo que saco cada oferente y donde se abrio la brecha."""

    codigo: str
    nombre: str
    ponderacion: float | None
    puntajes: dict[str, float]  # nombre del oferente -> puntaje
    mejor: str = ""
    brecha: float = 0.0  # ganador menos el mejor de los perdedores
    de_precio: bool = False

    @property
    def decisivo(self) -> bool:
        """Se perdio aqui mas que en ningun otro lado."""
        return self.brecha > 0


@dataclass(slots=True)
class Comparacion:
    """La comparacion completa: quien gano, donde, y si se podia dar vuelta."""

    ganador: str = ""
    rival: str = ""  # el mejor de los que perdieron
    brecha_total: float = 0.0
    filas: list[FilaCriterio] = field(default_factory=list)
    diferencia_monto: int | None = None  # ganador menos rival, en pesos
    rival_mas_barato: bool = False
    puntos_de_precio_en_juego: float | None = None
    el_precio_no_alcanzaba: bool = False
    veredicto: str = ""

    @property
    def donde_se_decidio(self) -> list[FilaCriterio]:
        """Los criterios que explican la brecha, de mayor a menor."""
        return sorted(
            (f for f in self.filas if f.decisivo),
            key=lambda f: f.brecha,
            reverse=True,
        )


def _puntaje(valor) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return float(valor)


def comparar(criterios: list[dict], ofertas: list[dict]) -> Comparacion:
    """Compara oferentes criterio por criterio.

    `ofertas` trae dicts con nombre, adjudicado, puntaje_total, monto_ofertado
    y puntajes (codigo de criterio -> puntaje).

    Con menos de dos oferentes no hay comparacion que hacer: se devuelve vacio
    en vez de inventar un rival. Una licitacion con un solo oferente dice algo
    (nadie mas se presento), pero no se compara contra nadie.
    """
    c = Comparacion()
    if len(ofertas) < 2:
        return c

    ganador = next((o for o in ofertas if o.get("adjudicado")), None)
    if ganador is None:
        ganador = max(ofertas, key=lambda o: _puntaje(o.get("puntaje_total")) or -1.0)
    perdedores = [o for o in ofertas if o is not ganador]
    rival = max(perdedores, key=lambda o: _puntaje(o.get("puntaje_total")) or -1.0)

    c.ganador = str(ganador.get("nombre") or "(sin nombre)")
    c.rival = str(rival.get("nombre") or "(sin nombre)")

    pg, pr = _puntaje(ganador.get("puntaje_total")), _puntaje(rival.get("puntaje_total"))
    if pg is not None and pr is not None:
        c.brecha_total = round(pg - pr, 2)

    mg, mr = ganador.get("monto_ofertado"), rival.get("monto_ofertado")
    if isinstance(mg, int) and isinstance(mr, int):
        c.diferencia_monto = mg - mr
        c.rival_mas_barato = mr < mg

    for cr in criterios or []:
        codigo = str(cr.get("codigo") or "").strip()
        if not codigo:
            continue
        nombre = str(cr.get("nombre") or codigo)
        puntajes: dict[str, float] = {}
        for o in ofertas:
            v = _puntaje((o.get("puntajes") or {}).get(codigo))
            if v is not None:
                puntajes[str(o.get("nombre") or "?")] = v
        if not puntajes:
            continue

        fila = FilaCriterio(
            codigo=codigo,
            nombre=nombre,
            ponderacion=_puntaje(cr.get("ponderacion")),
            puntajes=puntajes,
            de_precio=es_criterio_de_precio(nombre),
        )
        fila.mejor = max(puntajes, key=lambda k: puntajes[k])
        if c.ganador in puntajes and c.rival in puntajes:
            fila.brecha = round(puntajes[c.ganador] - puntajes[c.rival], 2)
        c.filas.append(fila)

    # ¿Habria alcanzado con ofertar mas barato? Solo si los puntos que quedan
    # por ganar en los criterios de precio cubren la brecha. Casi nunca ocurre,
    # y es la respuesta que cambia la estrategia: se invierte en la propuesta
    # tecnica, no en bajar el precio.
    en_juego = 0.0
    hay_precio = False
    for f in c.filas:
        if not f.de_precio or c.rival not in f.puntajes:
            continue
        hay_precio = True
        techo = f.ponderacion if f.ponderacion is not None else max(f.puntajes.values())
        en_juego += max(0.0, techo - f.puntajes[c.rival])
    if hay_precio:
        c.puntos_de_precio_en_juego = round(en_juego, 2)
        c.el_precio_no_alcanzaba = c.brecha_total > en_juego

    c.veredicto = _veredicto(c)
    return c


def _veredicto(c: Comparacion) -> str:
    if not c.filas:
        return "No hay puntajes por criterio: solo se puede comparar el total."
    donde = c.donde_se_decidio
    if not donde:
        return f"{c.ganador} y {c.rival} empataron criterio por criterio."

    partes = [
        (
            f"{c.ganador} gano por {c.brecha_total:.2f} puntos. "
            f"Donde mas distancia saco: {donde[0].nombre} "
            f"({donde[0].brecha:+.2f})."
        )
    ]
    if c.rival_mas_barato and c.diferencia_monto:
        partes.append(
            f"{c.rival} ofertaba ${abs(c.diferencia_monto):,.0f} menos y perdio igual."
            .replace(",", ".")
        )
    if c.el_precio_no_alcanzaba and c.puntos_de_precio_en_juego is not None:
        partes.append(
            f"Bajar el precio no habria bastado: quedaban "
            f"{c.puntos_de_precio_en_juego:.2f} puntos por ganar ahi y la "
            f"brecha era de {c.brecha_total:.2f}."
        )
    return " ".join(partes)
