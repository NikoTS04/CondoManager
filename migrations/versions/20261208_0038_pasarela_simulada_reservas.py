"""Origen de pagos y destinos de reservas, conservando comprobantes históricos."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261208_0038"
down_revision = "20261207_0037"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "comprobantes_pago",
        sa.Column("origen", sa.Text(), nullable=False, server_default="REPORTE_MANUAL"),
    )
    op.add_column(
        "comprobantes_pago",
        sa.Column("reserva_ids", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_check_constraint(
        "ck_comprobante_origen",
        "comprobantes_pago",
        "origen IN ('REPORTE_MANUAL', 'PASARELA_SIMULADA')",
    )
    op.create_check_constraint(
        "ck_comprobante_reservas_array", "comprobantes_pago", "jsonb_typeof(reserva_ids) = 'array'"
    )
    op.create_check_constraint(
        "ck_comprobante_destinos",
        "comprobantes_pago",
        "reserva_ids = '[]'::jsonb OR cargos_incidencia_ids = '[]'::jsonb",
    )
    for constraint in sa.inspect(op.get_bind()).get_unique_constraints("cobros_reserva"):
        if constraint["column_names"] == ["comprobante_id"]:
            op.drop_constraint(constraint["name"], "cobros_reserva", type_="unique")
    op.create_index("idx_cobros_reserva_comprobante", "cobros_reserva", ["comprobante_id"])


def downgrade():
    connection = op.get_bind()
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM comprobantes_pago "
            "WHERE origen <> 'REPORTE_MANUAL' OR reserva_ids <> '[]'::jsonb) "
            "OR EXISTS (SELECT 1 FROM cobros_reserva GROUP BY comprobante_id HAVING count(*) > 1)"
        )
    ):
        raise RuntimeError("0038: no se puede retirar el contrato con pagos nuevos persistidos.")
    op.drop_index("idx_cobros_reserva_comprobante", table_name="cobros_reserva")
    op.create_unique_constraint(
        "cobros_reserva_comprobante_id_key", "cobros_reserva", ["comprobante_id"]
    )
    for name in (
        "ck_comprobante_destinos",
        "ck_comprobante_reservas_array",
        "ck_comprobante_origen",
    ):
        op.drop_constraint(name, "comprobantes_pago", type_="check")
    op.drop_column("comprobantes_pago", "reserva_ids")
    op.drop_column("comprobantes_pago", "origen")
