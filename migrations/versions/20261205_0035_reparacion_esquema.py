"""Reparación idempotente de objetos ausentes por la reubicación de la cadena.

La cadena se reescribió en 631c71c (reintentos pasó de 0031 a 0033) y algunas
bases quedaron registradas en la nueva revisión sin que su DDL se hubiera
aplicado: faltaban las columnas e índices de reintentos y el nombre del
constraint de contexto de reversos. Este paso restaura lo que 0032/0033 ya
declaran, sin tocar datos ni duplicar objetos en bases sanas.
"""

from alembic import op

revision = "20261205_0035"
down_revision = "20261204_0034"
branch_labels = None
depends_on = None

TABLA_REINTENTOS = "excepciones_resoluciones"


def upgrade():
    for columna, tipo in (
        ("nombre_job", "TEXT"),
        ("resultado_job", "TEXT"),
        ("inicio_job", "TIMESTAMPTZ"),
        ("fin_job", "TIMESTAMPTZ"),
    ):
        op.execute(
            f"ALTER TABLE {TABLA_REINTENTOS} "
            f"ADD COLUMN IF NOT EXISTS {columna} {tipo}"
        )
    op.execute(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_excepcion_job_reintento
        ON {TABLA_REINTENTOS} (excepcion_id)
        WHERE accion = 'REINTENTAR_JOB' AND nombre_job IS NOT NULL
        """
    )
    op.execute(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_excepcion_job_activo
        ON {TABLA_REINTENTOS} (nombre_job)
        WHERE resultado_job IN ('EN_COLA', 'EN_CURSO')
        """
    )
    op.execute(
        """
        DO $$ BEGIN
        IF to_regclass('reversos_pago_egreso') IS NOT NULL
           AND EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname = 'uq_reverso_pago_contexto'
                 AND conrelid = 'reversos_pago_egreso'::regclass
           )
           AND NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname = 'uq_reverso_pago_contexto_id'
                 AND conrelid = 'reversos_pago_egreso'::regclass
           ) THEN
            ALTER TABLE reversos_pago_egreso
                RENAME CONSTRAINT uq_reverso_pago_contexto
                TO uq_reverso_pago_contexto_id;
        END IF;
        END $$
        """
    )


def downgrade():
    # No-op intencional: las columnas e índices pertenecen a 0033 y el
    # constraint a 0032. Sus downgrade() ya los retiran, así que soltarlos
    # aquí rompería el ciclo downgrade base -> upgrade head.
    pass
