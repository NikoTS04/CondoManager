"""Cierre mensual inmutable y snapshot para el balance de REP-03/REP-04."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261211_0041"
down_revision = "20261210_0040"
branch_labels = None
depends_on = None

PERIODO = "'^[0-9]{4}-(0[1-9]|1[0-2])$'"
HASH = "'^[a-f0-9]{64}$'"


def upgrade():
    op.create_table(
        "cierres_mensuales",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "condominio_id",
            sa.Uuid(),
            sa.ForeignKey("condominios.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("periodo", sa.String(7), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("moneda", sa.String(3), nullable=False),
        sa.Column("contenido", postgresql.JSONB(), nullable=False),
        sa.Column("hash_contenido", sa.String(64), nullable=False),
        sa.Column("diferencias", postgresql.JSONB(), nullable=False),
        sa.Column("total_ingresos", sa.Numeric(12, 2), nullable=False),
        sa.Column("total_egresos", sa.Numeric(12, 2), nullable=False),
        sa.Column("total_cuentas_por_cobrar", sa.Numeric(12, 2), nullable=False),
        sa.Column("saldo_caja", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "ejecutado_por",
            sa.Uuid(),
            sa.ForeignKey("usuarios.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ejecutado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "cerrado_por",
            sa.Uuid(),
            sa.ForeignKey("usuarios.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("cerrado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("condominio_id", "periodo", name="uq_cierre_condominio_periodo"),
        sa.CheckConstraint(f"periodo ~ {PERIODO}", name="ck_cierre_periodo"),
        sa.CheckConstraint("moneda IN ('PEN','USD')", name="ck_cierre_moneda"),
        sa.CheckConstraint("estado IN ('EN_REVISION','CERRADO')", name="ck_cierre_estado"),
        sa.CheckConstraint(
            "total_ingresos >= 0 AND total_cuentas_por_cobrar >= 0",
            name="ck_cierre_totales",
        ),
        sa.CheckConstraint(f"hash_contenido ~ {HASH}", name="ck_cierre_hash"),
        sa.CheckConstraint(
            "jsonb_typeof(contenido) = 'object' AND jsonb_typeof(diferencias) = 'array'",
            name="ck_cierre_json",
        ),
        sa.CheckConstraint(
            "estado <> 'CERRADO' OR diferencias = '[]'::jsonb",
            name="ck_cierre_sin_diferencias",
        ),
        sa.CheckConstraint(
            "(estado = 'EN_REVISION' AND cerrado_por IS NULL AND cerrado_en IS NULL) "
            "OR (estado = 'CERRADO' AND cerrado_por IS NOT NULL AND cerrado_en IS NOT NULL)",
            name="ck_cierre_publicacion",
        ),
    )
    op.execute("ALTER TABLE cierres_mensuales ENABLE ROW LEVEL SECURITY")
    op.execute(
        """CREATE FUNCTION proteger_cierre_cerrado() RETURNS trigger AS $$
        BEGIN
          IF OLD.estado = 'CERRADO' THEN
            RAISE EXCEPTION 'El cierre mensual cerrado es inmutable';
          END IF;
          IF TG_OP = 'DELETE' THEN
            RETURN OLD;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql"""
    )
    op.execute(
        "CREATE TRIGGER inmutable_cierre_cerrado BEFORE UPDATE OR DELETE ON cierres_mensuales "
        "FOR EACH ROW EXECUTE FUNCTION proteger_cierre_cerrado()"
    )


def downgrade():
    op.execute(
        """DO $$ BEGIN IF EXISTS (SELECT 1 FROM cierres_mensuales)
        THEN RAISE EXCEPTION 'Hay cierres mensuales persistidos'; END IF; END $$"""
    )
    op.execute("DROP TRIGGER IF EXISTS inmutable_cierre_cerrado ON cierres_mensuales")
    op.execute("DROP FUNCTION IF EXISTS proteger_cierre_cerrado()")
    op.drop_table("cierres_mensuales")
