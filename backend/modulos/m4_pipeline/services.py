"""Capacidad del equipo. La parte de M4 que ya se puede construir."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.modulos.m4_pipeline.models import CajaDisponible, Trabajador
from backend.nucleo.auditoria import registrar
from backend.nucleo.logging import obtener_logger

log = obtener_logger(__name__)

#: Cuanta gente pide una licitacion tipica del rubro. Editable cuando M4
#: tenga el calendario de verdad y pueda mirar fechas en vez de totales.
PERSONAS_POR_LICITACION = 1


@dataclass(frozen=True, slots=True)
class Capacidad:
    total: int
    activos: int
    libres: int

    @property
    def alcanza(self) -> bool:
        return self.libres >= PERSONAS_POR_LICITACION


def listar_trabajadores(s: Session) -> list[Trabajador]:
    return list(
        s.execute(
            select(Trabajador).order_by(
                Trabajador.activo.desc(), Trabajador.nombre
            )
        ).scalars()
    )


def capacidad(s: Session) -> Capacidad:
    gente = listar_trabajadores(s)
    return Capacidad(
        total=len(gente),
        activos=sum(1 for t in gente if t.activo),
        libres=sum(1 for t in gente if t.libre),
    )


def agregar_trabajador(s: Session, nombre: str, rol: str = "") -> Trabajador:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError("Hay que poner un nombre.")
    t = Trabajador(nombre=nombre[:160], rol=(rol or "").strip()[:80])
    s.add(t)
    s.flush()
    registrar(
        s,
        accion="agregar_trabajador",
        entidad="trabajador",
        entidad_id=str(t.id),
        campo="nombre",
        valor_nuevo=t.nombre,
        modulo="m4_pipeline",
    )
    return t


def cambiar_estado(
    s: Session, trabajador_id: int, *, activo: bool | None = None,
    asignado: bool | None = None,
) -> Trabajador | None:
    t = s.get(Trabajador, trabajador_id)
    if t is None:
        return None
    if activo is not None:
        antes, t.activo = t.activo, activo
        registrar(
            s, accion="cambiar_trabajador", entidad="trabajador",
            entidad_id=str(t.id), campo="activo",
            valor_anterior=str(antes), valor_nuevo=str(activo),
            modulo="m4_pipeline",
        )
    if asignado is not None:
        antes, t.asignado = t.asignado, asignado
        registrar(
            s, accion="cambiar_trabajador", entidad="trabajador",
            entidad_id=str(t.id), campo="asignado",
            valor_anterior=str(antes), valor_nuevo=str(asignado),
            modulo="m4_pipeline",
        )
    s.flush()
    return t


def quitar_trabajador(s: Session, trabajador_id: int) -> bool:
    t = s.get(Trabajador, trabajador_id)
    if t is None:
        return False
    registrar(
        s, accion="quitar_trabajador", entidad="trabajador",
        entidad_id=str(t.id), campo="nombre", valor_anterior=t.nombre,
        modulo="m4_pipeline",
    )
    s.delete(t)
    s.flush()
    return True


def caja(s: Session) -> CajaDisponible:
    """La caja configurada. Se crea en cero la primera vez."""
    fila = s.execute(select(CajaDisponible)).scalars().first()
    if fila is None:
        fila = CajaDisponible(monto=0)
        s.add(fila)
        s.flush()
    return fila


def guardar_caja(
    s: Session, monto: int, meses_sin_cobrar: int = 2, notas: str = ""
) -> CajaDisponible:
    fila = caja(s)
    antes = fila.monto
    fila.monto = max(0, int(monto))
    fila.meses_sin_cobrar = max(1, int(meses_sin_cobrar))
    fila.notas = (notas or "").strip()[:500]
    s.flush()
    registrar(
        s,
        accion="guardar_caja",
        entidad="caja",
        entidad_id=str(fila.id),
        campo="monto",
        valor_anterior=str(antes),
        valor_nuevo=str(fila.monto),
        motivo=fila.notas,
        modulo="m4_pipeline",
    )
    return fila
