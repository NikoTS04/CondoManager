"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select } from "@/components/ui/Field";
import { useAuth } from "@/context/AuthContext";
import {
  abrirSustentoEgreso, adjuntarSustentoEgreso, consultarCajaOperativa, consultarEgreso, consultarPoliticaEgresos,
  listarConceptosPresupuestales, listarEgresos, listarProveedores, mutarEgreso,
  type ConceptoPresupuestal, type EgresoAdministrativo, type PoliticaEgresos, type Proveedor,
  type ResumenCaja,
} from "@/lib/api";

const ETIQUETAS = {
  BORRADOR: "Borrador", PENDIENTE_APROBACION: "Pendiente de aprobación", APROBADO: "Aprobado",
  RECHAZADO: "Rechazado", PAGO_PARCIAL: "Pago parcial", PAGADO: "Pagado", CANCELADO: "Cancelado",
};

function hoyLima() {
  const partes = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Lima", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map((tipo) => partes.find((p) => p.type === tipo)?.value).join("-");
}

function importe(datos: FormData, nombre: string) {
  const texto = String(datos.get(nombre) ?? "").trim().replace(",", ".");
  const partes = /^(0|[1-9][0-9]{0,9})(?:\.([0-9]{1,2}))?$/.exec(texto);
  if (!partes) throw new Error("Ingresa un importe válido con hasta dos decimales.");
  return `${partes[1]}.${(partes[2] ?? "").padEnd(2, "0")}`;
}

const valor = (datos: FormData, campo: string) => String(datos.get(campo) ?? "").trim();
const campoImporte = { inputMode: "decimal" as const, placeholder: "0.00" };
const campoArchivo = { type: "file", accept: "application/pdf,image/jpeg,image/png" };

export function EgresosSection({ cid, soloLectura }: { cid: string; soloLectura: boolean }) {
  const { user } = useAuth();
  const [egresos, setEgresos] = useState<EgresoAdministrativo[]>([]);
  const [caja, setCaja] = useState<ResumenCaja>({ cuentas: [], movimientos: [] });
  const [politica, setPolitica] = useState<PoliticaEgresos | null>(null);
  const [conceptos, setConceptos] = useState<ConceptoPresupuestal[]>([]);
  const [proveedores, setProveedores] = useState<Proveedor[]>([]);
  const [seleccion, setSeleccion] = useState<string | null>(null);
  const [detalle, setDetalle] = useState<EgresoAdministrativo | null>(null);
  const [offset, setOffset] = useState(0);
  const [hayMas, setHayMas] = useState(false);
  const [revision, setRevision] = useState(0);
  const [ocupado, setOcupado] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const intentos = useRef(new Map<string, { clave: string; documento?: string }>());

  useEffect(() => {
    const abort = new AbortController();
    setCargando(true);
    Promise.all([
      listarEgresos(cid, offset, abort.signal),
      consultarCajaOperativa(cid, abort.signal),
      consultarPoliticaEgresos(cid, abort.signal),
      soloLectura ? Promise.resolve([]) : listarConceptosPresupuestales(cid),
      soloLectura ? Promise.resolve([]) : listarProveedores(cid, { activo: true }),
    ]).then(([listado, resumen, configuracion, categorias, directorio]) => {
      if (abort.signal.aborted) return;
      setEgresos(listado.items);
      setHayMas(listado.hay_mas);
      setCaja(resumen);
      setPolitica(configuracion);
      setConceptos(categorias);
      setProveedores(directorio);
    }).catch((e: unknown) => {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudieron cargar los egresos.");
    }).finally(() => { if (!abort.signal.aborted) setCargando(false); });
    return () => abort.abort();
  }, [cid, offset, revision, soloLectura]);

  useEffect(() => {
    if (!seleccion) return;
    const abort = new AbortController();
    consultarEgreso(cid, seleccion, abort.signal).then((egreso) => {
      if (!abort.signal.aborted) setDetalle(egreso);
    }).catch((e: unknown) => {
      if (!abort.signal.aborted) setError(e instanceof Error ? e.message : "No se pudo consultar el historial.");
    });
    return () => abort.abort();
  }, [cid, seleccion, revision]);

  const egreso = detalle?.id === seleccion ? detalle : egresos.find((e) => e.id === seleccion);
  const cuentasPago = caja.cuentas.filter((cuenta) => cuenta.activa && cuenta.moneda === egreso?.moneda);
  const editable = egreso?.estado === "BORRADOR";
  const pagable = egreso?.estado === "APROBADO" || egreso?.estado === "PAGO_PARCIAL";

  async function operar(accion: () => Promise<unknown>, exito: string) {
    if (ocupado || soloLectura) return;
    setOcupado(true);
    setError(null);
    setMensaje(null);
    try {
      await accion();
      setMensaje(exito);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo completar la operación.");
    } finally {
      setRevision((r) => r + 1);
      setOcupado(false);
    }
  }

  function enviar(accion: (datos: FormData) => Promise<unknown>, exito: string) {
    return (evento: FormEvent<HTMLFormElement>) => {
      evento.preventDefault();
      const datos = new FormData(evento.currentTarget);
      void operar(() => accion(datos), exito);
    };
  }

  async function conDocumento(
    ruta: string, datos: object, archivo: File | undefined, destino?: { id: string; tipo: "EVIDENCIA_PAGO" },
  ) {
    const firma = JSON.stringify([
      ruta, datos, archivo?.name, archivo?.size, archivo?.lastModified,
    ]);
    const intento = intentos.current.get(firma) ?? { clave: crypto.randomUUID() };
    intentos.current.set(firma, intento);
    if (archivo?.size && !intento.documento) {
      intento.documento = (await adjuntarSustentoEgreso(cid, archivo, destino)).id;
    }
    await mutarEgreso(cid, ruta, { ...datos, documento_id: intento.documento ?? null }, "POST", intento.clave);
    intentos.current.delete(firma);
  }

  async function verDocumento(id: string, documentoId: string) {
    const pestaña = window.open("about:blank", "_blank");
    if (pestaña) pestaña.opener = null;
    try {
      const respuesta = await abrirSustentoEgreso(cid, id, documentoId);
      if (!respuesta.ok) throw new Error("El documento no está disponible.");
      const url = URL.createObjectURL(await respuesta.blob());
      if (pestaña) pestaña.location.replace(url);
      else window.location.assign(url);
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      pestaña?.close();
      setError(e instanceof Error ? e.message : "No se pudo abrir el documento.");
    }
  }

  return <div className="space-y-5" aria-busy={cargando || ocupado}>
    {error && <Alert tone="danger">{error}</Alert>}
    {mensaje && <Alert tone="success">{mensaje}</Alert>}
    {cargando && <p role="status">Cargando egresos y caja…</p>}

    <Card>
      <CardHeader title="Caja operativa" />
      <CardBody className="space-y-4">
        {caja.cuentas.length === 0 ? <p className="text-sm text-muted">Aún no hay una apertura conciliada.</p> :
          <ul className="grid gap-2 sm:grid-cols-2">
            {caja.cuentas.map((cuenta) => <li key={cuenta.id} className="rounded-lg border border-line p-3">
              <p className="text-sm text-muted">{cuenta.cuenta_referencia}</p>
              <p className="text-lg font-semibold">{cuenta.moneda} {cuenta.saldo}</p>
            </li>)}
          </ul>}
        {caja.movimientos.length > 0 && <details>
          <summary className="cursor-pointer font-medium">Movimientos recientes</summary>
          <ul className="lista-acotada mt-2 divide-y divide-line">
            {caja.movimientos.map((m) => <li key={m.id} className="flex justify-between gap-3 py-2 text-sm">
              <span>{m.fecha_operacion} · {m.tipo.replaceAll("_", " ").toLowerCase()} · {caja.cuentas.find((c) => c.id === m.cuenta_id)?.cuenta_referencia}</span>
              <span>{m.importe}</span>
            </li>)}
          </ul>
        </details>}
        {!soloLectura && <details>
          <summary className="cursor-pointer font-medium">Registrar apertura conciliada</summary>
          <form className="mt-3" onSubmit={enviar((d) => conDocumento("/caja/aperturas", {
            cuenta_referencia: valor(d, "cuenta"), moneda: valor(d, "moneda"), saldo: importe(d, "saldo"),
            fecha_corte: valor(d, "fecha"), referencia: valor(d, "referencia"),
          }, d.get("archivo") as File), "Apertura y saldo inicial registrados.")}>
            <fieldset disabled={ocupado || cargando} className="grid gap-3 sm:grid-cols-2">
              <Field label="Alias de la cuenta" required><Input name="cuenta" maxLength={100} /></Field>
              <Field label="Moneda" required><Select name="moneda"><option>PEN</option><option>USD</option></Select></Field>
              <Field label="Saldo conciliado" required><Input name="saldo" {...campoImporte} /></Field>
              <Field label="Fecha de corte" required><Input name="fecha" type="date" defaultValue={hoyLima()} max={hoyLima()} /></Field>
              <Field label="Referencia de conciliación" required><Input name="referencia" maxLength={200} /></Field>
              <Field label="Sustento de apertura" required><Input name="archivo" {...campoArchivo} /></Field>
              <Button type="submit">Registrar apertura</Button>
            </fieldset>
          </form>
        </details>}
      </CardBody>
    </Card>

    <Card>
      <CardHeader title="Política de aprobaciones" />
      <CardBody>
        {soloLectura || !politica ? <p className="text-sm">{politica?.umbral ?? "Sin umbral configurado"}</p> :
          <form key={politica.version} onSubmit={enviar((d) => mutarEgreso(cid, "/egresos/configuracion-aprobacion", {
            umbral: importe(d, "umbral"), pagos_parciales_habilitados: d.has("parciales"),
            version_esperada: politica.version,
          }, "PUT"), "Política de aprobación guardada.")}>
            <fieldset disabled={ocupado || cargando} className="grid gap-3 sm:grid-cols-2">
              <Field label="Límite para una sola aprobación" required><Input name="umbral" defaultValue={politica.umbral ?? ""} {...campoImporte} /></Field>
              <label className="flex items-center gap-2 text-sm"><input name="parciales" type="checkbox" defaultChecked={politica.pagos_parciales_habilitados} /> Permitir pagos parciales</label>
              <Button type="submit">Guardar política</Button>
            </fieldset>
          </form>}
      </CardBody>
    </Card>

    <Card>
      <CardHeader title="Egresos y pagos a proveedores" />
      <CardBody className="space-y-4">
        {!soloLectura && <details>
          <summary className="cursor-pointer font-medium">Registrar borrador</summary>
          <form className="mt-3" onSubmit={enviar(async (d) => {
            const nuevo = await mutarEgreso<EgresoAdministrativo>(cid, "/egresos", {
              concepto_id: valor(d, "concepto"), proveedor_id: valor(d, "proveedor") || null,
              descripcion: valor(d, "descripcion"), justificacion: valor(d, "justificacion"),
              moneda: valor(d, "moneda"), fecha_gasto: valor(d, "fecha"),
              monto_solicitado: importe(d, "monto"), monto_pactado: valor(d, "pactado") ? importe(d, "pactado") : null,
            });
            setOffset(0);
            setSeleccion(nuevo.id);
          }, "Borrador registrado. Adjunta el sustento para presentarlo.")}>
            <fieldset disabled={ocupado || cargando} className="grid gap-3 sm:grid-cols-2">
              <Field label="Concepto presupuestal" required><Select name="concepto"><option value="">Elegir concepto</option>{conceptos.map((c) => <option key={c.id} value={c.id}>{c.descripcion}</option>)}</Select></Field>
              <Field label="Proveedor"><Select name="proveedor"><option value="">Sin proveedor asociado</option>{proveedores.map((p) => <option key={p.id} value={p.id}>{p.razon_social}</option>)}</Select></Field>
              <Field label="Descripción" required><Input name="descripcion" maxLength={500} /></Field>
              <Field label="Justificación" required><Input name="justificacion" maxLength={2000} /></Field>
              <Field label="Fecha del gasto" required><Input name="fecha" type="date" defaultValue={hoyLima()} /></Field>
              <Field label="Moneda" required><Select name="moneda"><option>PEN</option><option>USD</option></Select></Field>
              <Field label="Importe solicitado" required><Input name="monto" {...campoImporte} /></Field>
              <Field label="Importe pactado"><Input name="pactado" {...campoImporte} /></Field>
              <Button type="submit" disabled={!conceptos.length}>Crear borrador</Button>
            </fieldset>
          </form>
        </details>}
        {egresos.length === 0 ? <p className="text-sm text-muted">No hay egresos registrados.</p> :
          <ul className="lista-acotada divide-y divide-line" aria-label="Egresos">
            {egresos.map((e) => <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="text-sm">{e.descripcion} · {e.moneda} {e.monto_solicitado} · {ETIQUETAS[e.estado]}</span>
              <Button variant="secondary" disabled={ocupado} aria-pressed={seleccion === e.id} onClick={() => setSeleccion(e.id)}>Ver egreso</Button>
            </li>)}
          </ul>}
        {(offset > 0 || hayMas) && <div className="flex gap-2">
          <Button variant="secondary" disabled={offset === 0 || cargando} onClick={() => setOffset(offset - 25)}>Anterior</Button>
          <Button variant="secondary" disabled={!hayMas || cargando} onClick={() => setOffset(offset + 25)}>Siguiente</Button>
        </div>}
        {egreso && <section key={egreso.id} aria-label="Detalle del egreso" className="space-y-3 rounded-lg border border-line p-3">
          <h3 className="font-semibold">{egreso.descripcion}</h3>
          <p className="text-sm">{egreso.proveedor?.razon_social ?? "Sin proveedor asociado"} · {egreso.concepto_codigo} · {ETIQUETAS[egreso.estado]}</p>
          <p className="text-sm">{egreso.justificacion} · Pagado: {egreso.moneda} {egreso.monto_pagado}</p>
          {egreso.documentos.map((d) => <Button key={d.id} variant="secondary" onClick={() => void verDocumento(egreso.id, d.id)}>{d.archivo_nombre}</Button>)}
          {egreso.aprobaciones.length > 0 && <ul className="text-sm">
            {egreso.aprobaciones.map((a) => <li key={a.id}>{a.decision === "APROBAR" ? "Aprobación" : "Rechazo"}{a.vigente ? "" : " de versión anterior"}{a.motivo ? ` · ${a.motivo}` : ""}</li>)}
          </ul>}
          {egreso.pagos.length > 0 && <ul className="space-y-2 text-sm">
            {egreso.pagos.map((p) => {
              const confirmacion = egreso.historial.find((h) =>
                h.accion === "PAGO_EGRESO_CONFIRMADO" && h.estado_posterior_snapshot.pago_id === p.id,
              );
              return <li key={p.id}>
              <p>{p.fecha_pago} · {p.referencia} · {egreso.moneda} {p.monto} · {p.estado}</p>
              {confirmacion && <p className="text-muted">
                Caja al confirmar: {confirmacion.estado_anterior_snapshot.saldo_caja} → {confirmacion.estado_posterior_snapshot.saldo_caja}
              </p>}
              {!soloLectura && p.estado === "CONFIRMADO" && <details>
                <summary className="cursor-pointer">Registrar reverso</summary>
                <form className="flex flex-wrap items-end gap-2" onSubmit={enviar(async (d) => {
                  const datos = { motivo: valor(d, "motivo") };
                  const ruta = `/egresos/${egreso.id}/pagos/${p.id}/reversos`;
                  const firma = JSON.stringify([ruta, datos]);
                  const intento = intentos.current.get(firma) ?? { clave: crypto.randomUUID() };
                  intentos.current.set(firma, intento);
                  await mutarEgreso(cid, ruta, datos, "POST", intento.clave);
                  intentos.current.delete(firma);
                }, "Reverso registrado en caja.")}>
                  <Field label="Motivo del reverso" required><Input name="motivo" maxLength={2000} /></Field>
                  <Button type="submit" variant="secondary" disabled={ocupado}>Confirmar reverso</Button>
                </form>
              </details>}
            </li>;
            })}
          </ul>}
          {!soloLectura && <>
            {editable && <>
              <details>
                <summary className="cursor-pointer">Editar borrador</summary>
                <form key={egreso.version} className="mt-2 grid gap-3 sm:grid-cols-2" onSubmit={enviar((d) =>
                  mutarEgreso(cid, `/egresos/${egreso.id}`, {
                    version_esperada: egreso.version, descripcion: valor(d, "descripcion"),
                    justificacion: valor(d, "justificacion"), monto_solicitado: importe(d, "monto"),
                    monto_pactado: valor(d, "pactado") ? importe(d, "pactado") : null,
                    proveedor_id: valor(d, "proveedor") || null,
                  }, "PATCH"), "Borrador actualizado.")}>
                  <Field label="Descripción" required><Input name="descripcion" defaultValue={egreso.descripcion} maxLength={500} /></Field>
                  <Field label="Justificación" required><Input name="justificacion" defaultValue={egreso.justificacion} maxLength={2000} /></Field>
                  <Field label="Importe solicitado" required><Input name="monto" defaultValue={egreso.monto_solicitado} {...campoImporte} /></Field>
                  <Field label="Importe pactado"><Input name="pactado" defaultValue={egreso.monto_pactado ?? ""} {...campoImporte} /></Field>
                  <Field label="Proveedor"><Select name="proveedor" defaultValue={egreso.proveedor_id ?? ""}><option value="">Sin proveedor asociado</option>{proveedores.map((p) => <option key={p.id} value={p.id}>{p.razon_social}</option>)}</Select></Field>
                  <Button type="submit" disabled={ocupado}>Guardar cambios</Button>
                </form>
              </details>
              <form className="flex flex-wrap items-end gap-2" onSubmit={enviar(
                (d) => adjuntarSustentoEgreso(cid, d.get("archivo") as File, { id: egreso.id, tipo: "SUSTENTO" }),
                "Sustento adjuntado.",
              )}>
                <Field label="Sustento del egreso" required><Input name="archivo" {...campoArchivo} /></Field>
                <Button type="submit" variant="secondary" disabled={ocupado}>Adjuntar</Button>
              </form>
              <Button disabled={ocupado || !politica?.configurada || !egreso.documentos.some((d) => d.tipo === "SUSTENTO")} onClick={() => void operar(
                () => mutarEgreso(cid, `/egresos/${egreso.id}/presentar`, { version_esperada: egreso.version }), "Egreso presentado para aprobación.",
              )}>Presentar a Junta</Button>
            </>}
            {egreso.estado === "PENDIENTE_APROBACION" && (
              egreso.creado_por === user?.id || egreso.aprobaciones.some((a) => a.vigente && a.actor_id === user?.id) ?
                <p className="text-sm text-muted">Se requiere la decisión de otro integrante autorizado.</p> :
                <form className="flex flex-wrap items-end gap-2" onSubmit={enviar((d) => mutarEgreso(
                  cid, `/egresos/${egreso.id}/aprobaciones`, {
                    version_esperada: egreso.version, decision: valor(d, "decision"), motivo: valor(d, "motivo") || null,
                  },
                ), "Decisión registrada.")}>
                  <Field label="Decisión"><Select name="decision"><option value="APROBAR">Aprobar</option><option value="RECHAZAR">Rechazar</option></Select></Field>
                  <Field label="Motivo (obligatorio al rechazar)"><Input name="motivo" maxLength={2000} /></Field>
                  <Button type="submit" disabled={ocupado}>Registrar decisión</Button>
                </form>
            )}
            {pagable && <form onSubmit={enviar((d) => {
              const fallido = valor(d, "resultado") === "FALLIDO";
              return conDocumento(`/egresos/${egreso.id}/pagos${fallido ? "/intentos-fallidos" : ""}`, {
                cuenta_id: valor(d, "cuenta"), monto: importe(d, "monto"), fecha_pago: valor(d, "fecha"),
                referencia: valor(d, "referencia"), ...(fallido ? { motivo: valor(d, "motivo") } : {}),
              }, d.get("archivo") as File, { id: egreso.id, tipo: "EVIDENCIA_PAGO" });
            }, "Registro bancario guardado. Consulta el saldo en caja.")}>
              <fieldset className="grid gap-3 sm:grid-cols-2" disabled={ocupado || !cuentasPago.length}>
                <Field label="Resultado bancario"><Select name="resultado"><option value="CONFIRMADO">Transferencia confirmada</option><option value="FALLIDO">Intento fallido</option></Select></Field>
                <Field label="Cuenta operativa" required><Select name="cuenta"><option value="">Elegir cuenta</option>{cuentasPago.map((c) => <option key={c.id} value={c.id}>{c.cuenta_referencia} · {c.saldo}</option>)}</Select></Field>
                <Field label="Importe" required><Input name="monto" defaultValue={egreso.estado === "APROBADO" ? egreso.monto_aprobado ?? "" : ""} {...campoImporte} /></Field>
                <Field label="Fecha bancaria" required><Input name="fecha" type="date" defaultValue={hoyLima()} max={hoyLima()} /></Field>
                <Field label="Referencia bancaria" required><Input name="referencia" maxLength={200} /></Field>
                <Field label="Constancia (obligatoria al confirmar)"><Input name="archivo" {...campoArchivo} /></Field>
                <Field label="Motivo del intento fallido"><Input name="motivo" maxLength={2000} /></Field>
                <Button type="submit">Registrar resultado</Button>
              </fieldset>
              {!cuentasPago.length && <p className="text-sm text-muted">Registra una apertura conciliada en {egreso.moneda} para continuar.</p>}
            </form>}
            {["BORRADOR", "PENDIENTE_APROBACION", "RECHAZADO", "APROBADO"].includes(egreso.estado) && <details>
              <summary className="cursor-pointer">Corregir o cancelar egreso</summary>
              <form className="flex flex-wrap items-end gap-2" onSubmit={enviar((d) => mutarEgreso(
                cid, `/egresos/${egreso.id}/${valor(d, "accion")}`, { motivo: valor(d, "motivo"), version_esperada: egreso.version },
              ), "Estado actualizado.")}>
                <Field label="Acción"><Select name="accion">{!editable && <option value="reabrir">Volver a borrador</option>}<option value="cancelar">Cancelar egreso</option></Select></Field>
                <Field label="Motivo" required><Input name="motivo" maxLength={2000} /></Field>
                <Button type="submit" variant="secondary" disabled={ocupado}>Aplicar</Button>
              </form>
            </details>}
          </>}
        </section>}
      </CardBody>
    </Card>
  </div>;
}
