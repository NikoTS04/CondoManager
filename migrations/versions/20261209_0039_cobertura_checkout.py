"""Cobertura activa única, operaciones e idempotencia de checkout; sin alterar saldos."""

from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op

revision = "20261209_0039"
down_revision = "20261208_0038"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    bloqueos = op.create_table(
        "bloqueos_pago",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("comprobante_id", sa.Uuid(), sa.ForeignKey("comprobantes_pago.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("departamento_id", sa.Uuid(), sa.ForeignKey("departamentos.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("cargo_id", sa.Uuid(), sa.ForeignKey("cargos_incidencia.id", ondelete="RESTRICT")),
        sa.Column("reserva_id", sa.Uuid(), sa.ForeignKey("reservas.id", ondelete="RESTRICT")),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "(tipo='CUOTAS' AND cargo_id IS NULL AND reserva_id IS NULL) OR "
            "(tipo='INCIDENCIAS' AND cargo_id IS NOT NULL AND reserva_id IS NULL) OR "
            "(tipo='RESERVAS' AND reserva_id IS NOT NULL AND cargo_id IS NULL)",
            name="ck_bloqueo_pago_destino",
        ),
    )
    for nombre, columna, tipo in (
        ("cuotas", "departamento_id", "CUOTAS"), ("cargo", "cargo_id", "INCIDENCIAS"),
        ("reserva", "reserva_id", "RESERVAS"),
    ):
        op.create_index(f"uq_bloqueo_pago_{nombre}", "bloqueos_pago", [columna], unique=True,
                        postgresql_where=sa.text(f"activo AND tipo = '{tipo}'"))
    op.create_index("ix_bloqueos_pago_comprobante_id", "bloqueos_pago", ["comprobante_id"])
    op.create_index("ix_bloqueos_pago_departamento_id", "bloqueos_pago", ["departamento_id"])
    op.create_table(
        "operaciones_pago",
        sa.Column("condominio_id", sa.Uuid(), sa.ForeignKey("condominios.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("banco", sa.Text(), primary_key=True),
        sa.Column("fecha_operacion", sa.Date(), primary_key=True),
        sa.Column("numero_normalizado", sa.Text(), primary_key=True),
        sa.Column("comprobante_id", sa.Uuid(), sa.ForeignKey("comprobantes_pago.id", ondelete="RESTRICT"), nullable=False, unique=True),
    )
    op.create_table(
        "solicitudes_pago_en_linea",
        sa.Column("clave", sa.Uuid(), primary_key=True),
        sa.Column("departamento_id", sa.Uuid(), sa.ForeignKey("departamentos.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), sa.ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("huella", sa.String(64), nullable=False),
        sa.Column("comprobante_id", sa.Uuid(), sa.ForeignKey("comprobantes_pago.id", ondelete="RESTRICT"), nullable=False, unique=True),
    )
    op.create_index("ix_solicitudes_pago_en_linea_departamento_id", "solicitudes_pago_en_linea", ["departamento_id"])
    for tabla in ("bloqueos_pago", "operaciones_pago", "solicitudes_pago_en_linea"):
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
    # Solo adopta coberturas no superpuestas. La lectura/guarda consulta también
    # los comprobantes originales para identificar TODOS los conflictos históricos.
    anteriores = connection.execute(sa.text(
        "SELECT id, departamento_id, cargos_incidencia_ids, reserva_ids FROM comprobantes_pago "
        "WHERE estado IN ('EN_REVISION','OBSERVADO') ORDER BY creado_en, id"
    )).mappings().all()
    ocupadas = set()
    for pago in anteriores:
        tipo = "INCIDENCIAS" if pago["cargos_incidencia_ids"] else "RESERVAS" if pago["reserva_ids"] else "CUOTAS"
        destinos = pago["cargos_incidencia_ids"] or pago["reserva_ids"] or [str(pago["departamento_id"])]
        for destino in destinos:
            clave = (tipo, str(destino))
            if clave in ocupadas:
                continue
            ocupadas.add(clave)
            connection.execute(bloqueos.insert().values(
                id=uuid4(), comprobante_id=pago["id"], departamento_id=pago["departamento_id"],
                tipo=tipo, cargo_id=UUID(str(destino)) if tipo == "INCIDENCIAS" else None,
                reserva_id=UUID(str(destino)) if tipo == "RESERVAS" else None, activo=True,
            ))
    connection.execute(sa.text(
        "INSERT INTO operaciones_pago (condominio_id,banco,fecha_operacion,numero_normalizado,comprobante_id) "
        "SELECT condominio_id,banco_origen,fecha_operacion,numero,(array_agg(id))[1] FROM ("
        "SELECT p.id,e.condominio_id,p.banco_origen,p.fecha_operacion, "
        "COALESCE(NULLIF(ltrim(regexp_replace(p.numero_operacion,'[[:space:]]','','g'),'0'),''),'0') AS numero "
        "FROM comprobantes_pago p JOIN departamentos d ON d.id=p.departamento_id "
        "JOIN edificios e ON e.id=d.edificio_id) t "
        "GROUP BY condominio_id,banco_origen,fecha_operacion,numero HAVING count(*)=1"
    ))


def downgrade():
    connection = op.get_bind()
    if connection.scalar(sa.text("SELECT EXISTS(SELECT 1 FROM solicitudes_pago_en_linea)")):
        raise RuntimeError("0039: existen intentos de checkout; no retirar su idempotencia.")
    for tabla in ("solicitudes_pago_en_linea", "operaciones_pago", "bloqueos_pago"):
        op.drop_table(tabla)
