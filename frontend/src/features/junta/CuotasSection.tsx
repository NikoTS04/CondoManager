import type { FormEvent } from "react";
import { Coins } from "lucide-react";
import { MoneyAmount } from "@/components/domain/MoneyAmount";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { EmptyState, SkeletonList } from "@/components/ui/Feedback";
import { Field, Input } from "@/components/ui/Field";
import { calcularCuotaNormalizada } from "@/features/junta/calculos";
import type { PresupuestoAprobado } from "@/features/junta/PresupuestoMensual";
import type { ConsultaCuotas } from "./useCuotasPeriodo";
import type { Departamento } from "@/lib/api";

interface CuotasSectionProps {
  departamentos: Departamento[];
  periodo: string;
  presupuesto: PresupuestoAprobado | null;
  consulta: ConsultaCuotas;
  emitido: boolean;
  isAuditor: boolean;
  busy: boolean;
  onEmit: (event: FormEvent) => void;
  onActualizar: () => void;
}

export function CuotasSection({ departamentos, periodo, presupuesto, consulta, emitido, isAuditor, busy, onEmit, onActualizar }: CuotasSectionProps) {
  const listo = consulta.estado === "LISTO" && consulta.datos !== null;
  const moneda = consulta.datos?.moneda ?? presupuesto?.moneda ?? "PEN";
  const coeficientes = departamentos.map((d) => d.coeficiente);
  const titulo = emitido ? "Cuotas emitidas" : presupuesto?.tieneDetalle ? "Prorrateo aprobado" : "Estimación por alícuota";
  const filas = emitido ? (consulta.datos?.cuotas ?? []).map((c) => ({
    id: c.departamento_id, numero: c.departamento_numero, torre: c.edificio_nombre,
    coeficiente: c.coeficiente, monto: c.monto_total_exigible,
    pagado: c.monto_pagado, pendiente: c.monto_pendiente, estado: c.estado,
  })) : departamentos.map((d) => ({
    id: d.id, numero: d.numero, torre: d.edificio_nombre,
    coeficiente: d.coeficiente,
    monto: !presupuesto ? null : presupuesto.tieneDetalle
      ? consulta.proyeccion?.[d.id] ?? null
      : calcularCuotaNormalizada(presupuesto.montoTotal, d.coeficiente, coeficientes),
    pagado: null, pendiente: null, estado: null,
  }));

  return <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
    <Card>
      <CardHeader title="Distribución y emisión" description="Consulta el estado del periodo y los cargos registrados antes de emitir." />
      <CardBody className="space-y-4">
        {emitido && <Alert tone="success" title={`Cuotas de ${periodo} ya emitidas`}>
          {listo ? `${consulta.datos!.total_cuotas} cuotas registradas. ` : ""}Puedes consultar sus importes y estados.
          {consulta.datos?.fecha_emision && <p className="mt-1">Emisión: {new Date(consulta.datos.fecha_emision).toLocaleString("es-PE")}</p>}
        </Alert>}
        {!emitido && (presupuesto ? <Alert tone="success" title="Presupuesto aprobado">
          {periodo} · <MoneyAmount value={presupuesto.montoTotal} moneda={presupuesto.moneda} />
        </Alert> : <Alert tone="info" title="Consulta el presupuesto">
          Abre Presupuesto y consulta o aprueba el periodo antes de emitir cuotas.
        </Alert>)}
        {consulta.estado === "CARGANDO" && <p role="status">Consultando cuotas y estado de emisión…</p>}
        {consulta.estado === "ERROR" && <Alert tone="danger" title={emitido ? "No se pudieron actualizar las cuotas" : "No se pudo verificar el periodo"}
          action={<Button variant="secondary" onClick={onActualizar}>Reintentar consulta</Button>}>
          {consulta.error} {emitido ? "El periodo ya figura emitido. Reintenta la lectura de sus importes." : "La emisión permanecerá bloqueada hasta verificar el estado."}
        </Alert>}
        {!isAuditor && !emitido && <form onSubmit={onEmit} className="space-y-4">
          <Field label="Periodo a emitir"><Input value={periodo} readOnly /></Field>
          <Button type="submit" loading={busy} disabled={!presupuesto || !listo || busy}
            icon={<Coins className="h-4 w-4" aria-hidden="true" />}>Emitir cuotas</Button>
        </form>}
      </CardBody>
    </Card>
    <Card>
      <CardHeader title={titulo} description={emitido
        ? "Importes persistidos en PostgreSQL. El pagado y el pendiente se muestran por separado."
        : presupuesto?.tieneDetalle
          ? "Cargos individuales del snapshot aprobado; aún no son cuotas emitidas."
          : "Referencia normalizada entre las unidades activas. La emisión definitiva aplica el método configurado y cierra centavos."} />
      <CardBody>
        {!listo ? (consulta.estado === "CARGANDO"
          ? <SkeletonList rows={4} label="Consultando cuotas del periodo" />
          : <p className="text-sm text-muted">Los importes estarán disponibles al completar la consulta.</p>)
          : <>
            {consulta.errorProyeccion && <Alert tone="danger" title="Prorrateo no disponible">{consulta.errorProyeccion}</Alert>}
            {filas.length === 0 ? <EmptyState title="Sin cuotas en esta consulta" description="Revisa el periodo y la estructura del condominio." />
              : <div className="panel-registros" role="region" aria-label={titulo} tabIndex={0}>
                <table className="w-full min-w-[520px] text-sm">
                  <caption className="sr-only">Departamentos y {emitido ? "cuotas persistidas" : "proyección del periodo"}</caption>
                  <thead><tr className="border-b border-line text-left">
                    <th scope="col" className="p-3">Departamento</th>
                    <th scope="col" className="p-3 text-right">Alícuota</th>
                    <th scope="col" className="p-3 text-right">{emitido ? "Cuota exigible" : "Cuota proyectada"}</th>
                    {emitido && <><th scope="col" className="p-3 text-right">Pagado</th><th scope="col" className="p-3 text-right">Pendiente</th><th scope="col" className="p-3">Estado</th></>}
                  </tr></thead>
                  <tbody>{filas.map((fila) => <tr key={fila.id} className="border-b border-line">
                    <th scope="row" className="p-3 text-left">{fila.numero}<span className="block text-xs font-normal text-muted">{fila.torre}</span></th>
                    <td className="p-3 text-right tabular-nums">{fila.coeficiente} %</td>
                    <td className="p-3 text-right">{fila.monto != null ? <MoneyAmount value={fila.monto} moneda={moneda} /> : "—"}</td>
                    {emitido && <><td className="p-3 text-right"><MoneyAmount value={fila.pagado!} moneda={moneda} /></td>
                      <td className="p-3 text-right"><MoneyAmount value={fila.pendiente!} moneda={moneda} /></td><td className="p-3">{fila.estado}</td></>}
                  </tr>)}</tbody>
                </table>
              </div>}
          </>}
      </CardBody>
    </Card>
  </div>;
}
