"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input } from "@/components/ui/Field";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { ConsultaFinanciera } from "./ConsultaFinanciera";
import { FondoReservaSection } from "./FondoReservaSection";
import { BalancesPublicados } from "@/features/residente/BalancesPublicados";
import {
  consultarCierreMensual,
  descargarBalanceMensual,
  ejecutarCierreMensual,
  listarCierresMensuales,
  publicarBalance,
  type CierreMensualDetalle,
  type CierreMensualResumen,
} from "@/lib/api";

const ETIQUETAS = { EN_REVISION: "En revisión", CERRADO: "Cerrado" } as const;

function mesAnterior() {
  const partes = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima", year: "numeric", month: "2-digit",
  }).formatToParts(new Date());
  const anio = Number(partes.find((p) => p.type === "year")?.value);
  const mes = Number(partes.find((p) => p.type === "month")?.value);
  return mes === 1
    ? `${anio - 1}-12`
    : `${anio}-${String(mes - 1).padStart(2, "0")}`;
}

function dinero(moneda: string, valor: string) {
  return `${moneda} ${valor}`;
}

export function ReportesSection({ cid, soloLectura }: { cid: string; soloLectura: boolean }) {
  const [cierres, setCierres] = useState<CierreMensualResumen[]>([]);
  const [offset, setOffset] = useState(0);
  const [hayMas, setHayMas] = useState(false);
  const [detalle, setDetalle] = useState<CierreMensualDetalle | null>(null);
  const [cargando, setCargando] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [revisionReserva, setRevisionReserva] = useState(0);
  const [periodoConfirmacion, setPeriodoConfirmacion] = useState<string | null>(null);
  const [publicacion, setPublicacion] = useState<string | null>(null);
  const accionEnCurso = useRef(false);
  const solicitudDetalle = useRef(0);
  const descargaEnCurso = useRef(false);

  useEffect(() => {
    const abort = new AbortController();
    setCargando(true);
    setError(null);
    listarCierresMensuales(cid, offset, 25, abort.signal)
      .then((listado) => {
        if (abort.signal.aborted) return;
        setCierres(listado.items);
        setHayMas(listado.hay_mas);
      })
      .catch((e: unknown) => {
        if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudieron cargar los cierres.");
      })
      .finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [cid, offset, revision]);

  async function ver(periodo: string) {
    const solicitud = ++solicitudDetalle.current;
    setError(null);
    setDetalle(null);
    try {
      const cierre = await consultarCierreMensual(cid, periodo);
      if (solicitud === solicitudDetalle.current) setDetalle(cierre);
    } catch (e) {
      if (solicitud === solicitudDetalle.current) {
        setError(e instanceof Error ? e.message : "No se pudo consultar el cierre.");
      }
    }
  }

  function solicitarCierre(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const periodo = String(new FormData(evento.currentTarget).get("periodo") ?? "").trim();
    if (periodo && !soloLectura) setPeriodoConfirmacion(periodo);
  }

  async function ejecutar() {
    const periodo = periodoConfirmacion;
    if (!periodo || accionEnCurso.current || soloLectura) return;
    accionEnCurso.current = true;
    solicitudDetalle.current++;
    setOcupado(true);
    setError(null);
    setMensaje(null);
    try {
      const cierre = await ejecutarCierreMensual(cid, periodo);
      setDetalle(cierre);
      setOffset(0);
      setRevision((r) => r + 1);
      setMensaje(
        cierre.estado === "CERRADO"
          ? `Periodo ${periodo} cerrado. El snapshot ya es inmutable.`
          : `Periodo ${periodo} en revisión: ${cierre.diferencias.length} diferencias pendientes.`,
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo ejecutar el cierre.");
    } finally {
      accionEnCurso.current = false;
      setPeriodoConfirmacion(null);
      setOcupado(false);
    }
  }

  async function descargar(periodo: string) {
    if (descargaEnCurso.current) return;
    descargaEnCurso.current = true;
    setError(null);
    try {
      await descargarBalanceMensual(cid, periodo);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo generar el balance.");
    } finally {
      descargaEnCurso.current = false;
    }
  }

  return <div className="space-y-5" aria-busy={cargando || ocupado}>
    <FondoReservaSection cid={cid} soloLectura={soloLectura} onCambio={() => setRevisionReserva((v) => v + 1)} />
    <ConsultaFinanciera cid={cid} revisionExterna={revisionReserva} />
    {error && <Alert tone="danger" onDismiss={() => setError(null)}>{error}</Alert>}
    {mensaje && <Alert tone={detalle?.estado === "CERRADO" ? "success" : "warning"} onDismiss={() => setMensaje(null)}>{mensaje}</Alert>}

    {!soloLectura && <Card>
      <CardHeader
        title="Cerrar un mes"
        description="Solo meses terminados, en hora de Lima. Sin diferencias queda CERRADO e inmutable."
      />
      <CardBody>
        <form className="flex flex-wrap items-end gap-3" onSubmit={solicitarCierre}>
          <Field label="Periodo" required>
            <Input name="periodo" type="month" defaultValue={mesAnterior()} max={mesAnterior()} required />
          </Field>
          <Button type="submit" loading={ocupado} disabled={cargando}>Ejecutar cierre</Button>
        </form>
      </CardBody>
    </Card>}

    <Card>
      <CardHeader title="Cierres mensuales" description="Solo los cierres CERRADOS son inmutables."
        actions={<Button variant="secondary" disabled={cargando || ocupado} onClick={() => setRevision((r) => r + 1)}>Actualizar</Button>} />
      <CardBody className="space-y-4">
        {cargando && cierres.length === 0 ? <p role="status">Cargando cierres…</p> :
          cierres.length === 0 ? <p className="text-sm text-muted">Aún no hay cierres registrados.</p> :
            <ul className="lista-acotada divide-y divide-line" aria-label="Cierres mensuales">
              {cierres.map((cierre) => <li key={cierre.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span className="flex flex-wrap items-center gap-2 text-sm">
                  <strong>{cierre.periodo}</strong>
                  <Badge tone={cierre.estado === "CERRADO" ? "success" : "warning"}>
                    {ETIQUETAS[cierre.estado]}
                  </Badge>
                  <span className="text-muted">
                    Ingresos {dinero(cierre.moneda, cierre.total_ingresos)} · Egresos {dinero(cierre.moneda, cierre.total_egresos)} · Caja {dinero(cierre.moneda, cierre.saldo_caja)}
                  </span>
                </span>
                <span className="flex gap-2">
                  <Button variant="secondary" disabled={ocupado} onClick={() => void ver(cierre.periodo)}>Ver detalle</Button>
                  {cierre.estado === "CERRADO" && (
                    <Button variant="secondary" onClick={() => void descargar(cierre.periodo)}>Balance PDF</Button>
                  )}
                  {cierre.estado === "CERRADO" && !soloLectura && <Button disabled={ocupado} onClick={() => setPublicacion(cierre.periodo)}>Publicar resumen</Button>}
                </span>
              </li>)}
            </ul>}
        {(offset > 0 || hayMas) && <div className="flex gap-2">
          <Button variant="secondary" disabled={offset === 0 || cargando} onClick={() => setOffset(Math.max(0, offset - 25))}>Anterior</Button>
          <Button variant="secondary" disabled={!hayMas || cargando} onClick={() => setOffset(offset + 25)}>Siguiente</Button>
        </div>}
      </CardBody>
    </Card>

    {detalle && <Card>
      <CardHeader
        title={`Cierre ${detalle.periodo}`}
        description={`${detalle.contenido.condominio.nombre} · corte ${detalle.contenido.fecha_corte}`}
        actions={detalle.estado === "CERRADO"
          ? <Button onClick={() => void descargar(detalle.periodo)}>Descargar Balance PDF</Button>
          : undefined}
      />
      <CardBody className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Badge tone={detalle.estado === "CERRADO" ? "success" : "warning"}>{ETIQUETAS[detalle.estado]}</Badge>
          <span className="text-muted">Hash {detalle.hash_contenido.slice(0, 12)}…</span>
        </div>

        <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Ingresos conciliados", detalle.contenido.resumen.ingresos],
            ["Egresos ejecutados", detalle.contenido.resumen.egresos],
            ["Flujo neto", detalle.contenido.resumen.flujo_neto],
            ["Saldo de caja al corte", detalle.contenido.resumen.saldo_caja],
            ["Cuentas por cobrar", detalle.contenido.resumen.cuentas_por_cobrar],
          ].map(([etiqueta, valor]) => <div key={etiqueta} className="rounded-lg border border-line p-3">
            <dt className="text-sm text-muted">{etiqueta}</dt>
            <dd className="text-lg font-semibold">{dinero(detalle.moneda, valor)}</dd>
          </div>)}
        </dl>

        {detalle.contenido.resumen.fondo_reserva !== undefined && <p className="text-sm">
          Reserva manual demostrativa al corte: {detalle.contenido.resumen.fondo_reserva === null
            ? "Sin configurar en esa fecha"
            : dinero(detalle.moneda, detalle.contenido.resumen.fondo_reserva)}
        </p>}

        <section>
          <h3 className="font-semibold">Recaudación</h3>
          <p className="text-sm text-muted">
            Emitido {dinero(detalle.moneda, detalle.contenido.recaudacion.emitido)} · Cobrado {dinero(detalle.moneda, detalle.contenido.recaudacion.cobrado)} · Pendiente {dinero(detalle.moneda, detalle.contenido.recaudacion.pendiente)} · {detalle.contenido.recaudacion.unidades_al_dia} al día / {detalle.contenido.recaudacion.unidades_deudoras} deudoras
          </p>
        </section>

        {detalle.diferencias.length > 0 && <section>
          <h3 className="font-semibold">Diferencias que bloquean la publicación</h3>
          <ul className="mt-2 space-y-1 text-sm">
            {detalle.diferencias.map((diferencia) => <li key={`${diferencia.codigo}:${diferencia.referencia ?? diferencia.mensaje}`}>
              <span className="font-medium">{diferencia.codigo}</span> · {diferencia.mensaje}
            </li>)}
          </ul>
        </section>}

        <details>
          <summary className="cursor-pointer font-medium">Cuentas de caja</summary>
          <ul className="mt-2 space-y-1 text-sm">
            {detalle.contenido.caja.cuentas.map((cuenta) => <li key={cuenta.cuenta_id}>
              {cuenta.referencia} · {cuenta.moneda} {cuenta.saldo}
            </li>)}
          </ul>
        </details>

        <details>
          <summary className="cursor-pointer font-medium">Cuentas por cobrar</summary>
          <ul className="mt-2 space-y-1 text-sm">
            {detalle.contenido.cuentas_por_cobrar.detalle.map((fila) => <li key={`${fila.unidad}:${fila.periodo}`}>
              {fila.unidad} · {fila.periodo} · vence {fila.fecha_vencimiento} · {fila.antiguedad} · {dinero(detalle.moneda, fila.monto)}
            </li>)}
          </ul>
        </details>
      </CardBody>
    </Card>}
    <ConfirmDialog
      open={periodoConfirmacion !== null}
      title={`Cerrar periodo ${periodoConfirmacion ?? ""}`}
      confirmLabel="Ejecutar cierre"
      loading={ocupado}
      onCancel={() => { if (!ocupado) setPeriodoConfirmacion(null); }}
      onConfirm={() => void ejecutar()}
    >
      Si no hay diferencias, el periodo quedará cerrado y no podrá recalcularse ni reabrirse.
      Si está en revisión, se reemplazará su borrador.
    </ConfirmDialog>
    <BalancesPublicados cid={cid} revision={revision} />
    <ConfirmDialog open={publicacion !== null} title="Publicar balance a propietarios"
      confirmLabel="Publicar resumen" loading={ocupado}
      onCancel={() => { if (!ocupado) setPublicacion(null); }}
      onConfirm={() => {
        if (!publicacion || accionEnCurso.current) return;
        accionEnCurso.current = true; setOcupado(true); setError(null);
        publicarBalance(cid, publicacion).then(() => {
          setMensaje("Balance agregado publicado para propietarios."); setRevision((r) => r + 1);
        }).catch((e: unknown) => setError(e instanceof Error ? e.message : "No se pudo publicar."))
          .finally(() => { accionEnCurso.current = false; setOcupado(false); setPublicacion(null); });
      }}>
      Se publicará el resumen de {publicacion}, sin detalle de deudas por unidad ni referencias bancarias.
    </ConfirmDialog>
  </div>;
}
