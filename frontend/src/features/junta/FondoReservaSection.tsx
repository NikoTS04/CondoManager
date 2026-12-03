"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select } from "@/components/ui/Field";
import { consultarFondoReserva, registrarReserva, type FondoReserva } from "@/lib/api";
import { normalizeMoney } from "@/lib/money";

function hoy() {
  const partes = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map((tipo) => partes.find((p) => p.type === tipo)?.value).join("-");
}

export function FondoReservaSection({ cid, soloLectura, onCambio }: {
  cid: string; soloLectura: boolean; onCambio: () => void;
}) {
  const [fondo, setFondo] = useState<FondoReserva | null>(null);
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [cargando, setCargando] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const enCurso = useRef(false);
  const claves = useRef(new Map<string, string>());
  useEffect(() => {
    const abort = new AbortController();
    setCargando(true);
    consultarFondoReserva(cid, offset, abort.signal).then((datos) => {
      if (!abort.signal.aborted) setFondo(datos);
    }).catch((e: unknown) => {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo consultar.");
    }).finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [cid, offset, revision]);

  async function enviar(evento: FormEvent<HTMLFormElement>, original?: string) {
    evento.preventDefault();
    if (soloLectura || enCurso.current) return;
    const form = evento.currentTarget;
    const datos = new FormData(form);
    enCurso.current = true; setOcupado(true); setError(null); setMensaje(null);
    try {
      const entrada = {
        fecha: String(datos.get("fecha")), descripcion: String(datos.get("descripcion")),
        ...(!original ? { tipo: String(datos.get("tipo")), monto: normalizeMoney(String(datos.get("monto")).replace(",", ".")) } : {}),
      };
      const firma = JSON.stringify([original, entrada]);
      const clave = claves.current.get(firma) ?? crypto.randomUUID();
      claves.current.set(firma, clave);
      await registrarReserva(cid, { ...entrada, clave }, original);
      claves.current.delete(firma);
      form.reset(); setOffset(0); setRevision((v) => v + 1); onCambio();
      setMensaje("Movimiento de reserva registrado. No se modificó la caja operativa.");
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo registrar."); }
    finally { enCurso.current = false; setOcupado(false); }
  }

  return <Card aria-busy={cargando || ocupado}>
    <CardHeader title="Fondo de reserva manual" description="Demostración: saldo declarado, no conciliado con un banco. Independiente de la caja y del fondo de moras."
      actions={<Button variant="secondary" disabled={cargando || ocupado} onClick={() => setRevision((v) => v + 1)}>Actualizar</Button>} />
    <CardBody className="space-y-4">
      {error && <Alert tone="danger">{error}</Alert>}
      {mensaje && <Alert tone="success">{mensaje}</Alert>}
      {cargando && <p role="status">Cargando reserva…</p>}
      {fondo && <>
        <p className="text-lg font-semibold">{fondo.configurado ? `${fondo.moneda} ${fondo.saldo} · Inicio ${fondo.fecha_inicio}` : "Fondo sin configurar"}</p>
        {!soloLectura && <form key={String(fondo.configurado)} onSubmit={(e) => void enviar(e)}>
          <fieldset disabled={ocupado || cargando} className="grid gap-3 sm:grid-cols-2">
            <Field label="Movimiento"><Select name="tipo">
              {!fondo.configurado ? <option value="APERTURA">Configurar saldo inicial</option> : <>
                <option value="APORTE">Aporte</option><option value="USO">Uso de reserva</option>
              </>}
            </Select></Field>
            <Field label="Importe" required><Input name="monto" inputMode="decimal" placeholder="0.00" /></Field>
            <Field label="Fecha" required><Input name="fecha" type="date" defaultValue={hoy()} min={fondo.fecha_inicio ?? undefined} max={hoy()} /></Field>
            <Field label="Descripción breve" required><Input name="descripcion" maxLength={500} /></Field>
            <Button type="submit" disabled={ocupado}>Registrar</Button>
          </fieldset>
        </form>}
        <ul className="divide-y divide-line" aria-label="Historial de reserva">
          {fondo.items.map((m) => <li key={m.id} className="space-y-2 py-3 text-sm">
            <p>{m.fecha} · {m.tipo} · {fondo.moneda} {m.importe} · {m.descripcion}</p>
            {!soloLectura && m.tipo !== "REVERSO" && <details>
              <summary className="cursor-pointer font-medium">Corregir mediante reverso</summary>
              <form onSubmit={(e) => void enviar(e, m.id)}>
                <fieldset disabled={ocupado || cargando} className="mt-2 flex flex-wrap items-end gap-2">
                  <Field label="Fecha del reverso" required><Input name="fecha" type="date" defaultValue={hoy()} min={m.fecha} max={hoy()} /></Field>
                  <Field label="Motivo" required><Input name="descripcion" maxLength={500} /></Field>
                  <Button type="submit" variant="secondary">Registrar reverso total</Button>
                </fieldset>
              </form>
            </details>}
          </li>)}
        </ul>
        <div className="flex gap-2">
          <Button variant="secondary" disabled={!offset || cargando || ocupado} onClick={() => setOffset(offset - 25)}>Anterior</Button>
          <Button variant="secondary" disabled={!fondo.hay_mas || cargando || ocupado} onClick={() => setOffset(offset + 25)}>Siguiente</Button>
        </div>
      </>}
    </CardBody>
  </Card>;
}
