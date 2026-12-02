"""REP-03/REP-04 sobre PostgreSQL: cierre inmutable, diferencias y balance PDF."""

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from pypdf import PdfReader
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from src.core.models_audit import AuditoriaLogORM
from src.modules.condominios.models import Departamento, Edificio
from src.modules.cuotas.models import CuotaMantenimiento
from src.modules.cuotas.presupuestos.models import ConceptoPresupuestal
from src.modules.cuotas.saldos.models import AplicacionSaldoFavor
from src.modules.egresos.models import (
    CuentaCaja,
    DocumentoFinanciero,
    Egreso,
    MovimientoCaja,
    PagoEgreso,
    ReversoPago,
)
from src.modules.pagos.models import ComprobantePago, ImputacionPago
from src.modules.pagos.models_mora import (
    AjusteDevengoMora,
    ConciliacionDiaria,
    DevengoMora,
    MovimientoImputacionDiaria,
)
from src.modules.reportes.models import CierreMensual
from src.modules.usuarios.models import UsuarioRol
from src.shared.fechas import fecha_lima
from src.tests.integration.test_alta_usuarios_db import login

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]

BASE = "/api/v1/condominios/{cid}/reportes/cierres"


class Escenario:
    def __init__(self, client, base, junta, auditor):
        self.client = client
        self.base = base
        self.cid = UUID(str(base.cid))
        self.url = BASE.format(cid=self.cid)
        self.junta = junta
        self.auditor = auditor

    async def cerrar(self, periodo, actor=None):
        return await self.client.post(
            self.url, headers=actor or self.junta, json={"periodo": periodo}
        )


@pytest_asyncio.fixture
async def escenario(api_usuarios):
    client, base = api_usuarios
    cid = UUID(str(base.cid))
    async with base.sessions() as db, db.begin():
        departamento_id = await db.scalar(
            select(Departamento.id)
            .join(Edificio, Departamento.edificio_id == Edificio.id)
            .where(Edificio.condominio_id == cid, Departamento.numero == "102")
        )
        db.add(
            CuotaMantenimiento(
                departamento_id=departamento_id,
                periodo="2025-01",
                monto_ordinario=Decimal("120.00"),
                monto_total_exigible=Decimal("120.00"),
                fecha_emision=date(2025, 1, 5),
                fecha_vencimiento=date(2025, 1, 20),
            )
        )
        db.add(
            ComprobantePago(
                departamento_id=departamento_id,
                banco_origen="BCP",
                numero_operacion="REP-0001",
                fecha_operacion=date(2025, 1, 15),
                monto=Decimal("100.00"),
                url_voucher="vouchers/rep-0001.png",
                idempotency_hash=uuid4().hex,
                estado="APROBADO",
            )
        )
        db.add(
            ComprobantePago(
                departamento_id=departamento_id,
                banco_origen="BCP",
                numero_operacion="REP-0002",
                fecha_operacion=date(2025, 2, 10),
                monto=Decimal("50.00"),
                url_voucher="vouchers/rep-0002.png",
                idempotency_hash=uuid4().hex,
                estado="EN_REVISION",
            )
        )
        concepto = ConceptoPresupuestal(
            condominio_id=cid,
            codigo="REP-LIMP",
            categoria="LIMPIEZA_Y_JARDINERIA",
            descripcion="Limpieza",
        )
        cuenta = CuentaCaja(condominio_id=cid, moneda="PEN", cuenta_referencia="Caja reportes")
        db.add_all([concepto, cuenta])
        await db.flush()
        actor = await db.scalar(
            select(UsuarioRol.usuario_id).where(
                UsuarioRol.condominio_id == cid, UsuarioRol.rol == "ADMIN_JUNTA"
            )
        )
        egreso = Egreso(
            condominio_id=cid,
            concepto_id=concepto.id,
            descripcion="Servicio de limpieza",
            justificacion="Factura del mes",
            moneda="PEN",
            fecha_gasto=date(2025, 3, 1),
            monto_solicitado=Decimal("80.00"),
            monto_aprobado=Decimal("80.00"),
            monto_pagado=Decimal("50.00"),
            estado="PAGO_PARCIAL",
            creado_por=actor,
        )
        db.add(egreso)
        await db.flush()
        documento = DocumentoFinanciero(
            condominio_id=cid,
            egreso_id=egreso.id,
            tipo="EVIDENCIA_PAGO",
            archivo_nombre="evidencia.png",
            mime="image/png",
            tamano_bytes=10,
            sha256=uuid4().hex * 2,
            storage_key=uuid4().hex,
            creado_por=actor,
        )
        db.add(documento)
        await db.flush()
        pago = PagoEgreso(
            condominio_id=cid,
            egreso_id=egreso.id,
            cuenta_id=cuenta.id,
            documento_id=documento.id,
            monto=Decimal("50.00"),
            moneda="PEN",
            fecha_pago=date(2025, 3, 5),
            referencia="TRF-REP-01",
            estado="CONFIRMADO",
            actor_id=actor,
            idempotency_scope="CONFIRMAR",
            idempotency_key=uuid4().hex,
            request_hash=uuid4().hex * 2,
        )
        db.add(pago)
        await db.flush()
        db.add(
            MovimientoCaja(
                condominio_id=cid,
                cuenta_id=cuenta.id,
                pago_id=pago.id,
                tipo="PAGO_EGRESO",
                importe=Decimal("-50.00"),
                fecha_operacion=date(2025, 3, 5),
            )
        )
        db.add(
            PagoEgreso(
                condominio_id=cid,
                egreso_id=egreso.id,
                cuenta_id=cuenta.id,
                documento_id=documento.id,
                monto=Decimal("30.00"),
                moneda="PEN",
                fecha_pago=date(2025, 3, 6),
                referencia="TRF-REP-02",
                estado="CONFIRMADO",
                actor_id=actor,
                idempotency_scope="CONFIRMAR",
                idempotency_key=uuid4().hex,
                request_hash=uuid4().hex * 2,
            )
        )
    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    auditor = await login(client, "auditor@villabonita3.pe", "Auditor123!")
    return Escenario(client, base, junta, auditor)


async def test_cierre_balance_diferencias_y_permisos(escenario):
    client, base, url = escenario.client, escenario.base, escenario.url
    junta, auditor = escenario.junta, escenario.auditor

    # Periodo limpio: queda CERRADO con importes decimales y auditoría.
    res = await escenario.cerrar("2025-01")
    assert res.status_code == 200, res.text
    cierre = res.json()
    assert cierre["estado"] == "CERRADO"
    assert cierre["total_ingresos"] == "100.00"
    assert cierre["total_egresos"] == "0.00"
    assert cierre["total_cuentas_por_cobrar"] == "120.00"
    assert cierre["saldo_caja"] == "0.00"
    assert cierre["contenido"]["caja"]["total"] == "0.00"
    assert len(cierre["contenido"]["ingresos"]["detalle"]) == 1
    assert isinstance(cierre["total_ingresos"], str)

    async with base.sessions() as db:
        accion = await db.scalar(
            select(AuditoriaLogORM.accion_ejecutada).where(
                AuditoriaLogORM.condominio_id == UUID(str(base.cid)),
                AuditoriaLogORM.accion_ejecutada == "CIERRE_MENSUAL_CERRADO",
            )
        )
    assert accion == "CIERRE_MENSUAL_CERRADO"

    # Un CERRADO no se recalcula ni se puede alterar en la base.
    assert (await escenario.cerrar("2025-01")).status_code == 409
    for sentencia in (
        "UPDATE cierres_mensuales SET contenido = '{}'",
        "DELETE FROM cierres_mensuales",
    ):
        async with base.sessions() as db:
            with pytest.raises(DBAPIError):
                await db.execute(
                    text(sentencia + " WHERE condominio_id = :cid AND periodo = '2025-01'"),
                    {"cid": base.cid},
                )
                await db.commit()
            await db.rollback()

    # PDF generado desde el snapshot cerrado.
    pdf = await client.get(url + "/2025-01/balance.pdf", headers=junta)
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    assert "Balance_Mensual_2025-01.pdf" in pdf.headers["content-disposition"]
    assert pdf.content.startswith(b"%PDF")
    texto = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "Villa Bonita 3" in texto and "2025-01" in texto and "100.00" in texto

    # El auditor consulta y descarga, pero no ejecuta; el residente no accede.
    assert (await client.get(url, headers=auditor)).status_code == 200
    assert (await client.get(url + "/2025-01", headers=auditor)).status_code == 200
    assert (await client.get(url + "/2025-01/balance.pdf", headers=auditor)).status_code == 200
    assert (await escenario.cerrar("2025-01", auditor)).status_code == 403
    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    assert (await client.get(url, headers=residente)).status_code == 403
    assert (await escenario.cerrar("2025-01", residente)).status_code == 403

    # Periodo con comprobante pendiente: queda EN_REVISION y puede recalcularse.
    res = await escenario.cerrar("2025-02")
    assert res.status_code == 200, res.text
    revision = res.json()
    assert revision["estado"] == "EN_REVISION"
    assert [d["codigo"] for d in revision["diferencias"]] == ["COMPROBANTE_PENDIENTE"]
    assert (await client.get(url + "/2025-02/balance.pdf", headers=junta)).status_code == 409

    async with base.sessions() as db, db.begin():
        comprobante = await db.scalar(
            select(ComprobantePago).where(ComprobantePago.numero_operacion == "REP-0002")
        )
        comprobante.estado = "APROBADO"

    res = await escenario.cerrar("2025-02")
    assert res.json()["estado"] == "CERRADO"
    assert res.json()["total_ingresos"] == "50.00"
    async with base.sessions() as db:
        filas = await db.scalar(
            select(func.count())
            .select_from(CierreMensual)
            .where(
                CierreMensual.condominio_id == UUID(str(base.cid)),
                CierreMensual.periodo == "2025-02",
            )
        )
    assert filas == 1
    anterior = await client.get(url + "/2025-01", headers=junta)
    assert anterior.json() == cierre

    # Caja negativa y pago confirmado sin movimiento bloquean el cierre.
    res = await escenario.cerrar("2025-03")
    assert res.status_code == 200, res.text
    diferencias = {d["codigo"] for d in res.json()["diferencias"]}
    assert diferencias == {"CAJA_NEGATIVA", "PAGO_SIN_MOVIMIENTO"}
    assert res.json()["estado"] == "EN_REVISION"

    # Un borrador alterado no entrega importes inconsistentes.
    async with base.sessions() as db, db.begin():
        await db.execute(
            text(
                "UPDATE cierres_mensuales SET contenido = jsonb_set(contenido, '{periodo}', '\"2025-00\"') "
                "WHERE condominio_id = :cid AND periodo = '2025-03'"
            ),
            {"cid": base.cid},
        )
    alterado = await client.get(url + "/2025-03", headers=junta)
    assert alterado.status_code == 409
    assert alterado.json()["error_code"] == "CIERRE_ALTERADO"

    # Un periodo en curso no se puede cerrar.
    actual = fecha_lima().strftime("%Y-%m")
    res = await escenario.cerrar(actual)
    assert res.status_code == 422
    assert res.json()["error_code"] == "PERIODO_NO_CERRADO"


async def test_cierre_concurrente_no_duplica_snapshot_ni_auditoria(escenario):
    respuestas = await asyncio.gather(escenario.cerrar("2024-12"), escenario.cerrar("2024-12"))
    assert sorted(r.status_code for r in respuestas) == [200, 409], [r.text for r in respuestas]
    async with escenario.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CierreMensual)) == 1
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditoriaLogORM)
                .where(AuditoriaLogORM.accion_ejecutada == "CIERRE_MENSUAL_CERRADO")
            )
            == 1
        )


async def test_cierres_de_distintos_periodos_encadenan_auditoria(escenario):
    respuestas = await asyncio.gather(escenario.cerrar("2024-11"), escenario.cerrar("2024-12"))
    assert all(r.status_code == 200 for r in respuestas), [r.text for r in respuestas]
    async with escenario.base.sessions() as db:
        logs = list(
            await db.scalars(
                select(AuditoriaLogORM)
                .where(AuditoriaLogORM.accion_ejecutada == "CIERRE_MENSUAL_CERRADO")
                .order_by(AuditoriaLogORM.timestamp, AuditoriaLogORM.id)
            )
        )
    assert len(logs) == 2
    assert logs[1].hash_previo == logs[0].hash_actual


@pytest.mark.parametrize("origen", ["LEGACY", "DIARIO", "CREDITO"])
async def test_cuentas_por_cobrar_excluyen_pagos_y_moras_posteriores(escenario, origen):
    async with escenario.base.sessions() as db, db.begin():
        did = await db.scalar(select(CuotaMantenimiento.departamento_id).limit(1))
        cuota = CuotaMantenimiento(
            departamento_id=did,
            periodo="2024-10",
            monto_ordinario=Decimal("120.00"),
            monto_mora=Decimal("10.00"),
            monto_total_exigible=Decimal("130.00"),
            monto_pagado=Decimal("120.00"),
            fecha_emision=date(2024, 10, 1),
            fecha_vencimiento=date(2024, 10, 20),
        )
        pago = ComprobantePago(
            departamento_id=did,
            banco_origen="BCP",
            numero_operacion="PAGO-POSTERIOR",
            fecha_operacion=date(2024, 11, 2),
            monto=Decimal("120.00"),
            url_voucher="posterior.png",
            idempotency_hash=uuid4().hex,
            estado="APROBADO",
        )
        db.add_all([cuota, pago])
        await db.flush()
        devengo = DevengoMora(
            cuota_id=cuota.id,
            fecha_local=date(2024, 11, 1),
            importe=Decimal("15.00"),
            politica={},
        )
        db.add(devengo)
        await db.flush()
        db.add(AjusteDevengoMora(devengo_id=devengo.id, importe=Decimal("-5.00")))
        if origen == "CREDITO":
            db.add(
                AplicacionSaldoFavor(
                    cuota_id=cuota.id,
                    monto_aplicado=Decimal("120.00"),
                    saldo_previo=Decimal("120.00"),
                    saldo_restante=Decimal("0.00"),
                    monto_pendiente=Decimal("0.00"),
                    estado_anterior="EMITIDA",
                    estado_posterior="PAGADA",
                    creado_en=datetime(2024, 11, 2, tzinfo=UTC),
                )
            )
        else:
            db.add(
                ImputacionPago(
                    cuota_id=cuota.id, comprobante_id=pago.id, monto_aplicado=Decimal("120.00")
                )
            )
            if origen == "DIARIO":
                db.add_all(
                    [
                        ConciliacionDiaria(
                            comprobante_id=pago.id, cuotas_evaluadas=[str(cuota.id)]
                        ),
                        MovimientoImputacionDiaria(
                            comprobante_id=pago.id,
                            cuota_id=cuota.id,
                            importe=Decimal("120.00"),
                            componente="ORDINARIA",
                        ),
                    ]
                )
    respuesta = await escenario.cerrar("2024-10")
    assert respuesta.status_code == 200, respuesta.text
    cierre = respuesta.json()
    assert cierre["total_cuentas_por_cobrar"] == "120.00"
    assert cierre["contenido"]["recaudacion"]["emitido"] == "120.00"
    assert cierre["contenido"]["cuentas_por_cobrar"]["por_antiguedad"]["0-30"] == "120.00"


async def test_reverso_de_mes_anterior_permite_egreso_neto_negativo(escenario):
    async with escenario.base.sessions() as db, db.begin():
        pago = await db.scalar(select(PagoEgreso).where(PagoEgreso.referencia == "TRF-REP-01"))
        pago.estado = "REVERSADO"
        reverso = ReversoPago(
            condominio_id=escenario.cid,
            pago_id=pago.id,
            monto=pago.monto,
            motivo="Devolución de transferencia",
            actor_id=pago.actor_id,
            idempotency_key=uuid4().hex,
            request_hash=uuid4().hex * 2,
        )
        db.add(reverso)
        await db.flush()
        db.add(
            MovimientoCaja(
                condominio_id=escenario.cid,
                cuenta_id=pago.cuenta_id,
                reverso_id=reverso.id,
                tipo="REVERSO_PAGO",
                importe=pago.monto,
                fecha_operacion=date(2025, 4, 1),
            )
        )
        pendiente = await db.scalar(
            select(ComprobantePago).where(ComprobantePago.numero_operacion == "REP-0002")
        )
        pendiente.estado = "APROBADO"
        sin_movimiento = await db.scalar(
            select(PagoEgreso).where(PagoEgreso.referencia == "TRF-REP-02")
        )
        sin_movimiento.estado = "FALLIDO"
        sin_movimiento.idempotency_scope = "FALLIDO"
    respuesta = await escenario.cerrar("2025-04")
    assert respuesta.status_code == 200, respuesta.text
    cierre = respuesta.json()
    assert cierre["estado"] == "CERRADO"
    assert cierre["total_egresos"] == "-50.00"
    assert cierre["contenido"]["egresos"]["reversos"][0]["monto"] == "50.00"
    pdf = await escenario.client.get(
        escenario.url + "/2025-04/balance.pdf", headers=escenario.junta
    )
    assert pdf.status_code == 200


async def test_exportacion_fallida_no_modifica_cierre(escenario, monkeypatch):
    from src.modules.reportes import service

    cierre = (await escenario.cerrar("2025-01")).json()

    def fallar(**kwargs):
        raise OSError("exportador no disponible")

    monkeypatch.setattr(service, "generar_balance_pdf", fallar)
    respuesta = await escenario.client.get(
        escenario.url + "/2025-01/balance.pdf", headers=escenario.junta
    )
    assert respuesta.status_code == 503
    assert respuesta.json()["error_code"] == "EXPORTACION_NO_DISPONIBLE"
    consulta = await escenario.client.get(escenario.url + "/2025-01", headers=escenario.junta)
    assert consulta.json() == cierre


async def test_fuentes_se_leen_desde_un_solo_snapshot(escenario, monkeypatch):
    from src.modules.reportes import snapshot

    original = snapshot._ajustes_posteriores

    async def conciliar_entre_consultas(*args):
        async with escenario.base.sessions() as db, db.begin():
            pago = await db.scalar(
                select(ComprobantePago).where(ComprobantePago.numero_operacion == "REP-0002")
            )
            pago.estado = "APROBADO"
        return await original(*args)

    monkeypatch.setattr(snapshot, "_ajustes_posteriores", conciliar_entre_consultas)
    respuesta = await escenario.cerrar("2025-02")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "EN_REVISION"
    assert respuesta.json()["total_ingresos"] == "0.00"
    assert respuesta.json()["diferencias"][0]["codigo"] == "COMPROBANTE_PENDIENTE"


async def test_no_suma_cuentas_en_moneda_distinta(escenario):
    async with escenario.base.sessions() as db, db.begin():
        for modelo in (CuentaCaja, PagoEgreso, Egreso):
            for fila in await db.scalars(select(modelo)):
                fila.moneda = "USD"
    respuesta = await escenario.cerrar("2025-03")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["total_egresos"] == "0.00"
    assert respuesta.json()["saldo_caja"] == "0.00"
    assert "MONEDA_NO_COMPATIBLE" in {d["codigo"] for d in respuesta.json()["diferencias"]}


async def test_aislamiento_validacion_y_paginacion(escenario):
    url, client = escenario.url, escenario.client
    assert (await client.get(url)).status_code == 401
    for periodo in ("2025-00", "0000-01", "2025-1"):
        assert (await escenario.cerrar(periodo)).status_code == 422
        assert (await client.get(url + f"/{periodo}", headers=escenario.junta)).status_code == 422
    assert (await client.get(url + "/2024-11", headers=escenario.junta)).status_code == 404
    ajeno = BASE.format(cid=uuid4())
    assert (await client.get(ajeno, headers=escenario.junta)).status_code == 403
    assert (
        await client.post(ajeno, headers=escenario.junta, json={"periodo": "2024-11"})
    ).status_code == 403
    for periodo in ("2024-11", "2024-12"):
        assert (await escenario.cerrar(periodo)).status_code == 200
    pagina = await client.get(url + "?limit=1", headers=escenario.junta)
    assert pagina.json()["hay_mas"]
    assert pagina.json()["items"][0]["periodo"] == "2024-12"
    segunda = await client.get(url + "?limit=1&offset=1", headers=escenario.junta)
    assert not segunda.json()["hay_mas"]
    assert segunda.json()["items"][0]["periodo"] == "2024-11"


async def test_auditoria_fallida_revierte_cierre(escenario, monkeypatch):
    from src.modules.reportes import service

    async def fallar(*args):
        raise RuntimeError("auditoría no disponible")

    monkeypatch.setattr(service, "_auditar", fallar)
    respuesta = await escenario.cerrar("2024-11")
    assert respuesta.status_code == 500
    async with escenario.base.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CierreMensual)) == 0


async def test_columnas_alteradas_no_se_entregan_como_totales(escenario):
    assert (await escenario.cerrar("2025-02")).status_code == 200
    async with escenario.base.sessions() as db, db.begin():
        cierre = await db.scalar(select(CierreMensual))
        cierre.total_ingresos = Decimal("999.00")
    respuesta = await escenario.client.get(escenario.url + "/2025-02", headers=escenario.junta)
    assert respuesta.status_code == 409
    assert respuesta.json()["error_code"] == "CIERRE_ALTERADO"
