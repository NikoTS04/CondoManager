"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { CamposCostoIncidencia } from "./CamposCostoIncidencia";
import { formatMoney, isPositiveMoney } from "@/lib/money";
import {
  consultarCostoIncidencia, consultarHistorialIncidencia, descargarEvidenciaActualizacion,
  previsualizarResolucionIncidencia, regularizarCostoIncidencia, resolverIncidencia,
  type ActualizacionIncidencia, type ConfiguracionReparto, type Incidencia,
  type RepartoIncidencia, type ResumenCostoIncidencia,
} from "@/lib/api";

interface Props {
  incidencia: Incidencia;
  esJunta: boolean;
  onActualizada: (incidencia: Incidencia) => void;
}

export function SeguimientoIncidencia({ incidencia, esJunta, onActualizada }: Props) {
  const [historial, setHistorial] = useState<ActualizacionIncidencia[]>([]);
  const [resumen, setResumen] = useState<ResumenCostoIncidencia | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [ocupada, setOcupada] = useState(false);
  const [hayMas, setHayMas] = useState(false);
  const [cargandoMas, setCargandoMas] = useState(false);
  const [metodo, setMetodo] = useState<ConfiguracionReparto["metodo"] | "">("");
  const [preview, setPreview] = useState<RepartoIncidencia | null>(null);
  const [revision, setRevision] = useState(0);
  const clave = useRef(crypto.randomUUID());
  const claveCosto = useRef(crypto.randomUUID());

  useEffect(() => {
    const control = new AbortController();
    setCargando(true);
    setResumen(null);
    setPreview(null);
    setMetodo("");
    setError("");
    clave.current = crypto.randomUUID();
    claveCosto.current = crypto.randomUUID();
    Promise.all([
      consultarHistorialIncidencia(incidencia.id, control.signal),
      esJunta ? consultarCostoIncidencia(incidencia.id, control.signal) : Promise.resolve(null),
    ]).then(([lista, costo]) => {
      if (control.signal.aborted) return;
      setHistorial(lista.items);
      setHayMas(lista.hay_mas);
      setResumen(costo);
    }).catch(() => {
      if (!control.signal.aborted) setError("No pudimos cargar el detalle. Intenta de nuevo.");
    }).finally(() => { if (!control.signal.aborted) setCargando(false); });
    return () => control.abort();
  }, [incidencia.id, incidencia.version, esJunta, revision]);

  async function cargarMas() {
    setCargandoMas(true);
    setError("");
    try {
      const lista = await consultarHistorialIncidencia(incidencia.id, undefined, historial.length);
      setHistorial((previo) => [...previo, ...lista.items]);
      setHayMas(lista.hay_mas);
    } catch { setError("No pudimos cargar el historial anterior."); }
    finally { setCargandoMas(false); }
  }

  async function calcular() {
    if (!metodo) return;
    setOcupada(true);
    setError("");
    setPreview(null);
    try { setPreview(await previsualizarResolucionIncidencia(incidencia.id, metodo)); }
    catch (causa) { setError(causa instanceof Error ? causa.message : "No pudimos calcular el reparto."); }
    finally { setOcupada(false); }
  }

  async function guardar(evento: FormEvent<HTMLFormElement>, regularizar = false) {
    evento.preventDefault();
    if (ocupada) return;
    setError("");
    const datos = new FormData(evento.currentTarget);
    datos.set("version", String(incidencia.version));
    const evidencia = datos.get("evidencia");
    if (evidencia instanceof File && evidencia.size === 0) datos.delete("evidencia");
    if (!regularizar && necesitaReparto) {
      if (!preview || !metodo) return;
      datos.set("metodo", metodo);
      datos.set("huella", preview.huella);
    }
    setOcupada(true);
    try {
      const actualizada = regularizar
        ? await regularizarCostoIncidencia(incidencia.id, datos, claveCosto.current)
        : await resolverIncidencia(incidencia.id, datos, clave.current);
      onActualizada(actualizada);
    } catch (causa) {
      setError(causa instanceof Error ? causa.message : "No pudimos guardar los cambios.");
      if (!regularizar) setPreview(null);
    } finally { setOcupada(false); }
  }

  const costo = resumen?.costo;
  const tieneReparto = Boolean(resumen?.repartos.length);
  const necesitaReparto = Boolean(costo?.monto && isPositiveMoney(costo.monto) && !tieneReparto);
  const puedeResolver = esJunta && ["ASIGNADO", "EN_PROCESO"].includes(incidencia.estado);
  const alcance = incidencia.alcance === "EDIFICIO"
    ? "Departamentos activos de la torre de la incidencia"
    : "Todos los departamentos activos del condominio";

  function detalleReparto(reparto: RepartoIncidencia, publicado: boolean) {
    return (
      <div key={reparto.id || reparto.huella} className="rounded-lg border border-line p-3 text-sm" aria-live="polite">
        <p className="font-semibold">{publicado ? "Cargos publicados" : "Vista previa del reparto"}</p>
        <p className="mt-1">{reparto.metodo === "EQUITATIVA" ? "Por partes iguales" : "Por alícuota"}
          {" · "}{formatMoney(reparto.monto, reparto.moneda)}</p>
        <ul className="mt-3 max-h-60 space-y-1 overflow-y-auto" aria-label="Importe por departamento" tabIndex={0}>
          {reparto.participantes.map((p) => (
            <li key={p.departamento_id} className="flex justify-between gap-3">
              <span>{p.edificio} · {p.numero}</span><span>{formatMoney(p.monto, reparto.moneda)}</span>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {error && <Alert tone="danger">{error}</Alert>}
      {cargando && <p className="text-sm text-muted" role="status">Cargando detalle…</p>}
      {!cargando && esJunta && !resumen && <Button variant="secondary" onClick={() => setRevision((r) => r + 1)}>Reintentar carga</Button>}

      {costo && (
        <Card>
          <CardHeader title="Costo único de la incidencia" description="Registrado al asignar. Este es el único total que se reparte." />
          <CardBody>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-muted">Repuesto / material</dt><dd>{costo.repuesto || "Sin repuestos"}</dd></div>
              <div><dt className="text-muted">Monto del repuesto</dt><dd>{formatMoney(costo.monto_repuesto)}</dd></div>
              <div><dt className="text-muted">Mano de obra</dt><dd>{formatMoney(costo.monto_mano_obra)}</dd></div>
              <div><dt className="text-muted">Total</dt><dd className="font-semibold">{formatMoney(costo.monto)}</dd></div>
            </dl>
            {costo.tiene_evidencia && <Button type="button" variant="secondary" className="mt-4"
              onClick={() => void descargarEvidenciaActualizacion(incidencia.id, costo.id).catch(() => setError("No pudimos descargar la evidencia."))}>
              Ver evidencia del costo
            </Button>}
          </CardBody>
        </Card>
      )}

      {resumen?.repartos.map((r) => detalleReparto(r, true))}
      {puedeResolver && resumen?.requiere_regularizacion && (
        <Card>
          <CardHeader title="Confirmar costo único del registro anterior"
            description="Revisa el historial y confirma repuesto y mano de obra. Los importes anteriores se conservan como antecedentes y no se suman." />
          <CardBody>
            <form className="space-y-4" onSubmit={(e) => void guardar(e, true)}>
              <fieldset disabled={ocupada} className="space-y-4">
                <CamposCostoIncidencia />
                <Button type="submit" loading={ocupada}>Confirmar costo único</Button>
              </fieldset>
            </form>
          </CardBody>
        </Card>
      )}

      {puedeResolver && resumen && !resumen.requiere_regularizacion && (
        <Card>
          <CardHeader title="Resolver incidencia" description={tieneReparto
            ? "Los cargos ya publicados se conservan. Resolver no volverá a cobrar."
            : "Describe la solución y confirma el reparto del costo registrado."} />
          <CardBody>
            <form className="space-y-4" onSubmit={(e) => void guardar(e)}>
              <fieldset disabled={ocupada} className="space-y-4">
                <Field label="Descripción de la resolución" required>
                  <Textarea name="descripcion" required maxLength={2000} rows={3} />
                </Field>
                <Field label="Evidencia de la resolución (opcional)" hint="Un archivo JPEG o PNG, hasta 3 MiB.">
                  <Input name="evidencia" type="file" accept="image/jpeg,image/png" />
                </Field>
                {necesitaReparto && (
                  <div className="space-y-4 border-t border-line pt-4">
                    <p className="text-sm text-muted">{alcance}. Total a repartir: <strong>{formatMoney(costo?.monto)}</strong>.</p>
                    <Field label="Método de reparto" required>
                      <Select value={metodo} required onChange={(e) => {
                        setMetodo(e.target.value as typeof metodo);
                        setPreview(null);
                        clave.current = crypto.randomUUID();
                      }}>
                        <option value="" disabled>Selecciona cómo repartir el total</option>
                        <option value="EQUITATIVA">Por partes iguales</option>
                        <option value="POR_ALICUOTA">Por alícuota</option>
                      </Select>
                    </Field>
                    <Button type="button" variant="secondary" disabled={!metodo} onClick={() => void calcular()}>
                      Previsualizar reparto
                    </Button>
                    {preview && detalleReparto(preview, false)}
                  </div>
                )}
                {costo?.monto && !isPositiveMoney(costo.monto) && <p className="text-sm text-muted">El costo es cero. Resolver no generará cargos.</p>}
                <Button type="submit" loading={ocupada} loadingText="Guardando…" disabled={necesitaReparto && !preview}>
                  {necesitaReparto ? "Resolver y generar cargos" : "Marcar como resuelta"}
                </Button>
              </fieldset>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Historial de la incidencia" description="Registro de acciones, evidencias y cambios de estado." />
        <CardBody>
          {!cargando && historial.length === 0 ? <p className="text-sm text-muted">Aún no hay actualizaciones visibles.</p> : (
            <ol className="lista-acotada space-y-3" aria-label="Historial de la incidencia" tabIndex={0}>
              {historial.map((item) => (
                <li key={item.id} className="rounded-lg border border-line p-3 text-sm">
                  <div className="flex flex-wrap justify-between gap-2">
                    <span className="font-semibold">{item.monto_repuesto !== null ? "Costo único registrado" : item.tipo === "COSTO" ? "Costo histórico" : "Actualización"}
                      {item.estado_nuevo && ` · ${item.estado_nuevo.toLowerCase().replaceAll("_", " ")}`}</span>
                    <time className="text-muted" dateTime={item.creado_en}>{new Date(item.creado_en).toLocaleString("es-PE")}</time>
                  </div>
                  <p className="mt-1 whitespace-pre-wrap break-words">{item.descripcion}</p>
                  {item.monto_repuesto === null && item.repuesto && <p className="mt-1 text-muted">Repuesto: {item.repuesto}</p>}
                  {item.monto_repuesto === null && item.monto && <p className="mt-1 text-muted">Importe histórico: {formatMoney(item.monto)}</p>}
                  {item.tiene_evidencia && item.id !== costo?.id && <button type="button" className="mt-2 font-medium text-brand-700 underline"
                    onClick={() => void descargarEvidenciaActualizacion(incidencia.id, item.id).catch(() => setError("No pudimos descargar la evidencia."))}>
                    Descargar evidencia
                  </button>}
                </li>
              ))}
            </ol>
          )}
          {hayMas && <Button type="button" variant="secondary" loading={cargandoMas} onClick={() => void cargarMas()}>Cargar historial anterior</Button>}
        </CardBody>
      </Card>
    </div>
  );
}
