"use client";

import { useEffect, useRef, useState } from "react";
import { CreditCard, Send } from "lucide-react";
import { Field, Input, Select } from "@/components/ui/Field";
import { FileDropzone } from "@/components/ui/FileDropzone";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import { MoneyAmount } from "@/components/domain/MoneyAmount";
import { addMoney, compareMoney, isPositiveMoney, formatMoney } from "@/lib/money";
import { listarCuotasPendientes, listarCargosIncidencias, reportarPago, type CuotasPendientes, type CargoIncidencia, type ComprobantePago } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { SeleccionPago } from "./SeleccionPago";

function getTodayLima(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

export interface ReportarPagoFormProps {
  departamentoId: string;
  onSuccess?: () => void;
  comprobantesExistentes?: ComprobantePago[];
}

export function ReportarPagoForm({
  departamentoId,
  onSuccess,
}: ReportarPagoFormProps) {
  const [banco, setBanco] = useState<string>("YAPE");
  const [numeroOperacion, setNumeroOperacion] = useState<string>("");
  const [fechaOperacion, setFechaOperacion] = useState<string>(getTodayLima());
  const [voucherFile, setVoucherFile] = useState<File | null>(null);
  const [destino, setDestino] = useState<"CUOTAS" | "INCIDENCIAS">("CUOTAS");
  const [cargos, setCargos] = useState<CargoIncidencia[]>([]);
  const [cuotas, setCuotas] = useState<CuotasPendientes | null>(null);
  const [seleccionCuotas, setSeleccionCuotas] = useState<string[]>([]);
  const [errorCuotas, setErrorCuotas] = useState("");
  const [cargandoCuotas, setCargandoCuotas] = useState(true);
  const [completo, setCompleto] = useState(false);
  const enCurso = useRef(false);
  const vigente = useRef(true);
  const [seleccion, setSeleccion] = useState<string[]>([]);
  const [errorCargos, setErrorCargos] = useState("");
  const [cargandoCargos, setCargandoCargos] = useState(true);
  const [revisionCargos, setRevisionCargos] = useState(0);

  useEffect(() => {
    vigente.current = true;
    return () => { vigente.current = false; };
  }, []);

  useEffect(() => {
    const control = new AbortController();
    setSeleccion([]);
    setCargos([]);
    setErrorCargos("");
    setCargandoCargos(true);
    setCuotas(null);
    setSeleccionCuotas([]);
    setErrorCuotas("");
    setCargandoCuotas(true);
    setCompleto(false);
    if (!departamentoId) {
      setCargandoCuotas(false);
      setCargandoCargos(false);
      setErrorCuotas("Selecciona una unidad vinculada.");
      setErrorCargos("Selecciona una unidad vinculada.");
      return () => control.abort();
    }
    listarCuotasPendientes(departamentoId, control.signal)
      .then((data) => {
        if (data.departamento_id !== departamentoId) throw new Error("Unidad incorrecta");
        if (!control.signal.aborted) setCuotas(data);
      })
      .catch(() => { if (!control.signal.aborted) setErrorCuotas("No pudimos consultar tus cuotas pendientes."); })
      .finally(() => { if (!control.signal.aborted) setCargandoCuotas(false); });
    listarCargosIncidencias(departamentoId, control.signal)
      .then((lista) => { if (!control.signal.aborted) setCargos(lista); })
      .catch(() => { if (!control.signal.aborted) setErrorCargos("No pudimos consultar los cargos de incidencias."); })
      .finally(() => { if (!control.signal.aborted) setCargandoCargos(false); });
    return () => control.abort();
  }, [departamentoId, revisionCargos]);

  const pendientes = cargos.filter((c) => c.estado === "PENDIENTE");
  const monedaCargos = pendientes[0]?.moneda ?? cuotas?.moneda ?? "PEN";
  const monedasMixtas = pendientes.some((c) => c.moneda !== monedaCargos);
  const totalCargos = addMoney(...pendientes.map((c) => c.pendiente));
  const montoReportado = destino === "INCIDENCIAS"
    ? addMoney(...pendientes.filter((c) => seleccion.includes(c.id)).map((c) => c.pendiente))
    : addMoney(...(cuotas?.cuotas ?? []).filter((c) => seleccionCuotas.includes(c.cuota_id)).map((c) => c.monto_pagable));
  const moneda = destino === "INCIDENCIAS" ? monedaCargos : cuotas?.moneda ?? "PEN";
  const bloqueado = destino === "INCIDENCIAS"
    ? cargandoCargos || !!errorCargos || monedasMixtas || seleccion.length === 0
    : cargandoCuotas || !!errorCuotas || !cuotas || seleccionCuotas.length === 0;
  const items = destino === "INCIDENCIAS" ? pendientes.map((c) => ({
    id: c.id, concepto: c.concepto, detalle: `Incidencia ${c.incidencia_id.slice(0, 8)} · Pendiente`, importe: c.pendiente,
  })) : (cuotas?.cuotas ?? []).map((c) => ({
    id: c.cuota_id, concepto: c.concepto,
    detalle: `Vence ${formatDate(c.fecha_vencimiento)} · Pendiente ${formatMoney(c.monto_pendiente, moneda)}`,
    importe: c.monto_pagable,
  }));

  function cambiarSeleccion(ids: string[]) {
    setCompleto(ids.length > 0 && ids.length === items.length);
    if (destino === "CUOTAS") setSeleccionCuotas(ids); else setSeleccion(ids);
  }

  const [confirmOpen, setConfirmOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Estados de retroalimentación
  const [alertState, setAlertState] = useState<{
    tone: "success" | "warning" | "danger" | "info";
    title: string;
    message: string;
    code?: string;
  } | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{
    numeroOperacion?: string;
    monto?: string;
    fecha?: string;
    voucher?: string;
  }>({});

  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    setAlertState(null);
    if (!departamentoId) return;
    if (bloqueado) {
      setAlertState({ tone: "warning", title: "Selecciona los conceptos",
        message: "Consulta los cargos pendientes y elige al menos uno antes de reportar." });
      return;
    }
    const errors: typeof fieldErrors = {};

    const cleanOp = numeroOperacion.trim();
    if (!cleanOp) {
      errors.numeroOperacion = "Ingresa el número de operación bancaria.";
    }

    if (!isPositiveMoney(montoReportado) || compareMoney(montoReportado, "9999999999.99") > 0) {
      errors.monto = "Selecciona obligaciones por un importe válido dentro del límite del comprobante.";
    }
    if (destino === "INCIDENCIAS" && seleccion.length > 100) errors.monto = "Selecciona como máximo 100 cargos por comprobante.";

    if (!fechaOperacion) {
      errors.fecha = "Selecciona la fecha de la operación.";
    }
    if (!voucherFile) errors.voucher = "Adjunta el voucher de tu pago.";

    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    // La deduplicación autoritativa incluye fecha/monto y se hace en PostgreSQL.

    // Abre el diálogo de confirmación que repite el monto
    setConfirmOpen(true);
  }

  async function handleConfirmSubmit() {
    if (enCurso.current || bloqueado) return;
    enCurso.current = true;
    setIsSubmitting(true);
    setAlertState(null);

    try {
      if (!voucherFile) throw new Error("Adjunta el voucher de tu pago.");
      const res = await reportarPago({
        departamento_id: departamentoId,
        banco,
        numero_operacion: numeroOperacion.trim(),
        fecha_operacion: fechaOperacion,
        monto: montoReportado,
        ...(destino === "INCIDENCIAS" ? { cargos_incidencia_ids: seleccion } : {}),
        archivo_voucher: voucherFile,
      });

      if (!vigente.current) return;

      setConfirmOpen(false);

      if (res.ok) {
        setAlertState({
          tone: res.duplicado ? "info" : "success",
          title: res.duplicado ? "Comprobante en evaluación" : "Comprobante recibido",
          message: res.duplicado
            ? "El comprobante ya estaba registrado. Conservamos el mismo reporte sin duplicarlo."
            : "Recibimos tu comprobante en revisión. El reporte no cancela la deuda hasta su aprobación.",
        });
        setNumeroOperacion("");
        setFechaOperacion(getTodayLima());
        setVoucherFile(null);
        setRevisionCargos((n) => n + 1);
        if (onSuccess) onSuccess();
      } else {
        const err = res.errorCode || res.error || "";
        if (err.includes("VOUCHER_EN_EVALUACION")) {
          setAlertState({
            tone: "warning",
            title: "Comprobante en evaluación",
            message:
              "Este comprobante ya fue reportado y está en revisión por la junta directiva.",
            code: "VOUCHER_EN_EVALUACION",
          });
        } else if (err.includes("VOUCHER_YA_CONCILIADO")) {
          setAlertState({
            tone: "info",
            title: "Comprobante ya conciliado",
            message:
              "Este comprobante ya fue aprobado anteriormente. No necesitas reportarlo de nuevo.",
            code: "VOUCHER_YA_CONCILIADO",
          });
        } else {
          setAlertState({
            tone: "danger",
            title: "No pudimos registrar tu comprobante",
            message:
              res.error ||
              "Ocurrió un error inesperado al enviar el comprobante. Inténtalo de nuevo.",
          });
        }
      }
    } catch (error) {
      setConfirmOpen(false);
      setAlertState({ tone: "danger", title: "No pudimos enviar el comprobante", message: error instanceof Error ? error.message : "Comprueba la conexión e inténtalo de nuevo." });
    } finally {
      enCurso.current = false;
      if (vigente.current) setIsSubmitting(false);
    }
  }

  return (
    <>
      <Card>
        <CardHeader
          title="Reportar Comprobante"
          description="Selecciona lo que pagaste. El importe se calcula automáticamente; cada comprobante cubre un grupo."
          icon={<CreditCard className="h-5 w-5 text-brand-600" aria-hidden />}
        />

        <CardBody className="space-y-4">
          {alertState && (
            <Alert
              tone={alertState.tone}
              title={alertState.title}
              code={alertState.code}
              onDismiss={() => setAlertState(null)}
            >
              {alertState.message}
            </Alert>
          )}

          <section className="space-y-2 rounded-lg bg-canvas p-4" aria-label="Resumen de deuda">
            <h3 className="font-semibold">Todo lo que tienes por pagar</h3>
            <p className="text-sm">Cuotas de mantenimiento: {cargandoCuotas ? "Consultando…" : errorCuotas ? "Consulta no disponible" : formatMoney(cuotas?.total_pendiente, cuotas?.moneda)}</p>
            <p className="text-sm">Conceptos de incidencias: {cargandoCargos ? "Consultando…" : errorCargos || monedasMixtas ? "Consulta no disponible" : formatMoney(totalCargos, monedaCargos)}</p>
            {!cargandoCuotas && !cargandoCargos && !errorCuotas && !errorCargos && !monedasMixtas && cuotas && cuotas.moneda === monedaCargos &&
              <p className="font-semibold">Deuda total: {formatMoney(addMoney(cuotas.total_pendiente, totalCargos), cuotas.moneda)}</p>}
            {cuotas && cuotas.total_pagable !== cuotas.total_pendiente && <p className="text-xs text-muted">Cuotas pagables hoy: {formatMoney(cuotas.total_pagable, cuotas.moneda)}. Algunos componentes todavía no son imputables.</p>}
            <p className="text-xs text-muted">Los comprobantes en revisión no reducen esta deuda.</p>
          </section>
          <form onSubmit={handleFormSubmit}>
          <fieldset disabled={isSubmitting || confirmOpen} className="space-y-4">
            <Field label="Destino del comprobante">
              <Select value={destino} onChange={(e) => {
                setDestino(e.target.value as "CUOTAS" | "INCIDENCIAS");
                setSeleccion([]);
                setSeleccionCuotas([]);
                setCompleto(false);
                setFieldErrors({});
              }}>
                <option value="CUOTAS">Cuotas de mantenimiento</option>
                <option value="INCIDENCIAS">Conceptos de incidencias</option>
              </Select>
            </Field>
            {
              <fieldset className="space-y-3 rounded-lg border border-line p-3">
                <legend className="text-sm font-semibold">Elige las obligaciones que pagaste</legend>
                {(destino === "CUOTAS" ? cargandoCuotas : cargandoCargos) ? <p role="status">Cargando obligaciones…</p>
                  : (destino === "CUOTAS" ? errorCuotas : errorCargos || (monedasMixtas ? "No se pueden mezclar monedas en un comprobante." : "")) ?
                    <Alert tone="danger" action={<Button variant="secondary" onClick={() => setRevisionCargos((n) => n + 1)}>Reintentar</Button>}>{destino === "CUOTAS" ? errorCuotas : errorCargos || "No se pueden mezclar monedas."}</Alert>
                  : <SeleccionPago items={items} seleccion={destino === "CUOTAS" ? seleccionCuotas : seleccion}
                      onChange={cambiarSeleccion} moneda={moneda} completo={completo}
                      onModoChange={(todo) => { cambiarSeleccion(todo ? items.map((i) => i.id) : []); setCompleto(todo); }} />}
                <p className="font-semibold" aria-live="polite">Total seleccionado: {formatMoney(montoReportado, moneda)}</p>
                <p className="text-xs text-muted">{destino === "CUOTAS"
                  ? "La selección calcula el monto. Al aprobarse, el pago se aplica según la prelación: moras y cuotas más antiguas primero; no necesariamente a los periodos marcados."
                  : "El comprobante se aplicará solo a estos conceptos cuando Junta lo apruebe. No incluye cuotas."}</p>
                <Button variant="ghost" size="sm" onClick={() => setRevisionCargos((n) => n + 1)}>Actualizar deuda</Button>
              </fieldset>
            }
            <Field label="Canal o Banco de Pago" required>
              <Select value={banco} onChange={(e) => setBanco(e.target.value)}>
                <option value="YAPE">Yape</option>
                <option value="PLIN">Plin</option>
                <option value="BCP">BCP Transferencia / Depósito</option>
                <option value="INTERBANK">Interbank</option>
                <option value="BBVA">BBVA</option>
                <option value="SCOTIABANK">Scotiabank</option>
              </Select>
            </Field>

            <Field
              label="Número de Operación Bancaria"
              required
              hint="La operación, fecha e importe permiten detectar reportes duplicados."
              error={fieldErrors.numeroOperacion}
            >
              <Input
                type="text"
                placeholder="Ej. 0089214"
                minLength={1}
                maxLength={50}
                value={numeroOperacion}
                onChange={(e) => {
                  setNumeroOperacion(e.target.value);
                  if (fieldErrors.numeroOperacion) {
                    setFieldErrors((prev) => ({
                      ...prev,
                      numeroOperacion: undefined,
                    }));
                  }
                }}
              />
            </Field>

            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                label="Monto Pagado"
                required
                hint="Calculado desde tu selección; debe coincidir con tu transferencia."
                error={fieldErrors.monto}
              >
                <p className="py-2 font-semibold" aria-live="polite">{formatMoney(montoReportado, moneda)}</p>
              </Field>

              <Field
                label="Fecha de Operación"
                required
                error={fieldErrors.fecha}
              >
                <Input
                  type="date"
                  value={fechaOperacion}
                  onChange={(e) => {
                    setFechaOperacion(e.target.value);
                    if (fieldErrors.fecha) {
                      setFieldErrors((prev) => ({ ...prev, fecha: undefined }));
                    }
                  }}
                />
              </Field>
            </div>

            <FileDropzone
              label="Comprobante de Pago (Voucher)"
              required
              file={voucherFile}
              error={fieldErrors.voucher}
              onFileChange={setVoucherFile}
              maxSizeMb={5}
            />

            <Button
              type="submit"
              variant="primary"
              fullWidth
              disabled={bloqueado}
              icon={<Send className="h-4 w-4" aria-hidden />}
            >
              Reportar Pago
            </Button>
          </fieldset>
          </form>
        </CardBody>
      </Card>

      {/* Diálogo de Confirmación que repite el monto antes de enviar */}
      <ConfirmDialog
        open={confirmOpen}
        title="Confirmar reporte de pago"
        confirmLabel="Confirmar y enviar"
        loading={isSubmitting}
        onConfirm={handleConfirmSubmit}
        onCancel={() => { if (!enCurso.current) setConfirmOpen(false); }}
      >
        <p>
          Estás por reportar un comprobante de pago por{" "}
          <strong className="text-brand-700">
            <MoneyAmount value={montoReportado} moneda={moneda} />
          </strong>{" "}
          para la <strong>unidad seleccionada</strong> en{" "}
          <strong>{banco}</strong> con el número de operación{" "}
          <strong className="tabular-nums">{numeroOperacion}</strong>.
        </p>
        <p className="text-xs text-muted mt-2">
          La junta revisará el voucher y lo aplicará a {destino === "INCIDENCIAS" ? "los conceptos seleccionados" : "tus cuotas"}. ¿Deseas continuar?
        </p>
      </ConfirmDialog>
    </>
  );
}
