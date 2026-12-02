"""CON-70: PostgreSQL migrado y evidencia privada en directorio aislado por prueba."""

import asyncio
from datetime import date
from decimal import Decimal
from importlib import import_module
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from httpx import ASGITransport, AsyncClient

from src.core.config import settings
from src.main import app
from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.usuarios.piloto import vinculo_piloto


def migrar_pagos(connection):
    with Operations.context(MigrationContext.configure(connection)):
        import_module("migrations.versions.20261020_0009_pagos_persistentes").upgrade()


def did(numero="402"):
    return UUID(vinculo_piloto(numero, "PROPIETARIO_TITULAR")["departamento_id"])


async def preparar(base):
    async with base.sessions() as db, db.begin():
        db.add(
            CuotaMantenimiento(
                id=uuid4(),
                departamento_id=did(),
                periodo="2000-01",
                monto_ordinario=Decimal("150.00"),
                monto_extraordinario=Decimal("0.00"),
                monto_mora=Decimal("20.00"),
                monto_descuento=Decimal("0.00"),
                monto_total_exigible=Decimal("170.00"),
                monto_pagado=Decimal("0.00"),
                fecha_emision=date(2000, 1, 1),
                fecha_vencimiento=date(2000, 1, 20),
                estado="EN_MORA",
            )
        )
    await base.engine.dispose()


async def cuota_pagable(base, departamento_id, monto="100.00"):
    """Deuda explícita, no vencida, para pruebas de acceso que necesitan reportar."""
    async with base.sessions() as db, db.begin():
        db.add(CuotaMantenimiento(
            id=uuid4(), departamento_id=UUID(str(departamento_id)), periodo="2000-12",
            monto_ordinario=Decimal(monto), monto_total_exigible=Decimal(monto),
            monto_pagado=Decimal("0.00"), fecha_emision=date(2000,12,1),
            fecha_vencimiento=date(2099,12,1), estado="PENDIENTE", dias_gracia_aplicados=0,
        ))


async def reporte_historico(base, headers, monto="100.00", fecha="2026-10-10", departamento_id=None):
    """Antecedente pre-0039: no usa la API para eludir sus guardas nuevas.

    Conserva escenarios de lectura y reconstrucción con reportes ya presentes
    antes de introducir la exclusión de cobertura y el rechazo de deuda cero.
    """
    from io import BytesIO

    from PIL import Image

    from src.core.security import decode_access_token
    from src.modules.pagos.models import ComprobantePago
    from src.modules.pagos.models_persistencia import ArchivoVoucher
    from src.modules.pagos.service import PagosService
    from src.modules.pagos.storage import VoucherStorage

    actor=decode_access_token(headers["Authorization"].split()[1])
    uid=UUID(actor["sub"])
    unidad=UUID(str(departamento_id)) if departamento_id else did()
    numero=f"{uuid4().int % 1000000:06d}"
    dia=date.fromisoformat(fecha)
    salida=BytesIO()
    Image.new("RGB",(3,3),"white").save(salida,format="PNG")
    archivo, tipo=VoucherStorage().guardar(salida.getvalue())
    pid=uuid4()
    async with base.sessions() as db, db.begin():
        db.add(ComprobantePago(
            id=pid,departamento_id=unidad,banco_origen="BCP",numero_operacion=numero,
            fecha_operacion=dia,monto=Decimal(monto),url_voucher=archivo,estado="EN_REVISION",
            idempotency_hash=PagosService.calcular_hash_idempotencia(base.cid,"BCP",numero,dia,Decimal(monto)),
        ))
        await db.flush()
        db.add(ArchivoVoucher(nombre=archivo,departamento_id=unidad,usuario_id=uid,
                             content_type=tipo,size_bytes=len(salida.getvalue()),comprobante_id=pid))
    return str(pid)


@pytest.fixture
def db_pagos(db_usuarios, monkeypatch, tmp_path):
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    asyncio.run(preparar(db_usuarios))
    new_engine = create_async_engine(
        db_usuarios.url,
        poolclass=NullPool,
        connect_args={"server_settings": {"search_path": db_usuarios.esquema}},
    )
    db_usuarios.engine = new_engine
    db_usuarios.sessions = async_sessionmaker(new_engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "VOUCHERS_DIR", str(tmp_path / "vouchers"))
    return db_usuarios


@pytest_asyncio.fixture
async def api_pagos(db_pagos):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, db_pagos
