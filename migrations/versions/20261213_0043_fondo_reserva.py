"""Ledger independiente de reserva manual demostrativa."""

import sqlalchemy as sa
from alembic import op

revision = "20261213_0043"
down_revision = "20261212_0042"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "movimientos_reserva",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "condominio_id",
            sa.Uuid(),
            sa.ForeignKey("condominios.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("moneda", sa.String(3), nullable=False),
        sa.Column("tipo", sa.String(12), nullable=False),
        sa.Column("importe", sa.Numeric(12, 2), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("descripcion", sa.String(500), nullable=False),
        sa.Column(
            "actor_id", sa.Uuid(), sa.ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("clave", sa.Uuid(), nullable=False),
        sa.Column("hash_solicitud", sa.String(64), nullable=False),
        sa.Column("original_id", sa.Uuid(), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("condominio_id", "id", name="uq_reserva_contexto"),
        sa.UniqueConstraint("condominio_id", "clave", name="uq_reserva_clave"),
        sa.UniqueConstraint("original_id", name="uq_reserva_reverso"),
        sa.ForeignKeyConstraint(
            ["condominio_id", "original_id"],
            ["movimientos_reserva.condominio_id", "movimientos_reserva.id"],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("moneda IN ('PEN','USD')", name="ck_reserva_moneda"),
        sa.CheckConstraint("hash_solicitud ~ '^[a-f0-9]{64}$'", name="ck_reserva_hash"),
        sa.CheckConstraint(
            "(tipo = 'APERTURA' AND importe >= 0 AND original_id IS NULL) OR "
            "(tipo = 'APORTE' AND importe > 0 AND original_id IS NULL) OR "
            "(tipo = 'USO' AND importe < 0 AND original_id IS NULL) OR "
            "(tipo = 'REVERSO' AND original_id IS NOT NULL)",
            name="ck_reserva_origen",
        ),
    )
    op.create_index(
        "uq_reserva_apertura",
        "movimientos_reserva",
        ["condominio_id"],
        unique=True,
        postgresql_where=sa.text("tipo = 'APERTURA'"),
    )
    op.create_index("ix_reserva_fecha", "movimientos_reserva", ["condominio_id", "fecha"])
    op.execute("ALTER TABLE movimientos_reserva ENABLE ROW LEVEL SECURITY")
    op.execute("""CREATE FUNCTION proteger_movimiento_reserva() RETURNS trigger AS $$
    BEGIN RAISE EXCEPTION 'El ledger de reserva es inmutable'; END;
    $$ LANGUAGE plpgsql""")
    op.execute("""CREATE TRIGGER inmutable_movimiento_reserva BEFORE UPDATE OR DELETE
    ON movimientos_reserva FOR EACH ROW EXECUTE FUNCTION proteger_movimiento_reserva()""")


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM movimientos_reserva)
    THEN RAISE EXCEPTION 'Hay movimientos de reserva'; END IF; END $$""")
    op.drop_table("movimientos_reserva")
    op.execute("DROP FUNCTION proteger_movimiento_reserva()")
