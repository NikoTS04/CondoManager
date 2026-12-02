"""Costo único por incidencia y resoluciones idempotentes; conserva históricos."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_0037"
down_revision = "20261206_0036"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("incidencias_actualizaciones", sa.Column("monto_repuesto", sa.Numeric(12, 2)))
    op.add_column("incidencias_actualizaciones", sa.Column("monto_mano_obra", sa.Numeric(12, 2)))
    op.add_column("incidencias_actualizaciones", sa.Column("clave_idempotencia", sa.Uuid()))
    op.add_column("incidencias_actualizaciones", sa.Column("hash_solicitud", sa.Text()))
    op.create_check_constraint(
        "ck_actualizacion_costo_unico", "incidencias_actualizaciones",
        "(monto_repuesto IS NULL AND monto_mano_obra IS NULL) OR "
        "(monto_repuesto IS NOT NULL AND monto_mano_obra IS NOT NULL AND "
        "monto IS NOT NULL AND monto_repuesto >= 0 AND monto_mano_obra >= 0 AND "
        "monto = monto_repuesto + monto_mano_obra AND tipo = 'COSTO')",
    )
    op.create_index(
        "uq_incidencia_costo_unico", "incidencias_actualizaciones", ["incidencia_id"],
        unique=True, postgresql_where=sa.text("monto_repuesto IS NOT NULL"),
    )
    op.create_unique_constraint(
        "uq_actualizacion_clave", "incidencias_actualizaciones",
        ["incidencia_id", "clave_idempotencia"],
    )


def downgrade():
    op.drop_constraint("uq_actualizacion_clave", "incidencias_actualizaciones", type_="unique")
    op.drop_index("uq_incidencia_costo_unico", table_name="incidencias_actualizaciones")
    op.drop_constraint("ck_actualizacion_costo_unico", "incidencias_actualizaciones", type_="check")
    for columna in ("hash_solicitud", "clave_idempotencia", "monto_mano_obra", "monto_repuesto"):
        op.drop_column("incidencias_actualizaciones", columna)
