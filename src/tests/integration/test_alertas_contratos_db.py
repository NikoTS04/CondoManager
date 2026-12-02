"""CON-50 sobre PostgreSQL: recuperación a 59/29 días, renovación y dos condominios."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from src.core.models_audit import AuditoriaLogORM
from src.core.roles import RolUsuario
from src.modules.alertas_contratos.models import AvisoContrato
from src.modules.alertas_contratos.service import evaluar_contratos
from src.modules.notificaciones.models import Notificacion
from src.modules.notificaciones.worker import procesar_uno
from src.modules.proveedores.models import ContratoProveedor, Proveedor
from src.modules.usuarios.models import Usuario, UsuarioRol
from src.tests.integration.test_alta_usuarios_db import login, otro_condominio

pytestmark = [pytest.mark.asyncio, pytest.mark.postgres]

FIN = date(2027, 3, 31)


class FuenteFalsa:
    def __init__(self, *contratos):
        self.contratos = list(contratos)

    async def contratos_vigentes(self, db):
        return self.contratos


def contrato(cid, fin=FIN, vigencia="1", id=None):
    return SimpleNamespace(
        id=id or uuid4(),
        condominio_id=UUID(str(cid)),
        fecha_fin=fin,
        vigencia=vigencia,
        numero_contrato="CTR-1",
    )


def hoy_a(dias, fin=FIN):
    return fin - timedelta(days=dias)


async def ejecutar(base, fuente, hoy):
    return await evaluar_contratos(fuente, session_factory=base.sessions, hoy=hoy, estricto=True)


async def avisos(base, contrato_id):
    async with base.sessions() as db:
        filas = await db.scalars(
            select(AvisoContrato)
            .where(AvisoContrato.contrato_id == contrato_id)
            .order_by(AvisoContrato.vigencia, AvisoContrato.umbral_dias.desc())
        )
        return [(f.vigencia, f.umbral_dias, f.estado, f.omitido_por_umbral) for f in filas]


async def auditorias(base):
    async with base.sessions() as db:
        return await db.scalar(
            select(func.count()).where(
                AuditoriaLogORM.accion_ejecutada == "ALERTA_VENCIMIENTO_CONTRATO"
            )
        )


async def _crear_contrato(base, fin, ruc, estado="VIGENTE"):
    async with base.sessions() as db, db.begin():
        actor = await db.scalar(select(Usuario.id).limit(1))
        proveedor = Proveedor(
            condominio_id=UUID(str(base.cid)),
            ruc=ruc,
            razon_social="Proveedor de prueba SAC",
            rubro="LIMPIEZA",
            contacto_nombre="Contacto",
            contacto_telefono="900000000",
            contacto_email="proveedor@ejemplo.test",
            creado_por=actor,
        )
        db.add(proveedor)
        await db.flush()
        contrato = ContratoProveedor(
            condominio_id=UUID(str(base.cid)),
            proveedor_id=proveedor.id,
            numero_contrato=f"CTR-{ruc}",
            descripcion="Contrato de prueba",
            fecha_inicio=fin - timedelta(days=365),
            fecha_fin=fin,
            estado=estado,
            creado_por=actor,
        )
        db.add(contrato)
        await db.flush()
        return contrato.id


async def test_recuperacion_a_59_dias_genera_el_de_60_una_sola_vez(api_usuarios):
    _, base = api_usuarios
    c = contrato(base.cid)
    fuente = FuenteFalsa(c)
    assert await ejecutar(base, fuente, hoy_a(59)) == {"generados": 1, "omitidos": 0}
    assert await ejecutar(base, fuente, hoy_a(58)) == {"generados": 0, "omitidos": 0}
    assert await avisos(base, c.id) == [("1", 60, "GENERADO", None)]
    assert await auditorias(base) == 1


async def test_recuperacion_a_29_dias_omite_el_de_60_por_prioridad(api_usuarios):
    _, base = api_usuarios
    c = contrato(base.cid)
    fuente = FuenteFalsa(c)
    assert await ejecutar(base, fuente, hoy_a(29)) == {"generados": 1, "omitidos": 1}
    assert await ejecutar(base, fuente, hoy_a(29)) == {"generados": 0, "omitidos": 0}
    assert await avisos(base, c.id) == [("1", 60, "OMITIDO", 30), ("1", 30, "GENERADO", None)]
    assert await auditorias(base) == 2
    async with base.sessions() as db:
        log = await db.scalar(
            select(AuditoriaLogORM).where(
                AuditoriaLogORM.accion_ejecutada == "ALERTA_VENCIMIENTO_CONTRATO",
                AuditoriaLogORM.estado_posterior["umbral_dias"].astext == "30",
            )
        )
        assert log.actor_tipo == "SISTEMA_AUTOMATICO"
        assert log.resultado == "EXITOSO"
        assert log.estado_posterior["prioridad"] == "PRIORITARIA"
        assert log.estado_posterior["destinatario_rol"] == "ADMIN_JUNTA"


async def test_renovacion_inicia_su_calendario_y_conserva_el_historial(api_usuarios):
    _, base = api_usuarios
    original = contrato(base.cid)
    await ejecutar(base, FuenteFalsa(original), hoy_a(60))
    nueva_fin = FIN + timedelta(days=365)
    renovado = contrato(base.cid, fin=nueva_fin, vigencia="2", id=original.id)
    assert await ejecutar(base, FuenteFalsa(renovado), hoy_a(29)) == {"generados": 0, "omitidos": 0}
    assert await ejecutar(base, FuenteFalsa(renovado), hoy_a(60, nueva_fin)) == {
        "generados": 1,
        "omitidos": 0,
    }
    assert await avisos(base, original.id) == [
        ("1", 60, "GENERADO", None),
        ("2", 60, "GENERADO", None),
    ]


async def test_dos_condominios_reciben_sus_propios_avisos(api_usuarios):
    _, base = api_usuarios
    otro = await otro_condominio(base)
    mio, ajeno = contrato(base.cid), contrato(otro)
    resultado = await ejecutar(base, FuenteFalsa(mio, ajeno), hoy_a(30))
    assert resultado == {"generados": 2, "omitidos": 2}
    async with base.sessions() as db:
        filas = (
            await db.execute(select(AvisoContrato.contrato_id, AvisoContrato.condominio_id))
        ).all()
    assert {(c, k) for c, k in filas} == {
        (mio.id, mio.condominio_id),
        (ajeno.id, ajeno.condominio_id),
    }


async def test_fuente_real_lee_contratos_y_excluye_cancelados(api_usuarios):
    _, base = api_usuarios
    hoy = datetime.now(UTC).date()
    fin = hoy + timedelta(days=60)
    vigente = await _crear_contrato(base, fin, ruc="20999999991")
    await _crear_contrato(base, hoy + timedelta(days=30), ruc="20999999992", estado="CANCELADO")

    resultado = await evaluar_contratos(session_factory=base.sessions, hoy=hoy, estricto=True)

    assert resultado == {"generados": 1, "omitidos": 0}
    assert await avisos(base, vigente) == [(fin.isoformat(), 60, "GENERADO", None)]


async def test_aviso_generado_encola_un_correo_por_integrante_de_junta(api_usuarios):
    _, base = api_usuarios
    hoy = datetime.now(UTC).date()
    fin = hoy + timedelta(days=60)
    await _crear_contrato(base, fin, ruc="20999999994")
    await evaluar_contratos(session_factory=base.sessions, hoy=hoy, estricto=True)
    await evaluar_contratos(session_factory=base.sessions, hoy=hoy, estricto=True)

    async with base.sessions() as db:
        correos = list(
            await db.scalars(
                select(Usuario.email)
                .join(UsuarioRol, UsuarioRol.usuario_id == Usuario.id)
                .where(
                    UsuarioRol.condominio_id == UUID(str(base.cid)),
                    UsuarioRol.rol == RolUsuario.ADMIN_JUNTA,
                    UsuarioRol.es_activo.is_(True),
                    Usuario.esta_activo.is_(True),
                )
            )
        )
        logs = list(
            await db.scalars(
                select(Notificacion).where(Notificacion.tipo_evento == "NOTIF_CONTRATO_POR_VENCER")
            )
        )

    assert correos
    assert sorted(log.destinatario for log in logs) == sorted(correos)
    assert all(
        log.finalidad == "ADMINISTRATIVA"
        and log.departamento_id is None
        and log.canal == "EMAIL"
        and "CTR-20999999994" in log.asunto
        for log in logs
    )

    for _ in range(20):
        if not await procesar_uno(base.sessions):
            break
    async with base.sessions() as db:
        estados = list(
            await db.scalars(
                select(Notificacion.estado).where(
                    Notificacion.tipo_evento == "NOTIF_CONTRATO_POR_VENCER"
                )
            )
        )
    assert estados and set(estados) == {"ENVIADO"}


async def test_consulta_de_avisos_solo_para_administracion(api_usuarios):
    client, base = api_usuarios
    hoy = datetime.now(UTC).date()
    fin = hoy + timedelta(days=30)
    contrato_id = await _crear_contrato(base, fin, ruc="20999999993")
    await evaluar_contratos(session_factory=base.sessions, hoy=hoy, estricto=True)

    junta = await login(client, "admin@villabonita3.pe", "Admin123!")
    respuesta = await client.get(f"/api/v1/condominios/{base.cid}/avisos-contratos", headers=junta)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert [(a["contrato_id"], a["umbral_dias"], a["dias_restantes"]) for a in cuerpo] == [
        (str(contrato_id), 30, 30)
    ]
    assert cuerpo[0]["numero_contrato"] == "CTR-20999999993"
    assert cuerpo[0]["proveedor_razon_social"] == "Proveedor de prueba SAC"

    residente = await login(client, "residente102@villabonita3.pe", "Residente123!")
    prohibido = await client.get(
        f"/api/v1/condominios/{base.cid}/avisos-contratos", headers=residente
    )
    assert prohibido.status_code == 403
