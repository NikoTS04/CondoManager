"use client";

import { useEffect, useId, useRef, useState } from "react";
import { CheckCircle2, CreditCard, Send } from "lucide-react";
import { Field, Input, Select } from "@/components/ui/Field";
import { FileDropzone } from "@/components/ui/FileDropzone";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Alert";
import { addMoney, compareMoney, formatMoney, isPositiveMoney } from "@/lib/money";
import {
  pagarEnLinea, reportarPago, type ComprobantePago, type CoberturaPago,
  type DatosReportePago, type ResultadoReportePago,
} from "@/lib/api";
import { formatDate } from "@/lib/format";
import { SeleccionPago, type ObligacionPago } from "./SeleccionPago";
import { VoucherPagoPreview } from "./VoucherPagoPreview";
import { useDatosPago } from "./useDatosPago";

function hoyLima() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Lima", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}

type Grupo = CoberturaPago["tipo"];
type Aviso = { tone: "success" | "info" | "warning" | "danger"; title: string; message: string; code?: string };
const GRUPOS: Record<Grupo, string> = { CUOTAS: "Cuotas de mantenimiento", INCIDENCIAS: "Conceptos de incidencias", RESERVAS: "Pagos de reservas" };

export interface ReportarPagoFormProps {
  departamentoId: string;
  onSuccess?: () => void;
  comprobantesExistentes?: ComprobantePago[];
}

export function ReportarPagoForm({ departamentoId, onSuccess, comprobantesExistentes = [] }: ReportarPagoFormProps) {
  const { datos, cargando, recargar, bloquear } = useDatosPago(departamentoId);
  const [destino, setDestino] = useState<Grupo>("CUOTAS");
  const [metodo, setMetodo] = useState<"MANUAL" | "EN_LINEA">("MANUAL");
  const [seleccion, setSeleccion] = useState<string[]>([]);
  const [banco, setBanco] = useState("");
  const [numeroOperacion, setNumeroOperacion] = useState("");
  const [fechaOperacion, setFechaOperacion] = useState("");
  const [voucher, setVoucher] = useState<File | null>(null);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [errores, setErrores] = useState<{ operacion?: string; voucher?: string }>({});
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [recibo, setRecibo] = useState<{ monto: string; banco: string; operacion: string; estado: string } | null>(null);
  const enCurso = useRef(false);
  const vigente = useRef(true);
  const intento = useRef<{ firma: string; clave: string } | null>(null);
  const coberturaAnterior = useRef<string | null>(null);
  const checkoutId = useId();

  useEffect(() => { vigente.current = true; return () => { vigente.current = false; }; }, []);

  const claveCobertura = datos.coberturas.map((c) => `${c.comprobante_id}:${c.estado}:${c.obligacion_id}`).sort().join("|");
  useEffect(() => {
    if (cargando || datos.errores.cobertura) return;
    if (coberturaAnterior.current !== null && coberturaAnterior.current !== claveCobertura) onSuccess?.();
    coberturaAnterior.current = claveCobertura;
  }, [claveCobertura, cargando, datos.errores.cobertura, onSuccess]);

  const canal = datos.canales.find((c) => c.codigo === banco);
  const moneda = destino === "INCIDENCIAS" ? datos.cargos[0]?.moneda ?? datos.cuotas?.moneda ?? "PEN"
    : destino === "RESERVAS" ? datos.reservas[0]?.moneda ?? datos.cuotas?.moneda ?? "PEN"
    : datos.cuotas?.moneda ?? "PEN";
  const errorGrupo = destino === "CUOTAS" ? datos.errores.cuotas : destino === "INCIDENCIAS" ? datos.errores.cargos : datos.errores.reservas;
  const errorGlobal = datos.errores.cobertura || datos.errores.canales;
  const coberturas = datos.coberturas.filter((c) => c.tipo === destino);
  const bloqueoDe = (id: string) => coberturas.find((c) => destino === "CUOTAS" || c.obligacion_id === id);
  const estadoDe = (id: string) => {
    const bloqueo = bloqueoDe(id);
    return bloqueo?.conflicto ? "Reportes superpuestos · requiere revisión de Junta"
      : bloqueo?.estado === "OBSERVADO" ? "Requiere subsanación del comprobante"
      : bloqueo ? "Esperando aprobación de Junta" : undefined;
  };
  const items: ObligacionPago[] = destino === "CUOTAS" ? (datos.cuotas?.cuotas ?? []).map((c) => ({
    id: c.cuota_id, concepto: c.concepto, detalle: `Vence ${formatDate(c.fecha_vencimiento)}`,
    importe: c.monto_pagable, bloqueado: !!bloqueoDe(c.cuota_id), estadoPago: estadoDe(c.cuota_id),
  })) : destino === "INCIDENCIAS" ? datos.cargos.map((c) => ({
    id: c.id, concepto: c.concepto, detalle: `Incidencia ${c.incidencia_id.slice(0, 8)}`,
    importe: c.estado === "PAGADO" ? c.monto : c.pendiente,
    bloqueado: c.estado === "PAGADO" || !!bloqueoDe(c.id),
    estadoPago: c.estado === "PAGADO" ? "Pagado" : estadoDe(c.id),
  })) : datos.reservas.map((r) => ({
    id: r.reserva_id, concepto: r.concepto,
    detalle: `${formatDate(r.fecha_reserva)} · ${r.hora_inicio.slice(0, 5)} a ${r.hora_fin.slice(0, 5)}`,
    importe: r.pendiente, bloqueado: !!bloqueoDe(r.reserva_id), estadoPago: estadoDe(r.reserva_id),
  }));
  const disponibles = items.filter((i) => !i.bloqueado && isPositiveMoney(i.importe));
  const elegidos = disponibles.filter((i) => seleccion.includes(i.id));
  const monto = addMoney(...elegidos.map((i) => i.importe));
  const monedasMixtas = destino === "INCIDENCIAS" ? datos.cargos.some((c) => c.moneda !== moneda)
    : destino === "RESERVAS" && datos.reservas.some((r) => r.moneda !== moneda);
  const bloqueado = cargando || !!errorGrupo || !!errorGlobal || monedasMixtas || elegidos.length === 0;
  const yaPagado = !cargando && !errorGrupo && !errorGlobal && items.length === 0 && comprobantesExistentes.some((c) =>
    c.departamento_id === departamentoId && c.estado === "APROBADO" &&
    (destino === "RESERVAS" ? !!c.reserva_ids?.length : destino === "INCIDENCIAS" ? !!c.cargos_incidencia_ids?.length : !c.reserva_ids?.length && !c.cargos_incidencia_ids?.length));

  function limpiar() {
    setBanco(""); setNumeroOperacion(""); setFechaOperacion(""); setVoucher(null);
    setSeleccion([]); setErrores({});
  }

  function verificarFormulario(manual: boolean) {
    setAviso(null);
    if (bloqueado || !isPositiveMoney(monto) || compareMoney(monto, "9999999999.99") > 0 || elegidos.length > 100) {
      setAviso({ tone: "warning", title: "Revisa tu selección", message: "Selecciona obligaciones disponibles y actualiza los pagos en revisión antes de continuar." });
      return false;
    }
    if (!canal || !fechaOperacion) return false;
    const nuevos: typeof errores = {};
    if (manual && !new RegExp(canal.patron).test(numeroOperacion.trim())) nuevos.operacion = canal.ayuda;
    if (manual && !voucher) nuevos.voucher = "Adjunta el voucher de tu pago.";
    setErrores(nuevos);
    return Object.keys(nuevos).length === 0;
  }

  function body(): Omit<DatosReportePago, "numero_operacion"> {
    return { departamento_id: departamentoId, banco, fecha_operacion: fechaOperacion, monto,
      ...(destino === "INCIDENCIAS" ? { cargos_incidencia_ids: elegidos.map((i) => i.id).sort() } : {}),
      ...(destino === "RESERVAS" ? { reserva_ids: elegidos.map((i) => i.id).sort() } : {}),
    };
  }

  function aceptar(resultado: ResultadoReportePago) {
    const estado = resultado.estado ?? "EN_REVISION";
    if (resultado.comprobanteId && (estado === "EN_REVISION" || estado === "OBSERVADO")) {
      bloquear((destino === "CUOTAS" ? [departamentoId] : elegidos.map((i) => i.id)).map((id) => ({
        tipo: destino, obligacion_id: id, comprobante_id: resultado.comprobanteId!, estado, conflicto: false,
      })));
    }
    setAviso({ tone: "success", title: estado === "APROBADO" ? "Pago confirmado" : "Pago registrado", message: estado === "APROBADO" ? "El pago fue confirmado automáticamente y ya se aplicó a tu deuda." : "Esperando aprobación de Junta. Las obligaciones reportadas quedan bloqueadas para otro pago." });
    limpiar();
    onSuccess?.();
  }

  async function enviar(enLinea: boolean) {
    if (enCurso.current || !verificarFormulario(!enLinea)) return;
    enCurso.current = true;
    setEnviando(true);
    try {
      const payload = body();
      let resultado: ResultadoReportePago;
      if (enLinea) {
        const firma = JSON.stringify(payload);
        if (intento.current?.firma !== firma) {
          const anterior = sessionStorage.getItem(`condo_checkout_${departamentoId}`);
          const guardado = anterior ? JSON.parse(anterior) : null;
          intento.current = guardado?.firma === firma && typeof guardado.clave === "string"
            ? guardado : { firma, clave: crypto.randomUUID() };
          sessionStorage.setItem(`condo_checkout_${departamentoId}`, JSON.stringify(intento.current));
        }
        resultado = await pagarEnLinea(payload, intento.current!.clave);
      } else {
        resultado = await reportarPago({ ...payload, numero_operacion: numeroOperacion.trim(), archivo_voucher: voucher! });
      }
      if (!vigente.current) return;
      setConfirmOpen(false);
      if (resultado.ok) {
        if (enLinea) {
          setRecibo({ monto, banco: canal?.nombre || banco, operacion: resultado.numeroOperacion || "", estado: resultado.estado || "EN_REVISION" });
          sessionStorage.removeItem(`condo_checkout_${departamentoId}`);
          intento.current = null;
        }
        aceptar(resultado);
      } else {
        setAviso({ tone: resultado.errorCode === "PAGO_PENDIENTE_REVISION" ? "info" : "danger",
          title: resultado.errorCode === "PAGO_PENDIENTE_REVISION" ? "Esperando aprobación de Junta" : "No pudimos registrar tu comprobante",
          message: (resultado.error || "Actualiza el estado e inténtalo de nuevo.") + (resultado.incierto ? " Consultaremos el historial; el reintento conserva la misma solicitud." : ""), code: resultado.errorCode });
      }
      await recargar();
    } catch (error) {
      if (vigente.current) {
        setConfirmOpen(false);
        setAviso({ tone: "danger", title: "No pudimos registrar tu comprobante", message: error instanceof Error ? error.message : "Comprueba la conexión." });
        await recargar();
      }
    } finally {
      enCurso.current = false;
      if (vigente.current) setEnviando(false);
    }
  }

  const alerta = aviso && <Alert tone={aviso.tone} title={aviso.title} code={aviso.code}>{aviso.message}</Alert>;
  const selectorCanal = <Field label="Canal o Banco de Pago" required>
    <Select value={banco} onChange={(e) => { setBanco(e.target.value); setNumeroOperacion(""); setErrores({}); }}>
      <option value="">Selecciona un canal</option>
      {datos.canales.map((c) => <option key={c.codigo} value={c.codigo}>{c.nombre}</option>)}
    </Select>
  </Field>;

  return <>
    <Card>
      <CardHeader title="Realizar o reportar un pago" description="Elige tus obligaciones y el método de pago. Cada comprobante cubre un grupo." icon={<CreditCard className="h-5 w-5 text-brand-600" aria-hidden />} />
      <CardBody className="space-y-4">
        {!checkoutOpen && alerta}
        <section className="space-y-2 rounded-lg bg-canvas p-4" aria-label="Resumen de deuda">
          <h3 className="font-semibold">Todo lo que tienes por pagar</h3>
          <p className="text-sm">Cuotas de mantenimiento: {cargando ? "Consultando…" : datos.errores.cuotas ? "Consulta no disponible" : formatMoney(datos.cuotas?.total_pendiente, datos.cuotas?.moneda)}</p>
          <p className="text-sm">Conceptos de incidencias: {cargando ? "Consultando…" : datos.errores.cargos ? "Consulta no disponible" : formatMoney(addMoney(...datos.cargos.map((c) => c.pendiente)), datos.cargos[0]?.moneda || datos.cuotas?.moneda)}</p>
          <p className="text-sm">Pagos de reservas: {cargando ? "Consultando…" : datos.errores.reservas ? "Consulta no disponible" : formatMoney(addMoney(...datos.reservas.map((r) => r.pendiente)), datos.reservas[0]?.moneda || datos.cuotas?.moneda)}</p>
          {!cargando && !Object.keys(datos.errores).length && datos.cuotas && datos.cargos.every((c) => c.moneda === datos.cuotas!.moneda) && datos.reservas.every((r) => r.moneda === datos.cuotas!.moneda) && <p className="font-semibold">Deuda total: {formatMoney(addMoney(datos.cuotas.total_pendiente, ...datos.cargos.map((c) => c.pendiente), ...datos.reservas.map((r) => r.pendiente)), datos.cuotas.moneda)}</p>}
          <p className="text-xs text-muted">Los comprobantes en revisión no reducen la deuda y bloquean otro pago de las obligaciones cubiertas.</p>
        </section>
        <form onSubmit={(e) => { e.preventDefault(); if (verificarFormulario(true)) setConfirmOpen(true); }}>
          <fieldset disabled={enviando || confirmOpen || checkoutOpen} className="space-y-4">
            <fieldset className="space-y-2">
              <legend className="mb-2 text-sm font-semibold">Método de pago</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                {([['MANUAL', 'Reportar pago', 'Adjunta el voucher de tu transferencia.'], ['EN_LINEA', 'Pagar en línea', 'Continúa en una ventana de pago.']] as const).map(([valor, titulo, descripcion]) => <label key={valor} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${metodo === valor ? 'border-brand-500 bg-brand-50' : 'border-line'}`}>
                  <input type="radio" name="metodo-pago" value={valor} checked={metodo === valor} className="mt-1 accent-brand-600" onChange={() => { setMetodo(valor); setBanco(""); setNumeroOperacion(""); setFechaOperacion(""); setErrores({}); setAviso(null); }} />
                  <span><span className="block text-sm font-semibold">{titulo}</span><span className="block text-xs text-muted">{descripcion}</span></span>
                </label>)}
              </div>
            </fieldset>
            <Field label="Destino del comprobante">
              <Select value={destino} onChange={(e) => { setDestino(e.target.value as Grupo); setSeleccion([]); setErrores({}); }}>
                {Object.entries(GRUPOS).map(([valor, nombre]) => <option value={valor} key={valor}>{nombre}</option>)}
              </Select>
            </Field>
            {errorGlobal && <Alert tone="danger" action={<Button onClick={() => void recargar()} variant="secondary">Reintentar</Button>}>{errorGlobal}</Alert>}
            {coberturas.length > 0 && <Alert tone="info" title={coberturas.some((c) => c.estado === "OBSERVADO") ? "Hay un comprobante que requiere subsanación" : "Esperando aprobación de Junta"}>
              {destino === "CUOTAS" ? "Tienes un pago de mantenimiento esperando revisión. Este grupo está bloqueado hasta la decisión de Junta." : "Las obligaciones indicadas ya tienen un reporte. Puedes pagar otros conceptos disponibles."}
              <a href={`#comprobante-${coberturas[0].comprobante_id}`} className="mt-2 block font-semibold underline">Consultar comprobante</a>
            </Alert>}
            {yaPagado && <Alert tone="success" title="Pagado">Este grupo no tiene obligaciones pendientes. Consulta el detalle en tus comprobantes.</Alert>}
            <fieldset className="space-y-3 rounded-lg border border-line p-3">
              <legend className="text-sm font-semibold">Elige las obligaciones a pagar</legend>
              {cargando ? <p role="status">Cargando obligaciones…</p> : errorGrupo ? <Alert tone="danger" action={<Button onClick={() => void recargar()} variant="secondary">Reintentar</Button>}>{errorGrupo}</Alert>
                : <SeleccionPago items={items} seleccion={elegidos.map((i) => i.id)} onChange={setSeleccion} moneda={moneda}
                    completo={disponibles.length > 0 && elegidos.length === disponibles.length}
                    onModoChange={(todo) => setSeleccion(todo ? disponibles.map((i) => i.id) : [])} />}
              <p className="font-semibold" aria-live="polite">Total seleccionado: {formatMoney(monto, moneda)}</p>
              <p className="text-xs text-muted">{destino === "CUOTAS" ? "Al aprobarse se aplica según la prelación de moras y cuotas más antiguas." : "Se aplicará solo a los conceptos seleccionados cuando Junta lo apruebe."}</p>
              <Button variant="ghost" size="sm" onClick={() => void recargar()}>Actualizar deuda</Button>
            </fieldset>
            {metodo === "MANUAL" ? <>
              {selectorCanal}
              <Field label="Número de Operación Bancaria" required hint={canal?.ayuda || "Elige un canal para conocer la longitud del código."} error={errores.operacion}>
                <Input type="text" inputMode="numeric" autoComplete="off" required disabled={!canal} pattern={canal?.patron}
                  minLength={canal ? Math.min(...canal.longitudes) : undefined} maxLength={canal ? Math.max(...canal.longitudes) : 50}
                  value={numeroOperacion} onChange={(e) => setNumeroOperacion(e.target.value)} placeholder={canal ? "0".repeat(canal.longitudes[0] - 1) + "1" : "Número de operación"} />
              </Field>
              <Field label="Fecha de Operación" required><Input type="date" required max={hoyLima()} value={fechaOperacion} onChange={(e) => setFechaOperacion(e.target.value)} /></Field>
              <FileDropzone label="Comprobante de Pago (Voucher)" required file={voucher} error={errores.voucher} onFileChange={setVoucher} maxSizeMb={5} />
              <Button type="submit" fullWidth disabled={bloqueado} icon={<Send className="h-4 w-4" aria-hidden />}>Reportar Pago</Button>
            </> : <Button fullWidth disabled={bloqueado} onClick={() => { setFechaOperacion(hoyLima()); setRecibo(null); setAviso(null); setCheckoutOpen(true); }}>Continuar al pago</Button>}
          </fieldset>
        </form>
      </CardBody>
    </Card>

    <ConfirmDialog open={confirmOpen} title="Confirmar reporte de pago" confirmLabel="Confirmar y enviar" loading={enviando}
      onConfirm={() => void enviar(false)} onCancel={() => { if (!enCurso.current) setConfirmOpen(false); }}>
      <p>Vas a reportar <strong>{formatMoney(monto, moneda)}</strong> por <strong>{GRUPOS[destino]}</strong> en {canal?.nombre} con operación <strong>{numeroOperacion}</strong>.</p>
      <p>El comprobante quedará esperando aprobación de Junta.</p>
    </ConfirmDialog>

    <Dialog open={checkoutOpen} onClose={() => { if (!enCurso.current) setCheckoutOpen(false); }} dismissible={!enviando}
      title={recibo ? "Pago registrado" : "Pagar en línea"} description={recibo ? "Consulta el seguimiento en Tus comprobantes." : "Revisa el resumen y elige tu canal de pago."}
      className="max-h-[90dvh] overflow-y-auto">
      {!checkoutOpen ? null : recibo ? <section className="space-y-4" role="status">
        <CheckCircle2 className="h-10 w-10 text-success-600" aria-hidden />
        <p className="text-2xl font-semibold tabular-nums">{formatMoney(recibo.monto, moneda)}</p>
        <p>{recibo.banco} · Operación <strong>{recibo.operacion}</strong></p>
        <Alert tone={recibo.estado === "APROBADO" ? "success" : "info"} title={recibo.estado === "APROBADO" ? "Pago confirmado automáticamente" : recibo.estado === "OBSERVADO" ? "Requiere subsanación" : recibo.estado === "RECHAZADO" ? "Pago rechazado" : "Esperando aprobación de Junta"}>
          {recibo.estado === "APROBADO"
            ? "El pago fue acreditado automáticamente sin requerir revisión manual. Puedes consultar tu constancia en el historial."
            : "La recepción del comprobante y su revisión se consultan en el historial."}
        </Alert>
        <Button fullWidth onClick={() => setCheckoutOpen(false)}>Entendido</Button>
      </section> : <form id={checkoutId} className="space-y-4" onSubmit={(e) => { e.preventDefault(); void enviar(true); }}>
        {alerta}
        <div className="rounded-lg bg-canvas p-3 text-sm">
          <p className="font-semibold">{GRUPOS[destino]}</p>
          <ul className="mt-2 max-h-36 space-y-1 overflow-y-auto">{elegidos.map((i) => <li key={i.id}>{i.concepto} · {formatMoney(i.importe, moneda)}</li>)}</ul>
          <p className="mt-3 text-lg font-semibold">Total: {formatMoney(monto, moneda)}</p>
        </div>
        <fieldset disabled={enviando} className="space-y-4">
          {selectorCanal}
          <p className="text-xs text-muted">La operación se generará con {canal?.longitudes.join(" o ") || "la cantidad de"} dígitos del canal elegido.</p>
          <VoucherPagoPreview banco={canal?.nombre || ""} monto={monto} moneda={moneda} />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCheckoutOpen(false)}>Cancelar</Button>
            <Button type="submit" disabled={bloqueado || !canal} loading={enviando} loadingText="Registrando pago…">Confirmar pago</Button>
          </div>
        </fieldset>
      </form>}
    </Dialog>
  </>;
}
