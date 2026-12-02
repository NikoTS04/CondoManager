"use client";

import { useEffect, useState } from "react";
import { CalendarDays, RefreshCw } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/Field";
import { EmptyState, SkeletonList } from "@/components/ui/Feedback";
import { formatDate, formatHora } from "@/lib/format";
import { fetchAgendaReservas, type AreaComun, type ReservaAgendaItem } from "@/lib/api";

function getTodayLima(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

export interface ListaAgendaAmbientesProps {
  items: ReservaAgendaItem[];
}

export function ListaAgendaAmbientes({ items }: ListaAgendaAmbientesProps) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={CalendarDays}
        title="Sin horarios ocupados en este rango"
        description="No hay reservas ni bloqueos registrados para los filtros seleccionados."
      />
    );
  }
  return (
    <div
      className="panel-registros divide-y divide-line"
      role="region"
      aria-label="Agenda compartida de espacios comunes"
      tabIndex={0}
    >
      {items.map((item) => (
        <div
          key={`${item.area_id}-${item.fecha_reserva}-${item.hora_inicio}-${item.hora_fin}-${item.tipo}`}
          className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-sm first:pt-0 last:pb-0"
        >
          <div className="space-y-0.5">
            <p className="font-semibold text-ink">{item.area_nombre}</p>
            <p className="text-xs text-muted">
              {formatDate(item.fecha_reserva)} · {formatHora(item.hora_inicio)} a{" "}
              {formatHora(item.hora_fin)} (hora de Lima)
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {item.tipo === "BLOQUEO" ? (
              <Badge tone="neutral">Mantenimiento</Badge>
            ) : item.es_propia ? (
              <Badge tone="info">Tu reserva</Badge>
            ) : (
              <Badge tone="warning">Reservado</Badge>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export interface AgendaAmbientesProps {
  areas: AreaComun[];
  condominioId?: string | null;
  revisionExterna?: number;
}

export function AgendaAmbientes({
  areas,
  condominioId,
  revisionExterna = 0,
}: AgendaAmbientesProps) {
  const [filtroAreaId, setFiltroAreaId] = useState("");
  const [filtroFecha, setFiltroFecha] = useState("");
  const [items, setItems] = useState<ReservaAgendaItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revisionLocal, setRevisionLocal] = useState(0);

  const areaSeleccionada = areas.some((a) => a.id === filtroAreaId) ? filtroAreaId : "";

  useEffect(() => {
    let cancelado = false;
    if (!condominioId) {
      setItems([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    void fetchAgendaReservas({
      areaId: areaSeleccionada || undefined,
      fechaDesde: filtroFecha || undefined,
      fechaHasta: filtroFecha || undefined,
      condominioId,
    })
      .then((data) => {
        if (!cancelado) setItems(data);
      })
      .catch(() => {
        if (!cancelado) {
          setItems([]);
          setError("No pudimos cargar las reservas programadas del condominio.");
        }
      })
      .finally(() => {
        if (!cancelado) setLoading(false);
      });
    return () => {
      cancelado = true;
    };
  }, [areaSeleccionada, filtroFecha, condominioId, revisionExterna, revisionLocal]);

  return (
    <Card>
      <CardHeader
        title="Reservas programadas del condominio"
        description="Horarios ya reservados o en mantenimiento por todos los residentes (próximos 30 días), sin exponer datos privados."
        icon={<CalendarDays className="h-5 w-5 text-brand-600" aria-hidden />}
      />
      <CardBody className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3 sm:items-end">
          <Field label="Filtrar por espacio">
            <Select
              value={areaSeleccionada}
              onChange={(e) => setFiltroAreaId(e.target.value)}
              disabled={areas.length === 0}
            >
              <option value="">Todos los espacios</option>
              {areas.map((area) => (
                <option key={area.id} value={area.id}>
                  {area.nombre}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Filtrar por fecha">
            <Input
              type="date"
              min={getTodayLima()}
              value={filtroFecha}
              onChange={(e) => setFiltroFecha(e.target.value)}
            />
          </Field>

          <div className="flex flex-wrap gap-2">
            {filtroFecha && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setFiltroFecha("")}
              >
                Ver próximos 30 días
              </Button>
            )}
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setRevisionLocal((v) => v + 1)}
              disabled={loading}
              icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden />}
            >
              Actualizar agenda
            </Button>
          </div>
        </div>

        {loading ? (
          <SkeletonList rows={3} label="Cargando agenda compartida de espacios…" />
        ) : error ? (
          <Alert
            tone="danger"
            title="Agenda temporalmente no disponible"
            action={
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setRevisionLocal((v) => v + 1)}
              >
                Reintentar
              </Button>
            }
          >
            {error}
          </Alert>
        ) : (
          <ListaAgendaAmbientes items={items} />
        )}
      </CardBody>
    </Card>
  );
}
