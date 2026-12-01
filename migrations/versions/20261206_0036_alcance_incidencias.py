"""Alcance de incidencias y consulta contextual de reportes abiertos."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_0036"
down_revision = "20261205_0035"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("incidencias", sa.Column(
        "alcance", sa.Text(), nullable=False, server_default="EDIFICIO"
    ))
    op.create_check_constraint(
        "ck_incidencia_alcance", "incidencias", "alcance IN ('EDIFICIO','CONDOMINIO')"
    )
    op.create_index(
        "ix_incidencias_abiertas_contexto", "incidencias",
        ["condominio_id", "alcance", "creado_en"],
        postgresql_where=sa.text("estado IN ('REGISTRADO','ASIGNADO','EN_PROCESO','RESUELTO')"),
    )


def downgrade():
    op.drop_index("ix_incidencias_abiertas_contexto", table_name="incidencias")
    op.drop_constraint("ck_incidencia_alcance", "incidencias", type_="check")
    op.drop_column("incidencias", "alcance")
