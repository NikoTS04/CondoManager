"use client";

import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select } from "@/components/ui/Field";
import { consultarIndicadores, consultarMorosidad, listarEdificios,
  type Edificio, type IndicadoresFinancieros, type ReporteMorosidad } from "@/lib/api";

export function ConsultaFinanciera({ cid, revisionExterna = 0 }: { cid: string; revisionExterna?: number }) {
  const [periodo, setPeriodo] = useState(() => {
    const p = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Lima", year: "numeric", month: "2-digit" }).formatToParts(new Date());
    return `${p.find((v) => v.type === "year")?.value}-${p.find((v) => v.type === "month")?.value}`;
  });
  const [periodoDeuda, setPeriodoDeuda] = useState("");
  const [edificios, setEdificios] = useState<Edificio[]>([]);
  const [edificio, setEdificio] = useState("");
  const [estado, setEstado] = useState("TODOS");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [indicadores, setIndicadores] = useState<IndicadoresFinancieros | null>(null);
  const [deuda, setDeuda] = useState<ReporteMorosidad | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  useEffect(() => {
    let activo = true;
    listarEdificios(cid).then((datos) => { if (activo) setEdificios(datos); })
      .catch(() => { if (activo) setError("No se pudieron cargar los edificios."); });
    return () => { activo = false; };
  }, [cid]);
  useEffect(() => {
    const abort = new AbortController();
    setCargando(true); setError(null); setIndicadores(null); setDeuda(null);
    const filtros: Record<string, string> = { estado, offset: String(offset) };
    if (periodoDeuda) filtros.periodo = periodoDeuda;
    if (edificio) filtros.edificio_id = edificio;
    Promise.all([consultarIndicadores(cid, periodo, abort.signal), consultarMorosidad(cid, filtros, abort.signal)])
      .then(([kpi, moras]) => { if (!abort.signal.aborted) { setIndicadores(kpi); setDeuda(moras); } })
      .catch((e: unknown) => { if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo consultar."); })
      .finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [cid, periodo, periodoDeuda, edificio, estado, offset, revision, revisionExterna]);
  return <Card aria-busy={cargando}>
    <CardHeader title="Indicadores y cobranza" actions={<Button variant="secondary" disabled={cargando} onClick={() => setRevision((v) => v + 1)}>Actualizar</Button>} />
    <CardBody className="space-y-4">
      {error && <Alert tone="danger">{error}</Alert>}
      <Field label="Periodo de ingresos y flujo"><Input type="month" value={periodo} onChange={(e) => setPeriodo(e.target.value)} required /></Field>
      {cargando && <p role="status">Consultando datos financieros…</p>}
      {indicadores && <>
        <p className="text-sm text-muted">Flujos al {indicadores.fecha_corte}. Deuda y fondo disponible al {indicadores.fecha_deuda}. Actualizado: {new Date(indicadores.generado_en).toLocaleString("es-PE")}</p>
        <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Morosidad monetaria", indicadores.morosidad_porcentaje === null ? "Sin base" : `${indicadores.morosidad_porcentaje}%`],
            ["Deuda vencida", `${indicadores.moneda} ${indicadores.deuda_vencida}`],
            ["Recaudación", `${indicadores.moneda} ${indicadores.ingresos}`],
            ["Egresos netos", `${indicadores.moneda} ${indicadores.egresos}`],
            ["Flujo neto", `${indicadores.moneda} ${indicadores.flujo_neto}`],
            ["Saldo de caja", `${indicadores.moneda} ${indicadores.saldo_caja}`],
            ["Fondo de moras disponible", `${indicadores.moneda} ${indicadores.fondo_moras_disponible}`],
            ["Reserva manual demostrativa", indicadores.fondo_reserva === null ? "Sin configurar" : `${indicadores.moneda} ${indicadores.fondo_reserva}`],
          ].map(([label, valor]) => <div key={label}><dt className="text-sm text-muted">{label}</dt><dd className="font-semibold">{valor}</dd></div>)}
        </dl>
        <p className="text-sm text-muted">{indicadores.fondo_reserva_motivo}</p>
      </>}
      <h3 className="font-semibold">Morosidad y cuentas por cobrar</h3>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Periodo de emisión (opcional)"><Input type="month" value={periodoDeuda} onChange={(e) => { setPeriodoDeuda(e.target.value); setOffset(0); }} /></Field>
        <Field label="Edificio"><Select value={edificio} onChange={(e) => { setEdificio(e.target.value); setOffset(0); }}><option value="">Todos</option>{edificios.map((e) => <option key={e.id} value={e.id}>{e.nombre_bloque}</option>)}</Select></Field>
        <Field label="Estado"><Select value={estado} onChange={(e) => { setEstado(e.target.value); setOffset(0); }}>
          <option value="TODOS">Todos</option><option value="AL_DIA">Al día</option><option value="DEUDOR">Con saldo pendiente</option><option value="EN_MORA">Con deuda vencida</option>
        </Select></Field>
      </div>
      {deuda && <>
        <p className="text-sm">Saldos actuales al {deuda.fecha_corte}: {deuda.total_filas} cuotas · Pendiente {deuda.moneda} {deuda.totales.pendiente} · Vencido {deuda.moneda} {deuda.totales.vencido}</p>
        {deuda.items.length === 0 ? <p>Sin cuotas para estos filtros.</p> : <ul className="divide-y divide-line">
          {deuda.items.map((fila) => <li key={fila.cuota_id} className="py-3 text-sm">
            <strong>{fila.unidad} · {fila.periodo}</strong>
            <p>Vence {fila.fecha_vencimiento} · {fila.estado.replaceAll("_", " ")} · Antigüedad {fila.antiguedad}</p>
            <p>Exigible {fila.exigible} · Pagado {fila.pagado} · Pendiente {deuda.moneda} {fila.pendiente} · Mora emitida {fila.mora_emitida}</p>
            <p>Capital pendiente {fila.capital_pendiente} · Mora pendiente {fila.mora_pendiente}</p>
          </li>)}
        </ul>}
        <div className="flex gap-2">
          <Button variant="secondary" disabled={offset === 0 || cargando} onClick={() => setOffset(offset - 25)}>Anterior</Button>
          <Button variant="secondary" disabled={!deuda.hay_mas || cargando} onClick={() => setOffset(offset + 25)}>Siguiente</Button>
        </div>
      </>}
    </CardBody>
  </Card>;
}
