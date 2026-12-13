"""Quien hay para trabajar. Es lo minimo de M4 que la matriz necesita.

En este rubro una licitacion suele necesitar UNA persona (a veces dos: el
profesional AFTO y un apoyo). Asi que la capacidad no es un calculo fino de
horas: es cuanta gente activa hay libre.

NO se guardan datos sensibles: ni RUT, ni sueldo, ni direccion, ni telefono.
Solo nombre, rol y si esta activo. Dos razones:

1. Los costos de personal son de Gerencia (PRD seccion 3), y si no estan aqui
   no hay que proteger el acceso a esta tabla.
2. Esta es la unica tabla del sistema con personas de la propia empresa.
   Mantenerla pobre hace que no importe si alguien la exporta a Excel o la
   muestra en una demo.
"""

from __future__ import annotations

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.nucleo.auditoria import Auditable
from backend.nucleo.modelo_base import ModeloBase


class Trabajador(ModeloBase, Auditable):
    __tablename__ = "trabajadores"

    nombre: Mapped[str] = mapped_column(String(160))
    rol: Mapped[str] = mapped_column(String(80), default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    #: Comprometido en un contrato en curso: cuenta como activo pero no libre.
    asignado: Mapped[bool] = mapped_column(Boolean, default=False)
    notas: Mapped[str] = mapped_column(Text, default="")

    @property
    def libre(self) -> bool:
        return self.activo and not self.asignado


class CajaDisponible(ModeloBase, Auditable):
    """Cuanta plata hay para financiar un contrato antes de cobrar.

    Esto es de M6 (flujo de caja) y aqui esta a proposito como un NUMERO QUE
    SE PONE A MANO, para poder simular la decision sin esperar a M6. Cuando M6
    exista con los estados de pago de verdad, este valor se calcula y la regla
    de la matriz no cambia.

    Una sola fila: es un ajuste de la empresa, no un historico.
    """

    __tablename__ = "caja_disponible"

    monto: Mapped[int] = mapped_column(Integer, default=0)
    #: Cuantos meses se trabaja antes de cobrar el primer estado de pago.
    meses_sin_cobrar: Mapped[int] = mapped_column(Integer, default=2)
    notas: Mapped[str] = mapped_column(Text, default="")
