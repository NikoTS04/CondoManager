"""Publicación explícita de balances sin modificar cierres inmutables."""

import sqlalchemy as sa
from alembic import op

revision = "20261212_0042"
down_revision = "20261211_0041"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "publicaciones_balance",
        sa.Column(
            "cierre_id",
            sa.Uuid(),
            sa.ForeignKey("cierres_mensuales.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column(
            "publicado_por",
            sa.Uuid(),
            sa.ForeignKey("usuarios.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "publicado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.execute("ALTER TABLE publicaciones_balance ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM publicaciones_balance)
    THEN RAISE EXCEPTION 'Hay balances publicados'; END IF; END $$""")
    op.drop_table("publicaciones_balance")
