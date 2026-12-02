"use client";

import { useEffect, useRef, useState } from "react";
import { PlusCircle, ShieldAlert, ArrowRight } from "lucide-react";
import { Field, Input, Select } from "@/components/ui/Field";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import { formatMoney } from "@/lib/money";
import { crearReserva, fetchDisponibilidad, fetchSolvencia, type AreaComun, type HorarioOcupado, type Solvencia } from "@/lib/api";

function getTodayLima(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function minutos(hora: string): number {
  const [h, m] = hora.split(":").map(Number);
  return h * 60 + m;
}

export function buscarConflictoHorario(
  horaInicio: string,
  horaFin: string,
  ocupados: HorarioOcupado[],
): HorarioOcupado | null {
  if (!horaInicio || !horaFin || horaFin <= horaInicio) return null;
  const inicioMin = minutos(horaInicio);
  const finMin = minutos(horaFin);
  return (
    ocupados.find((h) => inicioMin < minutos(h.hora_fin.slice(0, 5)) && finMin > minutos(h.hora_inicio.slice(0, 5))) ??
    null
  );
}

export interface ReservarAreaFormProps {
  revisionExterna?: number;
  areas: AreaComun[];
  condominioId?: string | null;
  departamentoId: string;
  estaEnMora: boolean;
  deudaVencida?: string;
  errorAreas?: string | null;
  onRetryAreas?: () => void;
  onSuccess?: () => void;
  onGoToPagos?: () => void;
  onSolvenciaActualizada?: (solvencia: Solvencia) => void;
}

export function ReservarAreaForm({
  revisionExterna = 0,
  areas,
  condominioId,
  departamentoId,
  estaEnMora: moraIndicada,
  deudaVencida: deudaIndicada,
  errorAreas,
  onRetryAreas,
  onSuccess,
  onGoToPagos,
  onSolvenciaActualizada,
}: ReservarAreaFormProps) {
  const [selectedAreaId, setSelectedAreaId] = useState<string>("");
  const [fechaReserva, setFechaReserva] = useState<string>("");
  const [horaInicio, setHoraInicio] = useState<string>("");
  const [horaFin, setHoraFin] = useState<string>("");
  const enCurso = useRef(false);
  const vigente = useRef(true);
  useEffect(() => { vigente.current = true; return () => { vigente.current = false; }; }, []);
  const [reservaError, setReservaError] = useState<string | null>(null);
  const [reservaSuccess, setReservaSuccess] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [ocupados, setOcupados] = useState<HorarioOcupado[]>([]);
  const [cargandoDisponibilidad, setCargandoDisponibilidad] = useState<boolean>(false);
  const [errorDisponibilidad, setErrorDisponibilidad] = useState<string | null>(null);
  const [revisionCalendario, setRevisionCalendario] = useState(0);
  const [solvencia, setSolvencia] = useState<Solvencia | null>(null);
  const [errorSolvencia, setErrorSolvencia] = useState<string | null>(null);
  const [revisionSolvencia, setRevisionSolvencia] = useState(0);
  const estaEnMora = solvencia ? !solvencia.habilitado_reservas : moraIndicada;
  const deudaVencida = solvencia?.saldo_vencido ?? deudaIndicada;

  useEffect(() => {
    let cancelado = false;
    setSolvencia(null);
    setErrorSolvencia(null);
    if (departamentoId) {
      void fetchSolvencia(departamentoId)
        .then((data) => {
          if (!cancelado) {
            setSolvencia(data);
            onSolvenciaActualizada?.(data);
          }
        })
        .catch(() => { if (!cancelado) setErrorSolvencia("No pudimos verificar la deuda del departamento."); });
    }
    return () => { cancelado = true; };
  }, [departamentoId, revisionSolvencia, moraIndicada, deudaIndicada, onSolvenciaActualizada]);

  const effectiveAreaId = areas.some((area) => area.id === selectedAreaId) ? selectedAreaId : "";
  const seleccionada = areas.find((area) => area.id === effectiveAreaId);
  const apertura = seleccionada?.hora_apertura ?? "00:00";
  const cierre = seleccionada?.hora_cierre ?? "23:59";
  const duracionMaxima = seleccionada?.tiempo_maximo_horas ?? 24;
  const horarioActual = useRef({ inicio: horaInicio, fin: horaFin });
  horarioActual.current = { inicio: horaInicio, fin: horaFin };

  useEffect(() => {
    if (!effectiveAreaId) return;
    const { inicio, fin } = horarioActual.current;
    if (!inicio || !fin || (inicio >= apertura && fin <= cierre && fin > inicio && minutos(fin) - minutos(inicio) <= duracionMaxima * 60)) return;
    setHoraInicio("");
    setHoraFin("");
  }, [effectiveAreaId, apertura, cierre, duracionMaxima]);

  useEffect(() => {
    let cancelled = false;
    setOcupados([]);
    setErrorDisponibilidad(null);
    if (effectiveAreaId && fechaReserva) {
      setCargandoDisponibilidad(true);
      void fetchDisponibilidad(effectiveAreaId, fechaReserva)
        .then((data) => { if (!cancelled) setOcupados(data); })
        .catch(() => { if (!cancelled) setErrorDisponibilidad("No pudimos consultar los horarios ocupados."); })
        .finally(() => { if (!cancelled) setCargandoDisponibilidad(false); });
    } else {
      setCargandoDisponibilidad(false);
    }
    return () => { cancelled = true; };
  }, [effectiveAreaId, fechaReserva, revisionCalendario, revisionExterna]);

  const conflictoHorario = buscarConflictoHorario(horaInicio, horaFin, ocupados);

  async function handleCrearReserva(e: React.FormEvent) {
    e.preventDefault();
    if (enCurso.current) return;
    setReservaError(null);
    setReservaSuccess(null);
    if (!departamentoId || !condominioId) {
      setReservaError("Selecciona una unidad autorizada y su condominio.");
      return;
    }

    if (estaEnMora) {
      setReservaError("No puedes reservar áreas comunes mientras mantengas cuotas vencidas.");
      return;
    }
    if (!solvencia || solvencia.departamento_id !== departamentoId) {
      setReservaError("Actualiza la solvencia antes de solicitar la reserva.");
      return;
    }

    if (!effectiveAreaId) {
      setReservaError("Selecciona un espacio común.");
      return;
    }
    if (!fechaReserva || !horaInicio || !horaFin) {
      setReservaError("Completa la fecha y el horario de tu reserva.");
      return;
    }
    if (horaInicio < apertura || horaFin > cierre || horaFin <= horaInicio || minutos(horaFin) - minutos(horaInicio) > duracionMaxima * 60) {
      setReservaError("Elige un turno dentro del horario y de la duración máxima del área.");
      return;
    }
    if (conflictoHorario) {
      setReservaError(
        `El horario seleccionado coincide con un turno ya ocupado (${conflictoHorario.hora_inicio.slice(0, 5)} – ${conflictoHorario.hora_fin.slice(0, 5)}). Elige otra hora disponible.`,
      );
      return;
    }

    enCurso.current = true;
    setIsSubmitting(true);
    try {
    const res = await crearReserva({
      condominio_id: condominioId,
      area_id: effectiveAreaId,
      departamento_id: departamentoId,
      fecha_reserva: fechaReserva,
      hora_inicio: horaInicio,
      hora_fin: horaFin,
    });

    if (!vigente.current) return;

    if (res.ok) {
      setRevisionCalendario((value) => value + 1);
      setReservaSuccess(`${seleccionada?.nombre || "Área común"} · ${fechaReserva} · ${horaInicio}–${horaFin}. Puedes consultar su horario y tarifa en Mis reservas.`);
      setSelectedAreaId("");
      setFechaReserva("");
      setHoraInicio("");
      setHoraFin("");
      setOcupados([]);
      setErrorDisponibilidad(null);
      if (onSuccess) onSuccess();
    } else {
      if (res.errorCode === "HORARIO_NO_DISPONIBLE") setRevisionCalendario((v) => v + 1);
      setReservaError(res.error || "No se pudo registrar la reserva. Inténtalo de nuevo.");
      setRevisionSolvencia((valor) => valor + 1);
    }
    } catch (error) {
      if (vigente.current) setReservaError(error instanceof Error ? error.message : "No pudimos confirmar la reserva. Actualiza Mis reservas antes de reintentar.");
    } finally {
      enCurso.current = false;
      if (vigente.current) setIsSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader
        title="Solicitar Turno"
        description="Elige el espacio común y el horario de tu reserva."
        icon={<PlusCircle className="h-5 w-5 text-brand-600" aria-hidden />}
      />

      <CardBody className="space-y-4">
        <div className="space-y-2">
          <Button type="button" size="sm" variant="secondary" onClick={() => setRevisionSolvencia((valor) => valor + 1)}>
            Actualizar solvencia
          </Button>
          {errorSolvencia && <Alert tone="danger">{errorSolvencia}</Alert>}
          {!solvencia && !errorSolvencia && <p role="status" className="text-sm text-muted">Verificando deuda persistida…</p>}
        </div>
        {errorAreas && (
          <Alert
            tone="danger"
            title="No pudimos cargar los espacios comunes"
            action={
              onRetryAreas ? (
                <Button variant="secondary" size="sm" onClick={onRetryAreas}>
                  Reintentar
                </Button>
              ) : undefined
            }
          >
            {errorAreas}
          </Alert>
        )}

        {reservaError && (
          <Alert tone="danger" title="No pudimos reservar" onDismiss={() => setReservaError(null)}>
            {reservaError}
          </Alert>
        )}

        {reservaSuccess && (
          <Alert tone="success" title="Reserva realizada" onDismiss={() => setReservaSuccess(null)}>
            {reservaSuccess}
          </Alert>
        )}

        <form onSubmit={handleCrearReserva} className="space-y-4">
          <fieldset disabled={isSubmitting} className="space-y-4">
          <Field label="Espacio Común" required>
            <Select
              value={effectiveAreaId}
              onChange={(e) => { setSelectedAreaId(e.target.value); setHoraInicio(""); setHoraFin(""); }}
              disabled={estaEnMora || areas.length === 0}
            >
              <option value="">Selecciona un espacio</option>
              {areas.length === 0 ? (
                <option value="">No hay espacios disponibles</option>
              ) : (
                areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.nombre} ({formatMoney(a.costo_reserva, a.moneda)})
                  </option>
                ))
              )}
            </Select>
          </Field>

          {seleccionada && <div className="rounded-lg border border-line bg-canvas p-3 text-sm" aria-label="Condiciones del área seleccionada">
            <p>{seleccionada.descripcion}</p>
            <p>Horario diario: {apertura}–{cierre} · Hora de Lima</p>
            <p>Máximo {duracionMaxima} horas por reserva · Aforo {seleccionada.aforo_maximo} personas</p>
            <p>Tarifa por turno: {formatMoney(seleccionada.costo_reserva, seleccionada.moneda)}</p>
            {seleccionada.edificio_nombre && <p>Uso exclusivo: {seleccionada.edificio_nombre}</p>}
          </div>}

          <Field label="Fecha de Reserva" required>
            <Input
              type="date"
              min={getTodayLima()}
              value={fechaReserva}
              onChange={(e) => setFechaReserva(e.target.value)}
              disabled={estaEnMora}
            />
          </Field>

          {cargandoDisponibilidad ? (
            <p role="status" className="text-xs text-muted">Consultando horarios ocupados…</p>
          ) : errorDisponibilidad ? (
            <Alert tone="warning">{errorDisponibilidad}</Alert>
          ) : ocupados.length > 0 ? (
            <div className="rounded-lg border border-warning-200 bg-warning-50 p-3 text-sm" aria-live="polite">
              <p className="font-medium text-warning-900">Horarios ya ocupados para esta fecha</p>
              <ul className="lista-acotada mt-1 space-y-0.5 text-warning-800" tabIndex={0} aria-label="Horarios ocupados">{ocupados.map((h) => <li key={`${h.hora_inicio}-${h.hora_fin}`}>
                {h.hora_inicio.slice(0, 5)} – {h.hora_fin.slice(0, 5)}
              </li>)}</ul>
            </div>
          ) : effectiveAreaId && fechaReserva ? (
            <p className="text-xs text-success-700" aria-live="polite">
              No hay reservas registradas para esta fecha; todo el horario de atención está disponible.
            </p>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Hora Inicio" required>
              <Input
                type="time"
                min={apertura}
                max={cierre}
                step={60}
                value={horaInicio}
                onChange={(e) => setHoraInicio(e.target.value)}
                disabled={estaEnMora}
              />
            </Field>

            <Field label="Hora Fin" required>
              <Input
                type="time"
                min={apertura}
                max={cierre}
                step={60}
                value={horaFin}
                onChange={(e) => setHoraFin(e.target.value)}
                disabled={estaEnMora}
              />
            </Field>
          </div>

          {conflictoHorario && !estaEnMora && (
            <Alert tone="warning" title="Horario no disponible">
              Tu selección ({horaInicio} – {horaFin}) se cruza con un turno ya reservado ({conflictoHorario.hora_inicio.slice(0, 5)} – {conflictoHorario.hora_fin.slice(0, 5)}). Elige otra hora para continuar.
            </Alert>
          )}

          <div className="pt-2">
            {estaEnMora ? (
              <div className="rounded-xl border border-danger-200 bg-danger-50 p-4 space-y-3">
                <div className="flex items-start gap-2.5">
                  <ShieldAlert className="h-5 w-5 text-danger-600 shrink-0 mt-0.5" aria-hidden />
                  <div className="space-y-1">
                    <p className="text-sm font-semibold text-danger-800">
                      Reserva bloqueada por mora
                    </p>
                    <p className="text-xs text-danger-700 leading-relaxed">
                      Tu departamento registra cuotas pendientes
                       {deudaVencida ? ` por ${formatMoney(deudaVencida, "PEN")}` : ""}. Un reporte en revisión no cancela esta deuda; debe aplicarse el pago aprobado.
                    </p>
                  </div>
                </div>

                {onGoToPagos && (
                  <Button
                    type="button"
                    variant="primary"
                    fullWidth
                    size="sm"
                    onClick={onGoToPagos}
                    icon={<ArrowRight className="h-4 w-4" aria-hidden />}
                  >
                    Ir a Reportar Pago
                  </Button>
                )}
              </div>
            ) : (
              <Button
                type="submit"
                variant="primary"
                fullWidth
                disabled={areas.length === 0 || !effectiveAreaId || !fechaReserva || !horaInicio || !horaFin || cargandoDisponibilidad || !!errorDisponibilidad || !solvencia || solvencia.departamento_id !== departamentoId || Boolean(conflictoHorario)}
                loading={isSubmitting}
                loadingText="Verificando disponibilidad…"
              >
                Confirmar Reserva
              </Button>
            )}
          </div>
          </fieldset>
        </form>
      </CardBody>
    </Card>
  );
}
