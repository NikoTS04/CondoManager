"""Lectura y normalización del calendario de CON-40, sin modificar reservas."""

from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import Depends
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db_session
from src.core.errors import APIError
from src.modules.reservas.models import BloqueoArea, Reserva
from src.modules.reservas.schemas import HorarioOcupado, ReservaAgendaItem

ZONA_LIMA = timezone(timedelta(hours=-5), name="America/Lima")
DIAS_AGENDA_DEFECTO = 30
DIAS_AGENDA_MAXIMO = 90


def get_disponibilidad_repository(session: AsyncSession = Depends(get_db_session)):
    return DisponibilidadRepository(session)


class DisponibilidadRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def reservas_confirmadas(self, area_id: UUID, condominio_id: UUID, fecha: date):
        try:
            return await self._leer_reservas(area_id, condominio_id, fecha)
        except SQLAlchemyError as exc:
            raise APIError(
                503,
                "DISPONIBILIDAD_NO_DISPONIBLE",
                "No se pudo consultar el calendario. Intente nuevamente más tarde.",
            ) from exc

    async def _leer_reservas(self, area_id: UUID, condominio_id: UUID, fecha: date):
        resultado = await self.session.execute(
            text(
                """
                SELECT r.id, r.fecha_reserva, r.hora_inicio, r.hora_fin, r.estado,
                       COALESCE(to_jsonb(r)->>'zona_horaria', 'UTC') AS zona_horaria
                FROM reservas r
                JOIN areas_comunes a ON a.id = r.area_id
                WHERE a.id = :area_id AND a.condominio_id = :condominio_id
                  AND r.estado = 'CONFIRMADA'
                  AND r.fecha_reserva BETWEEN :fecha AND :fecha_hasta
                """
            ),
            {
                "area_id": area_id,
                "condominio_id": condominio_id,
                "fecha": fecha,
                # Un horario UTC de mañana puede pertenecer al día local consultado.
                "fecha_hasta": fecha + timedelta(days=1) if fecha < date.max else fecha,
            },
        )
        ocupaciones = [dict(fila) for fila in resultado.mappings()]
        return ocupaciones + await self._leer_bloqueos(area_id, fecha)

    async def _leer_bloqueos(self, area_id: UUID, fecha: date):
        """Los bloqueos operativos ocupan el calendario con el mismo formato que las reservas."""
        desde = datetime.combine(fecha - timedelta(days=1), time(), timezone.utc)
        hasta = desde + timedelta(days=3)
        filas = await self.session.execute(
            text(
                """
                SELECT id, inicio, fin FROM bloqueos_area
                WHERE area_id = :area_id AND activo AND inicio < :hasta AND fin > :desde
                """
            ),
            {"area_id": area_id, "desde": desde, "hasta": hasta},
        )
        ocupaciones = []
        for fila in filas.mappings():
            inicio, fin = (
                fila["inicio"].astimezone(timezone.utc),
                fila["fin"].astimezone(timezone.utc),
            )
            # Un bloqueo puede cruzar la medianoche UTC; se parte por día.
            while inicio < fin:
                medianoche = datetime.combine(
                    inicio.date() + timedelta(days=1), time(), timezone.utc
                )
                tramo_fin = min(fin, medianoche)
                ocupaciones.append(
                    {
                        "id": fila["id"],
                        "fecha_reserva": inicio.date(),
                        "hora_inicio": inicio.time(),
                        "hora_fin": time(23, 59, 59)
                        if tramo_fin == medianoche
                        else tramo_fin.time(),
                        "estado": "CONFIRMADA",
                        "zona_horaria": "UTC",
                    }
                )
                inicio = tramo_fin
        return ocupaciones

    async def ocupaciones_rango(
        self, condominio_id: UUID, area_ids: list[UUID], fecha_desde: date, fecha_hasta: date
    ) -> tuple[list[dict], list[dict]]:
        """Lee reservas confirmadas y bloqueos activos para las áreas accesibles en el rango."""
        if not area_ids:
            return [], []
        try:
            fecha_limite = (
                fecha_hasta + timedelta(days=1) if fecha_hasta < date.max else fecha_hasta
            )
            reservas_res = await self.session.execute(
                select(
                    Reserva.area_id,
                    Reserva.departamento_id,
                    Reserva.fecha_reserva,
                    Reserva.hora_inicio,
                    Reserva.hora_fin,
                    Reserva.zona_horaria,
                ).where(
                    Reserva.condominio_id == condominio_id,
                    Reserva.area_id.in_(area_ids),
                    Reserva.estado == "CONFIRMADA",
                    Reserva.fecha_reserva.between(fecha_desde, fecha_limite),
                )
            )
            reservas = [dict(fila) for fila in reservas_res.mappings()]

            desde_lima = datetime.combine(fecha_desde, time(0, 0), ZONA_LIMA)
            hasta_lima = (
                datetime.combine(fecha_hasta + timedelta(days=1), time(0, 0), ZONA_LIMA)
                if fecha_hasta < date.max
                else datetime.combine(date.max, time(23, 59, 59), ZONA_LIMA)
            )
            bloqueos_res = await self.session.execute(
                select(BloqueoArea.area_id, BloqueoArea.inicio, BloqueoArea.fin).where(
                    BloqueoArea.area_id.in_(area_ids),
                    BloqueoArea.activo.is_(True),
                    BloqueoArea.inicio < hasta_lima.astimezone(timezone.utc),
                    BloqueoArea.fin > desde_lima.astimezone(timezone.utc),
                )
            )
            bloqueos = [dict(fila) for fila in bloqueos_res.mappings()]
            return reservas, bloqueos
        except SQLAlchemyError as exc:
            raise APIError(
                503,
                "DISPONIBILIDAD_NO_DISPONIBLE",
                "No se pudo consultar la agenda de espacios comunes. Intente nuevamente más tarde.",
            ) from exc


class DisponibilidadService:
    @staticmethod
    def validar_fecha(fecha: date) -> None:
        if fecha < datetime.now(ZONA_LIMA).date():
            raise APIError(
                422, "FECHA_RESERVA_INVALIDA", "Seleccione hoy o una fecha futura en hora de Lima."
            )

    @staticmethod
    def resolver_rango_agenda(
        fecha_desde: date | None, fecha_hasta: date | None
    ) -> tuple[date, date]:
        hoy = datetime.now(ZONA_LIMA).date()
        desde = fecha_desde if fecha_desde is not None else hoy
        if desde < hoy:
            raise APIError(
                422, "FECHA_RESERVA_INVALIDA", "Seleccione hoy o una fecha futura en hora de Lima."
            )
        if fecha_hasta is None:
            limite = date.max - timedelta(days=DIAS_AGENDA_DEFECTO)
            hasta = desde + timedelta(days=DIAS_AGENDA_DEFECTO) if desde <= limite else date.max
        else:
            hasta = fecha_hasta
        if hasta < desde:
            raise APIError(
                422,
                "RANGO_FECHAS_INVALIDO",
                "La fecha final debe ser igual o posterior a la fecha inicial.",
            )
        if (hasta - desde).days > DIAS_AGENDA_MAXIMO:
            raise APIError(
                422,
                "RANGO_FECHAS_INVALIDO",
                f"El rango máximo de consulta es de {DIAS_AGENDA_MAXIMO} días.",
            )
        return desde, hasta

    @staticmethod
    def _partir_intervalo_lima(
        inicio_lima: datetime,
        fin_lima: datetime,
        apertura: time,
        cierre: time,
        fecha_desde: date,
        fecha_hasta: date,
    ) -> list[tuple[date, str, str]]:
        tramos: list[tuple[date, str, str]] = []
        if inicio_lima >= fin_lima:
            return tramos
        dia_actual = max(inicio_lima.date(), fecha_desde)
        dia_final = min(fin_lima.date(), fecha_hasta)
        while dia_actual <= dia_final:
            desde_dia = datetime.combine(dia_actual, apertura, ZONA_LIMA)
            hasta_dia = datetime.combine(dia_actual, cierre, ZONA_LIMA)
            ini = max(inicio_lima, desde_dia)
            fin = min(fin_lima, hasta_dia)
            if ini < fin:
                ini = ini.replace(second=0, microsecond=0)
                if fin.second or fin.microsecond:
                    fin = min(
                        fin.replace(second=0, microsecond=0) + timedelta(minutes=1), hasta_dia
                    )
                if ini < fin:
                    tramos.append((dia_actual, ini.strftime("%H:%M:00"), fin.strftime("%H:%M:00")))
            if dia_actual == date.max:
                break
            dia_actual += timedelta(days=1)
        return tramos

    @classmethod
    def construir_agenda(
        cls,
        areas: list,
        reservas: list[dict],
        bloqueos: list[dict],
        fecha_desde: date,
        fecha_hasta: date,
        departamentos_propios: set[str],
    ) -> list[ReservaAgendaItem]:
        """Normaliza reservas confirmadas y bloqueos a la agenda compartida en hora de Lima."""
        por_area = {}
        for area in areas:
            apertura = (
                time.fromisoformat(area.hora_apertura)
                if isinstance(area.hora_apertura, str)
                else area.hora_apertura
            )
            cierre = (
                time.fromisoformat(area.hora_cierre)
                if isinstance(area.hora_cierre, str)
                else area.hora_cierre
            )
            por_area[area.id] = (area.nombre, apertura, cierre)

        items: list[ReservaAgendaItem] = []
        for reserva in reservas:
            meta = por_area.get(reserva["area_id"])
            if meta is None:
                continue
            area_nombre, apertura, cierre = meta
            nombre_zona = reserva.get("zona_horaria") or "UTC"
            if nombre_zona not in {"America/Lima", "UTC"}:
                raise APIError(
                    503,
                    "DISPONIBILIDAD_NO_DISPONIBLE",
                    "No se pudo interpretar el calendario. Intente consultar nuevamente más tarde.",
                )
            zona = ZONA_LIMA if nombre_zona == "America/Lima" else timezone.utc
            inicio_lima = datetime.combine(
                reserva["fecha_reserva"], reserva["hora_inicio"], zona
            ).astimezone(ZONA_LIMA)
            fin_lima = datetime.combine(
                reserva["fecha_reserva"], reserva["hora_fin"], zona
            ).astimezone(ZONA_LIMA)
            es_propia = str(reserva["departamento_id"]) in departamentos_propios
            for dia, hora_inicio, hora_fin in cls._partir_intervalo_lima(
                inicio_lima, fin_lima, apertura, cierre, fecha_desde, fecha_hasta
            ):
                items.append(
                    ReservaAgendaItem(
                        area_id=reserva["area_id"],
                        area_nombre=area_nombre,
                        fecha_reserva=dia,
                        hora_inicio=hora_inicio,
                        hora_fin=hora_fin,
                        tipo="RESERVA",
                        es_propia=es_propia,
                    )
                )

        for bloqueo in bloqueos:
            meta = por_area.get(bloqueo["area_id"])
            if meta is None:
                continue
            area_nombre, apertura, cierre = meta
            inicio_lima = bloqueo["inicio"].astimezone(ZONA_LIMA)
            fin_lima = bloqueo["fin"].astimezone(ZONA_LIMA)
            for dia, hora_inicio, hora_fin in cls._partir_intervalo_lima(
                inicio_lima, fin_lima, apertura, cierre, fecha_desde, fecha_hasta
            ):
                items.append(
                    ReservaAgendaItem(
                        area_id=bloqueo["area_id"],
                        area_nombre=area_nombre,
                        fecha_reserva=dia,
                        hora_inicio=hora_inicio,
                        hora_fin=hora_fin,
                        tipo="BLOQUEO",
                        es_propia=False,
                    )
                )

        items.sort(
            key=lambda item: (
                item.fecha_reserva,
                item.hora_inicio,
                item.hora_fin,
                item.area_nombre.lower(),
                str(item.area_id),
                item.tipo,
            )
        )
        return items

    @staticmethod
    def horarios_ocupados(
        fecha: date, ocupaciones, apertura: str, cierre: str
    ) -> list[HorarioOcupado]:
        """Recibe ocupaciones activas; CON-73 puede sumar bloqueos al mismo formato.

        Cada ocupación contiene fecha_reserva, hora_inicio, hora_fin y zona_horaria.
        La ausencia histórica de zona significa UTC. La respuesta solo contiene horas.
        """
        desde = datetime.combine(fecha, time.fromisoformat(apertura), ZONA_LIMA)
        hasta = datetime.combine(fecha, time.fromisoformat(cierre), ZONA_LIMA)
        intervalos = []
        for ocupacion in ocupaciones:
            nombre_zona = ocupacion.get("zona_horaria") or "UTC"
            if nombre_zona not in {"America/Lima", "UTC"}:
                raise APIError(
                    503,
                    "DISPONIBILIDAD_NO_DISPONIBLE",
                    "No se pudo interpretar el calendario. Intente consultar nuevamente más tarde.",
                )
            zona = ZONA_LIMA if nombre_zona == "America/Lima" else timezone.utc
            inicio = datetime.combine(
                ocupacion["fecha_reserva"], ocupacion["hora_inicio"], zona
            ).astimezone(ZONA_LIMA)
            fin = datetime.combine(
                ocupacion["fecha_reserva"], ocupacion["hora_fin"], zona
            ).astimezone(ZONA_LIMA)
            inicio, fin = max(inicio, desde), min(fin, hasta)
            if inicio >= fin:
                continue
            # Conserva la ocupación si un registro histórico tiene segundos.
            inicio = inicio.replace(second=0, microsecond=0)
            if fin.second or fin.microsecond:
                fin = fin.replace(second=0, microsecond=0) + timedelta(minutes=1)
            intervalos.append((inicio, fin))

        fusionados = []
        for inicio, fin in sorted(intervalos):
            if fusionados and inicio < fusionados[-1][1]:
                fusionados[-1] = (fusionados[-1][0], max(fin, fusionados[-1][1]))
            else:
                fusionados.append((inicio, fin))
        return [
            HorarioOcupado(
                hora_inicio=inicio.strftime("%H:%M:00"), hora_fin=fin.strftime("%H:%M:00")
            )
            for inicio, fin in fusionados
        ]
