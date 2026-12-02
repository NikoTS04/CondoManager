"""Entorno Alembic asíncrono de CondoManager."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from src.core.config import settings
from src.core.database import Base

# Registra los metadatos conocidos para futuras revisiones autogeneradas.
from src.core.models_audit import AuditoriaLogORM  # noqa: F401
from src.modules.alertas_contratos.models import AvisoContrato  # noqa: F401
from src.modules.condominios.models import Condominio  # noqa: F401
from src.modules.cuotas.distribucion.models import ConfiguracionDistribucion  # noqa: F401
from src.modules.cuotas.models import CuotaMantenimiento, EventoLoteOutbox, LoteCuotas  # noqa: F401
from src.modules.cuotas.presupuestos.models import PresupuestoMensual  # noqa: F401
from src.modules.cuotas.saldos.models import AplicacionSaldoFavor  # noqa: F401
from src.modules.egresos import models as egresos_models  # noqa: F401
from src.modules.excepciones.models import (  # noqa: F401
    EvidenciaExcepcion,
    Excepcion,
    ResolucionExcepcion,
)
from src.modules.incidencias.models import Incidencia  # noqa: F401
from src.modules.incidencias.reparto_models import (  # noqa: F401
    CargoIncidencia,
    DestinoPagoIncidencia,
    RepartoIncidencia,
)
from src.modules.notificaciones.models import (  # noqa: F401
    AlertaNotificacion,
    EventoConsumido,
    IncidenciaEvento,
    IntentoNotificacion,
    Notificacion,
)
from src.modules.pagos.coberturas_models import (  # noqa: F401
    BloqueoPago,
    OperacionPago,
    SolicitudPagoEnLinea,
)
from src.modules.pagos.fondos_models import (  # noqa: F401
    AplicacionMoras,
    CobroMoraFondo,
    EventoFondoMorasOutbox,
    MovimientoFondoMoras,
)
from src.modules.pagos.models import ComprobantePago, ImputacionPago  # noqa: F401
from src.modules.pagos.models_mora import (  # noqa: F401
    AjusteDevengoMora,
    ConciliacionDiaria,
    DevengoMora,
    EventoMoraOutbox,
    MovimientoImputacionDiaria,
)
from src.modules.pagos.models_persistencia import (  # noqa: F401
    ArchivoVoucher,
    EventoPagoOutbox,
    RevisionPago,
)
from src.modules.proveedores.models import (  # noqa: F401
    ContratoProveedor,
    DocumentoContratoVersion,
    Proveedor,
)
from src.modules.reportes.models import CierreMensual  # noqa: F401
from src.modules.reservas.areas.models import AreaComun  # noqa: F401
from src.modules.reservas.models import (  # noqa: F401
    CancelacionReserva,
    CobroReserva,
    EventoReservaOutbox,
    Reserva,
)
from src.modules.usuarios.invitaciones_models import (  # noqa: F401
    InvitacionUsuario,
    OperacionIdentidad,
)
from src.modules.usuarios.models import Usuario, UsuarioDepartamento, UsuarioRol  # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
