"""Persistencia del cierre mensual inmutable de REP-03/REP-04."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base
from src.shared.decimal_types import Decimal


class MovimientoReserva(Base):
    __tablename__ = "movimientos_reserva"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    condominio_id: Mapped[UUID] = mapped_column(ForeignKey("condominios.id", ondelete="RESTRICT"))
    moneda: Mapped[str] = mapped_column(String(3))
    tipo: Mapped[str] = mapped_column(String(12))
    importe: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    fecha: Mapped[date] = mapped_column(Date)
    descripcion: Mapped[str] = mapped_column(String(500))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("usuarios.id", ondelete="RESTRICT"))
    clave: Mapped[UUID] = mapped_column()
    hash_solicitud: Mapped[str] = mapped_column(String(64))
    original_id: Mapped[UUID | None] = mapped_column(nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    __table_args__ = (
        UniqueConstraint("condominio_id", "id", name="uq_reserva_contexto"),
        UniqueConstraint("condominio_id", "clave", name="uq_reserva_clave"),
        UniqueConstraint("original_id", name="uq_reserva_reverso"),
        ForeignKeyConstraint(
            ["condominio_id", "original_id"],
            ["movimientos_reserva.condominio_id", "movimientos_reserva.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("moneda IN ('PEN','USD')", name="ck_reserva_moneda"),
        CheckConstraint("hash_solicitud ~ '^[a-f0-9]{64}$'", name="ck_reserva_hash"),
        CheckConstraint(
            "(tipo = 'APERTURA' AND importe >= 0 AND original_id IS NULL) OR "
            "(tipo = 'APORTE' AND importe > 0 AND original_id IS NULL) OR "
            "(tipo = 'USO' AND importe < 0 AND original_id IS NULL) OR "
            "(tipo = 'REVERSO' AND original_id IS NOT NULL)",
            name="ck_reserva_origen",
        ),
        Index(
            "uq_reserva_apertura",
            "condominio_id",
            unique=True,
            postgresql_where=text("tipo = 'APERTURA'"),
        ),
        Index("ix_reserva_fecha", "condominio_id", "fecha"),
    )


class PublicacionBalance(Base):
    __tablename__ = "publicaciones_balance"

    cierre_id: Mapped[UUID] = mapped_column(
        ForeignKey("cierres_mensuales.id", ondelete="RESTRICT"), primary_key=True
    )
    publicado_por: Mapped[UUID] = mapped_column(
        ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False
    )
    publicado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class CierreMensual(Base):
    """Snapshot de un periodo; CERRADO es inmutable por aplicación y trigger."""

    __tablename__ = "cierres_mensuales"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    condominio_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("condominios.id", ondelete="RESTRICT"),
        nullable=False,
    )
    periodo: Mapped[str] = mapped_column(String(7), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    contenido: Mapped[dict] = mapped_column(JSONB, nullable=False)
    hash_contenido: Mapped[str] = mapped_column(String(64), nullable=False)
    diferencias: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    total_ingresos: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_egresos: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_cuentas_por_cobrar: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    saldo_caja: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    ejecutado_por: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False
    )
    ejecutado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    cerrado_por: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=True
    )
    cerrado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        UniqueConstraint("condominio_id", "periodo", name="uq_cierre_condominio_periodo"),
        CheckConstraint("periodo ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'", name="ck_cierre_periodo"),
        CheckConstraint("moneda IN ('PEN','USD')", name="ck_cierre_moneda"),
        CheckConstraint("estado IN ('EN_REVISION','CERRADO')", name="ck_cierre_estado"),
        CheckConstraint(
            "total_ingresos >= 0 AND total_cuentas_por_cobrar >= 0",
            name="ck_cierre_totales",
        ),
        CheckConstraint("hash_contenido ~ '^[a-f0-9]{64}$'", name="ck_cierre_hash"),
        CheckConstraint(
            "jsonb_typeof(contenido) = 'object' AND jsonb_typeof(diferencias) = 'array'",
            name="ck_cierre_json",
        ),
        CheckConstraint(
            "estado <> 'CERRADO' OR diferencias = '[]'::jsonb",
            name="ck_cierre_sin_diferencias",
        ),
        CheckConstraint(
            "(estado = 'EN_REVISION' AND cerrado_por IS NULL AND cerrado_en IS NULL) "
            "OR (estado = 'CERRADO' AND cerrado_por IS NOT NULL AND cerrado_en IS NOT NULL)",
            name="ck_cierre_publicacion",
        ),
    )
