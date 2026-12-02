"""Avisos administrativos al condominio sin departamento (CON-50)."""

from alembic import op

revision = "20261210_0040"
down_revision = "20261209_0039"
branch_labels = None
depends_on = None

CHECK = (
    "(finalidad = 'OPERATIVA' AND departamento_id IS NOT NULL AND contenido_cifrado IS NULL) "
    "OR finalidad IN ('INVITACION','SEGURIDAD') "
    "OR (finalidad = 'ADMINISTRATIVA' AND departamento_id IS NULL "
    "AND usuario_destinatario_id IS NOT NULL AND contenido_cifrado IS NULL)"
)


def upgrade():
    op.drop_constraint("ck_notificacion_finalidad", "notificaciones_logs", type_="check")
    op.create_check_constraint("ck_notificacion_finalidad", "notificaciones_logs", CHECK)


def downgrade():
    op.execute(
        """DO $$ BEGIN IF EXISTS (
            SELECT 1 FROM notificaciones_logs WHERE finalidad = 'ADMINISTRATIVA'
        ) THEN RAISE EXCEPTION 'Hay avisos administrativos persistidos'; END IF; END $$"""
    )
    op.drop_constraint("ck_notificacion_finalidad", "notificaciones_logs", type_="check")
    op.create_check_constraint(
        "ck_notificacion_finalidad",
        "notificaciones_logs",
        "(finalidad = 'OPERATIVA' AND departamento_id IS NOT NULL AND contenido_cifrado IS NULL) "
        "OR finalidad IN ('INVITACION','SEGURIDAD')",
    )
