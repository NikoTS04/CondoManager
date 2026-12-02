"""Cobertura pendiente, identidad bancaria e intentos durables de checkout."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class BloqueoPago(Base):
    __tablename__ = "bloqueos_pago"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    comprobante_id: Mapped[UUID] = mapped_column(ForeignKey("comprobantes_pago.id", ondelete="RESTRICT"), nullable=False, index=True)
    departamento_id: Mapped[UUID] = mapped_column(ForeignKey("departamentos.id", ondelete="RESTRICT"), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    cargo_id: Mapped[UUID | None] = mapped_column(ForeignKey("cargos_incidencia.id", ondelete="RESTRICT"))
    reserva_id: Mapped[UUID | None] = mapped_column(ForeignKey("reservas.id", ondelete="RESTRICT"))
    activo: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "(tipo = 'CUOTAS' AND cargo_id IS NULL AND reserva_id IS NULL) OR "
            "(tipo = 'INCIDENCIAS' AND cargo_id IS NOT NULL AND reserva_id IS NULL) OR "
            "(tipo = 'RESERVAS' AND reserva_id IS NOT NULL AND cargo_id IS NULL)",
            name="ck_bloqueo_pago_destino",
        ),
        Index("uq_bloqueo_pago_cuotas", "departamento_id", unique=True, postgresql_where=text("activo AND tipo = 'CUOTAS'")),
        Index("uq_bloqueo_pago_cargo", "cargo_id", unique=True, postgresql_where=text("activo AND tipo = 'INCIDENCIAS'")),
        Index("uq_bloqueo_pago_reserva", "reserva_id", unique=True, postgresql_where=text("activo AND tipo = 'RESERVAS'")),
    )


class OperacionPago(Base):
    __tablename__ = "operaciones_pago"

    condominio_id: Mapped[UUID] = mapped_column(ForeignKey("condominios.id", ondelete="RESTRICT"), primary_key=True)
    banco: Mapped[str] = mapped_column(Text, primary_key=True)
    fecha_operacion: Mapped[date] = mapped_column(Date, primary_key=True)
    numero_normalizado: Mapped[str] = mapped_column(Text, primary_key=True)
    comprobante_id: Mapped[UUID] = mapped_column(ForeignKey("comprobantes_pago.id", ondelete="RESTRICT"), nullable=False, unique=True)


class SolicitudPagoEnLinea(Base):
    __tablename__ = "solicitudes_pago_en_linea"

    clave: Mapped[UUID] = mapped_column(primary_key=True)
    departamento_id: Mapped[UUID] = mapped_column(ForeignKey("departamentos.id", ondelete="RESTRICT"), nullable=False, index=True)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False)
    huella: Mapped[str] = mapped_column(String(64), nullable=False)
    comprobante_id: Mapped[UUID] = mapped_column(ForeignKey("comprobantes_pago.id", ondelete="RESTRICT"), nullable=False, unique=True)
