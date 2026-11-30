"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Field, Input, Select } from "@/components/ui/Field";
import {
  ApiError, confirmarCierre, consultarAvisosCierre, levantarBloqueo, listarBloqueos, previsualizarCierre,
  type AreaComun, type AvisosCierre, type BloqueoArea, type SolicitudCierre, type VistaCierre,
} from "@/lib/api";

const formatoLima = new Intl.DateTimeFormat("es-PE", {
  timeZone: "America/Lima", dateStyle: "short", timeStyle: "short",
});
const fecha = (valor: string) => formatoLima.format(new Date(valor));

const estadoAviso: Record<string, string> = {
  EN_COLA: "En cola", ENVIADO: "Enviados", ENTREGADO: "Entregados",
  REINTENTANDO: "En reintento", FALLIDO_PERMANENTE: "Fallidos",
  CONTACTO_FALTANTE: "Sin contacto", OMITIDO: "Omitidos",
};

export function BloqueosArea({ cid, area, soloLectura }: { cid: string; area: AreaComun; soloLectura: boolean }) {
  const formRef = useRef<HTMLFormElement>(null);
  const [filas, setFilas] = useState<BloqueoArea[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [urgente, setUrgente] = useState(false);
  const [pendiente, setPendiente] = useState<{ datos: SolicitudCierre; vista: VistaCierre } | null>(null);
  const [resumen, setResumen] = useState<{ bloqueo: BloqueoArea; avisos: AvisosCierre; enCurso: number } | null>(null);

  useEffect(() => {
    let vigente = true;
    setLoading(true);
    listarBloqueos(cid, area.id).then((data) => { if (vigente) setFilas(data); })
      .catch((e) => { if (vigente) setError(e instanceof Error ? e.message : "No se pudieron consultar bloqueos."); })
      .finally(() => { if (vigente) setLoading(false); });
    return () => { vigente = false; };
  }, [cid, area.id, revision]);

  async function revisar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || soloLectura) return;
    const campos = new FormData(event.currentTarget);
    const datos = {
      inicio: urgente ? null : `${campos.get("inicio")}:00-05:00`,
      fin: `${campos.get("fin")}:00-05:00`,
      motivo: String(campos.get("motivo")),
    };
    setBusy(true);
    setError(null);
    try {
      setPendiente({ datos, vista: await previsualizarCierre(cid, area.id, datos) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo previsualizar el cierre.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmar() {
    if (!pendiente || busy || soloLectura) return;
    setBusy(true);
    setError(null);
    try {
      const resultado = await confirmarCierre(cid, area.id, pendiente.datos, pendiente.vista);
      setResumen({ bloqueo: resultado.bloqueo, avisos: resultado, enCurso: resultado.reservas_en_curso.length });
      setPendiente(null);
      setUrgente(false);
      formRef.current?.reset();
      setRevision((r) => r + 1);
    } catch (e) {
      if (e instanceof ApiError && e.errorCode === "RESERVAS_AFECTADAS_CAMBIARON" && e.detalles?.vista) {
        setPendiente({ ...pendiente, vista: e.detalles.vista as VistaCierre });
      }
      setError(e instanceof Error ? e.message : "No se pudo confirmar el cierre. Vuelve a intentarlo.");
    } finally {
      setBusy(false);
    }
  }

  async function verAvisos(bloqueo: BloqueoArea) {
    setBusy(true);
    setError(null);
    try {
      const avisos = await consultarAvisosCierre(cid, area.id, bloqueo.id);
      setResumen((actual) => ({ bloqueo, avisos, enCurso: actual?.bloqueo.id === bloqueo.id ? actual.enCurso : 0 }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudieron consultar los avisos.");
    } finally {
      setBusy(false);
    }
  }

  async function liberar(id: string) {
    if (busy || soloLectura) return;
    setBusy(true);
    setError(null);
    try {
      await levantarBloqueo(cid, area.id, id);
      setRevision((r) => r + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se confirmó la liberación.");
    } finally {
      setBusy(false);
    }
  }

  return <Card>
    <CardHeader title={`Mantenimiento: ${area.nombre}`} description="Horarios en hora de Lima." />
    <CardBody className="space-y-4">
      {error && <Alert tone="danger">{error}</Alert>}
      {!soloLectura && <form ref={formRef} onSubmit={revisar}>
        <fieldset disabled={busy || !!pendiente} className="grid gap-3 sm:grid-cols-2">
          <Field label="Tipo de cierre">
            <Select value={urgente ? "urgente" : "programado"} onChange={(e) => setUrgente(e.target.value === "urgente")}>
              <option value="programado">Programado</option>
              <option value="urgente">Desde ahora</option>
            </Select>
          </Field>
          {!urgente && <Field label="Inicio (Lima)" required><Input name="inicio" type="datetime-local" step={60} /></Field>}
          <Field label="Fin (Lima)" required><Input name="fin" type="datetime-local" step={60} /></Field>
          <Field label="Motivo que recibirán los residentes" required><Input name="motivo" maxLength={500} /></Field>
          <Button type="submit" disabled={loading}>Revisar reservas afectadas</Button>
        </fieldset>
      </form>}
      {pendiente && <section className="space-y-3 rounded-lg border border-line p-3" aria-label="Vista previa del cierre">
        <h3 className="font-semibold">Confirma el cierre</h3>
        <p className="text-sm">{pendiente.datos.inicio ? fecha(pendiente.vista.inicio) : "Desde la confirmación"} — {fecha(pendiente.vista.fin)}</p>
        <p className="text-sm">Reservas que se cancelarán: {pendiente.vista.reservas.length}</p>
        {pendiente.vista.reservas.length > 0 && <ul className="lista-acotada space-y-2" aria-label="Reservas afectadas" tabIndex={0}>
          {pendiente.vista.reservas.map((reserva) => <li key={reserva.id} className="rounded-md bg-canvas p-2 text-sm">
            <p className="font-medium">{reserva.titular ?? "Titular sin identificar"} · {reserva.edificio}, dpto. {reserva.departamento}</p>
            <p>{fecha(reserva.inicio)} — {fecha(reserva.fin)} {reserva.en_curso && <strong>· En curso</strong>}</p>
            <p className="break-all text-xs text-muted">Código de reserva: {reserva.id}</p>
          </li>)}
        </ul>}
        <div className="flex flex-wrap gap-2">
          <Button disabled={busy} onClick={() => void confirmar()}>Confirmar cierre</Button>
          <Button variant="secondary" disabled={busy} onClick={() => { setPendiente(null); setError(null); }}>Volver</Button>
        </div>
      </section>}
      {resumen && <Alert
        tone={resumen.enCurso > 0 ? "warning" : "info"}
        title={`Cierre del ${fecha(resumen.bloqueo.inicio)} al ${fecha(resumen.bloqueo.fin)}`}
        action={<Button variant="secondary" disabled={busy} onClick={() => void verAvisos(resumen.bloqueo)}>Actualizar estado de avisos</Button>}
      >
        <p>Reservas canceladas: {resumen.avisos.reservas_canceladas}</p>
        {resumen.enCurso > 0 && <p>Coordina el aviso directo para las {resumen.enCurso} reservas que estaban en curso.</p>}
        <ul className="flex flex-wrap gap-x-3">
          {Object.entries(resumen.avisos.avisos_por_estado).map(([estado, total]) => <li key={estado}>{estadoAviso[estado] ?? estado}: {total}</li>)}
        </ul>
      </Alert>}
      {loading ? <p role="status">Consultando bloqueos…</p> : !error && filas.length === 0 ? <p>No hay bloqueos registrados.</p> : <ul className="lista-acotada space-y-3" aria-label="Bloqueos registrados" tabIndex={0}>
        {filas.map((fila) => <li key={fila.id} className="flex flex-wrap items-center justify-between gap-3">
          <span>{fecha(fila.inicio)} — {fecha(fila.fin)} · {fila.activo ? "Activo" : "Levantado"}</span>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" disabled={busy} onClick={() => void verAvisos(fila)}>Ver avisos</Button>
            {!soloLectura && fila.activo && <Button variant="secondary" disabled={busy} onClick={() => void liberar(fila.id)}>Levantar bloqueo</Button>}
          </div>
        </li>)}
      </ul>}
    </CardBody>
  </Card>;
}
