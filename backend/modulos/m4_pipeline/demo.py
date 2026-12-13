"""Lo que M4 aporta a los datos de demostracion: el equipo y la caja.

Los nombres son GENERICOS por rol ("Profesional AFTO 1"), no personas reales.
Esta tabla es la unica del sistema con gente de la propia empresa y el archivo
se versiona, asi que no puede llevar a nadie de verdad.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from backend.modulos.m4_pipeline.models import CajaDisponible, Trabajador
from backend.nucleo.db import sesion


def exportar() -> dict[str, Any]:
    with sesion() as s:
        gente = s.execute(select(Trabajador).order_by(Trabajador.nombre)).scalars()
        caja = s.execute(select(CajaDisponible)).scalars().first()
        return {
            "trabajadores": [
                {
                    "nombre": t.nombre,
                    "rol": t.rol,
                    "activo": t.activo,
                    "asignado": t.asignado,
                }
                for t in gente
            ],
            "caja": (
                {
                    "monto": caja.monto,
                    "meses_sin_cobrar": caja.meses_sin_cobrar,
                    "notas": caja.notas,
                }
                if caja
                else None
            ),
        }


def importar(datos: dict[str, Any]) -> int:
    puestos = 0
    with sesion() as s:
        existentes = {
            t.nombre for t in s.execute(select(Trabajador)).scalars()
        }
        for fila in datos.get("trabajadores") or []:
            if fila["nombre"] in existentes:
                continue
            s.add(Trabajador(**fila))
            puestos += 1

        caja = datos.get("caja")
        if caja and not s.execute(select(CajaDisponible)).first():
            s.add(CajaDisponible(**caja))
            puestos += 1
        s.commit()
    return puestos
