"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { MoneyAmount } from "@/components/domain/MoneyAmount";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, CardFooter } from "@/components/ui/Card";
import { SkeletonList } from "@/components/ui/Feedback";
import { Field, Input } from "@/components/ui/Field";
import { consultarDashboard, type DashboardResumen } from "@/lib/api";
import type { JuntaSection } from "@/features/junta/JuntaNav";

function mesLima() {
  const partes = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima", year: "numeric", month: "2-digit",
  }).formatToParts(new Date());
  return `${partes.find((p) => p.type === "year")?.value}-${partes.find((p) => p.type === "month")?.value}`;
}

interface ResumenSectionProps {
  cid: string;
  onNavigate: (section: JuntaSection, periodo?: string) => void;
}

export function ResumenSection({ cid, onNavigate }: ResumenSectionProps) {
  const [periodo, setPeriodo] = useState(mesLima);
  const [datos, setDatos] = useState<DashboardResumen | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setDatos(null); setError(null);
    if (!periodo) {
      setError("Selecciona un periodo para consultar el resumen.");
      setCargando(false);
      return () => abort.abort();
    }
    setCargando(true);
    consultarDashboard(cid, periodo, abort.signal).then((resumen) => {
      if (!abort.signal.aborted) setDatos(resumen);
    }).catch((e: unknown) => {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo cargar el resumen.");
    }).finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [cid, periodo, revision]);
  const kpi = datos?.indicadores;
  const cierre = datos?.ultimo_cierre;

  return <div className="space-y-6" aria-busy={cargando}>
    <div className="flex flex-wrap items-end justify-between gap-4">
      <Field label="Periodo financiero" required hint="Los ingresos y egresos corresponden a este mes.">
        <Input type="month" value={periodo} max={mesLima()} onChange={(e) => setPeriodo(e.target.value)} />
      </Field>
      <Button variant="secondary" loading={cargando} icon={<RefreshCw className="h-4 w-4" aria-hidden />}
        onClick={() => setRevision((v) => v + 1)}>Actualizar resumen</Button>
    </div>
    {error && <Alert tone="danger" title="Resumen no disponible"
      action={<Button variant="secondary" onClick={() => setRevision((v) => v + 1)}>Reintentar</Button>}>{error}</Alert>}
    {cargando && <SkeletonList rows={4} label="Cargando indicadores y pendientes…" />}
    {datos && kpi && <>
      <Card>
        <CardHeader title={`Situación financiera · ${kpi.periodo}`}
          description={`Movimientos al ${kpi.fecha_corte}. Actualizado ${new Intl.DateTimeFormat("es-PE", {
            timeZone: "America/Lima", dateStyle: "short", timeStyle: "short",
          }).format(new Date(kpi.generado_en))} (Lima).`}
          actions={<Button variant="secondary" onClick={() => onNavigate("reportes")}>Ver reportes</Button>} />
        <CardBody className="space-y-6">
          <dl className="grid gap-6 sm:grid-cols-3">
            {[
              ["Recaudación del periodo", kpi.ingresos],
              ["Egresos netos", kpi.egresos],
              ["Flujo de caja neto", kpi.flujo_neto],
            ].map(([titulo, valor]) => <div key={titulo}>
              <dt className="text-sm text-muted">{titulo}</dt>
              <dd className="mt-2"><MoneyAmount value={valor} moneda={kpi.moneda as "PEN" | "USD"} className="text-2xl font-semibold tabular-nums" /></dd>
            </div>)}
          </dl>
          <div className="border-t border-line pt-5">
            <h3 className="font-semibold">Saldos y cobranza</h3>
            <p className="mt-1 text-sm text-muted">Caja al {kpi.fecha_corte}; deuda, morosidad y reserva actuales al {kpi.fecha_deuda}.</p>
            <dl className="mt-4 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
              <div><dt className="text-sm text-muted">Saldo de caja al corte</dt><dd className="mt-1 font-semibold"><MoneyAmount value={kpi.saldo_caja} moneda={kpi.moneda as "PEN" | "USD"} /></dd></div>
              <div><dt className="text-sm text-muted">Deuda vencida actual</dt><dd className="mt-1 font-semibold"><MoneyAmount value={kpi.deuda_vencida} moneda={kpi.moneda as "PEN" | "USD"} /></dd></div>
              <div><dt className="text-sm text-muted">Morosidad monetaria</dt><dd className="mt-1 font-semibold">{kpi.morosidad_porcentaje === null ? "Sin base para calcular" : `${kpi.morosidad_porcentaje}%`}</dd></div>
              <div><dt className="text-sm text-muted">Reserva manual demostrativa</dt><dd className="mt-1 font-semibold">{kpi.fondo_reserva === null ? "Sin configurar" : <MoneyAmount value={kpi.fondo_reserva} moneda={kpi.moneda as "PEN" | "USD"} />}</dd></div>
            </dl>
            <p className="mt-4 max-w-prose text-xs text-muted">La reserva es declarada, independiente de caja y moras; no representa una conciliación bancaria.</p>
          </div>
        </CardBody>
      </Card>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader title="Pendientes de atención" description="Situación actual de todo el condominio, no solo la primera página." />
          <CardBody>
            <dl className="divide-y divide-line">
              <div className="flex items-center justify-between gap-4 pb-4"><dt>Comprobantes por revisar</dt><dd className="text-3xl font-semibold tabular-nums">{datos.comprobantes_pendientes}</dd></div>
              <div className="flex justify-between gap-4 py-4"><dt>Comprobantes observados</dt><dd className="font-semibold tabular-nums">{datos.comprobantes_observados}</dd></div>
              <div className="flex justify-between gap-4 pt-4"><dt>Unidades activas con deuda vencida</dt><dd className="font-semibold tabular-nums">{datos.unidades_deudoras}</dd></div>
            </dl>
          </CardBody>
          <CardFooter className="justify-start">
            <Button onClick={() => onNavigate("conciliacion")}>Revisar pagos</Button>
            <Button variant="secondary" onClick={() => onNavigate("reportes")}>Consultar cobranza</Button>
          </CardFooter>
        </Card>
        <Card>
          <CardHeader title={`Presupuesto y emisión · ${periodo}`} />
          <CardBody className="space-y-3">
            {datos.presupuesto ? <>
              <Badge tone={datos.presupuesto.estado === "APROBADO" ? "success" : "warning"}>
                {datos.presupuesto.estado === "APROBADO" ? "Presupuesto aprobado" : "Presupuesto en borrador"}
              </Badge>
              <p><MoneyAmount value={datos.presupuesto.monto_total} moneda={datos.presupuesto.moneda} className="text-xl font-semibold" /></p>
            </> : <p className="text-sm text-muted">No hay un presupuesto registrado para este periodo.</p>}
            <p className="text-sm">{datos.cuotas_emitidas > 0 ? `${datos.cuotas_emitidas} cuotas emitidas en el lote del periodo.` : "Sin emisión de cuotas registrada en un lote."}</p>
          </CardBody>
          <CardFooter className="justify-start"><Button variant="secondary" onClick={() => onNavigate("presupuesto", periodo)}>Ver presupuesto y emisión</Button></CardFooter>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="Último cierre del condominio"
            actions={<Button variant="secondary" onClick={() => onNavigate("reportes")}>Gestionar cierres y publicaciones</Button>} />
          <CardBody>
            {cierre ? <div className="flex flex-wrap items-center gap-3">
              <strong>{cierre.periodo}</strong>
              <Badge tone={cierre.estado === "CERRADO" ? "success" : "warning"}>{cierre.estado === "CERRADO" ? "Cerrado" : "En revisión"}</Badge>
              <p className="text-sm text-muted">{cierre.publicado_en ? `Resumen publicado el ${new Date(cierre.publicado_en).toLocaleDateString("es-PE", { timeZone: "America/Lima" })}.` : "Sin publicar a propietarios."}</p>
            </div> : <p className="text-sm text-muted">Todavía no hay cierres registrados.</p>}
          </CardBody>
        </Card>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-canvas px-4 py-3 text-sm">
        <p><strong>{datos.unidades_activas}</strong> unidades activas · <strong>{datos.unidades_inactivas}</strong> inactivas</p>
        <Button variant="ghost" onClick={() => onNavigate("estructura")}>Ver estructura</Button>
      </div>
    </>}
  </div>;
}
