import { useCallback, useState, type FormEvent } from "react";
import { Activity, AlertTriangle, BellRing, History, MailX, RefreshCw } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { EmptyState, SkeletonList } from "@/components/ui/Feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import {
  atenderAlertaNotificacion,
  contactosSuprimidos,
  operacionCorreo,
  politicaCorreo,
  reactivarContacto,
  reenviarNotificacion,
  resolverCorreoIncierto,
  type AlertaNotificacion,
  type NotificacionLog,
  type PoliticaCorreo,
  type TipoAlertaNotificacion,
} from "@/lib/api";
import { formatDate } from "@/lib/format";
import {
  esAceptacionIncierta,
  esAvisoIdentidad,
  ESTADOS_ENVIO,
  ORDEN_ESTADOS,
  type EstadoEnvio,
} from "@/features/junta/comunicadosEstados";
import { useRecurso, type Recurso } from "@/features/junta/useRecurso";

const TIPOS_ALERTA: Record<TipoAlertaNotificacion, string> = {
  ERROR_DEFINITIVO: "Error definitivo de entrega",
  INTENTOS_AGOTADOS: "Intentos agotados",
  ACEPTACION_INCIERTA: "Aceptación sin confirmar",
  DESTINATARIO_INVALIDO: "Destinatario inválido",
  PROVEEDOR_NO_CONFIGURADO: "Proveedor no configurado",
};

function ErrorCarga({ mensaje, onReintentar }: { mensaje: string; onReintentar: () => void }) {
  return (
    <Alert
      tone="danger"
      action={
        <Button variant="secondary" size="sm" onClick={onReintentar}>
          Reintentar
        </Button>
      }
    >
      {mensaje}
    </Alert>
  );
}

// ---------------------------------------------------------------------------
// Supervisión del proveedor y la cola
// ---------------------------------------------------------------------------

export function SupervisionCorreo({ cid }: { cid: string }) {
  const cargar = useCallback(() => operacionCorreo(cid), [cid]);
  const { datos: op, cargando, error, recargar } = useRecurso(cargar);
  return (
    <Card>
      <CardHeader
        icon={<Activity className="h-5 w-5" />}
        title="Estado del envío de correos"
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={<RefreshCw className="h-4 w-4" />}
            disabled={cargando}
            onClick={recargar}
          >
            Actualizar
          </Button>
        }
      />
      <CardBody className="space-y-3">
        {cargando && !op ? (
          <SkeletonList rows={1} label="Consultando operación" />
        ) : error ? (
          <ErrorCarga mensaje={error} onReintentar={recargar} />
        ) : (
          op && (
            <>
              <dl className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-line p-3">
                  <dt className="text-xs text-muted">Proveedor de correo</dt>
                  <dd className="mt-1">
                    <Badge tone={op.habilitado ? "success" : "danger"}>{op.habilitado ? "Activo" : "Suspendido"}</Badge>
                  </dd>
                </div>
                <div className="rounded-lg border border-line p-3">
                  <dt className="text-xs text-muted">Alertas abiertas</dt>
                  <dd className="mt-1 text-xl font-semibold tabular-nums text-ink">{op.alertas_abiertas}</dd>
                </div>
                <div className="rounded-lg border border-line p-3">
                  <dt className="text-xs text-muted">Última ejecución</dt>
                  <dd className="mt-1 text-sm text-ink">
                    {op.job ? formatDate(op.job.fin || op.job.inicio) : "Sin ejecuciones"}
                  </dd>
                </div>
              </dl>
              {op.inciertos > 0 && (
                <Alert tone="warning">
                  {op.inciertos} correo(s) sin confirmación del proveedor. Revísalos en el historial.
                </Alert>
              )}
              {op.requiere_revision && (
                <Alert tone="warning">No hay una ejecución completa reciente del programador de envíos.</Alert>
              )}
              {op.cola_atrasada && (
                <Alert tone="warning">
                  Hay correos pendientes desde {op.pendiente_desde ? formatDate(op.pendiente_desde) : "hace más de 15 minutos"}.
                </Alert>
              )}
            </>
          )
        )}
      </CardBody>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Alertas de entrega
// ---------------------------------------------------------------------------

export function AlertasEntrega({
  alertas,
  isAuditor,
}: {
  alertas: Recurso<AlertaNotificacion[]>;
  isAuditor: boolean;
}) {
  const [atendiendo, setAtendiendo] = useState<string | null>(null);
  const [errorAccion, setErrorAccion] = useState<string | null>(null);
  const items = alertas.datos ?? [];

  async function atender(id: string) {
    setAtendiendo(id);
    setErrorAccion(null);
    try {
      await atenderAlertaNotificacion(id);
      alertas.recargar();
    } catch (e) {
      setErrorAccion(e instanceof Error ? e.message : "No pudimos marcar la alerta como atendida.");
    } finally {
      setAtendiendo(null);
    }
  }

  return (
    <Card>
      <CardHeader
        icon={<AlertTriangle className="h-5 w-5" />}
        title="Alertas de entrega"
        description="Correos que no llegaron y necesitan revisar el contacto o el proveedor."
      />
      <CardBody className="space-y-3">
        {errorAccion && <Alert tone="danger">{errorAccion}</Alert>}
        {alertas.cargando && !alertas.datos ? (
          <SkeletonList rows={2} label="Cargando alertas de entrega" />
        ) : alertas.error ? (
          <ErrorCarga mensaje={alertas.error} onReintentar={alertas.recargar} />
        ) : items.length === 0 ? (
          <EmptyState title="Sin alertas abiertas" description="Todo lo enviado llegó o sigue en curso." />
        ) : (
          <ul className="divide-y divide-line" aria-label="Alertas de entrega">
            {items.map((alerta) => (
              <li key={alerta.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="font-medium text-ink">
                    {alerta.departamento_id ? `Dpto. ${alerta.departamento_numero}` : "Acceso de usuario"} ·{" "}
                    {TIPOS_ALERTA[alerta.tipo] ?? alerta.tipo}
                  </p>
                  <p className="mt-0.5 text-sm text-muted">{alerta.mensaje}</p>
                  <p className="mt-0.5 text-xs text-muted">{formatDate(alerta.creada_en)}</p>
                </div>
                {!isAuditor && (
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={atendiendo === alerta.id}
                    disabled={atendiendo !== null}
                    onClick={() => void atender(alerta.id)}
                  >
                    Marcar como atendida
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Historial de correos individuales
// ---------------------------------------------------------------------------

export function ResolucionIncierta({ aviso, onActualizada }: { aviso: NotificacionLog; onActualizada: () => void }) {
  const [decision, setDecision] = useState<"ACEPTADO" | "NO_ACEPTADO" | "DESCARTAR">("DESCARTAR");
  const [referencia, setReferencia] = useState("");
  const [messageId, setMessageId] = useState("");
  const [confirmado, setConfirmado] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function resolver(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await resolverCorreoIncierto(aviso.id, {
        ciclo: aviso.ciclo,
        intento: aviso.intentos,
        decision,
        referencia,
        message_id: decision === "ACEPTADO" ? messageId : undefined,
        confirmar_no_aceptado: confirmado,
      });
      onActualizada();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo resolver.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={resolver} className="mt-3 space-y-3 rounded-lg border border-line bg-canvas p-3">
      <p className="text-sm">Revisa primero el intento en Mailjet. No se reenvía automáticamente.</p>
      {error && <Alert tone="danger">{error}</Alert>}
      <fieldset disabled={busy} className="space-y-3">
        <Field label="Resultado de revisión">
          <Select
            value={decision}
            onChange={(e) => {
              setDecision(e.target.value as typeof decision);
              setConfirmado(false);
            }}
          >
            <option value="DESCARTAR">Descartar sin reenviar</option>
            <option value="ACEPTADO">Mailjet confirmó aceptación</option>
            <option value="NO_ACEPTADO">No aceptado: autorizar nuevo ciclo</option>
          </Select>
        </Field>
        {decision === "ACEPTADO" && (
          <Field label="MessageID verificado" required>
            <Input value={messageId} pattern="[1-9][0-9]*" onChange={(e) => setMessageId(e.target.value)} />
          </Field>
        )}
        <Field
          label="Referencia y motivo de la revisión"
          required
          hint="Identifica la evidencia revisada; no incluyas claves ni enlaces de activación."
        >
          <Textarea minLength={10} maxLength={500} value={referencia} onChange={(e) => setReferencia(e.target.value)} />
        </Field>
        {decision === "NO_ACEPTADO" && (
          <label className="flex gap-2 text-sm">
            <input type="checkbox" required checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} />
            Verifiqué que Mailjet no aceptó este intento y autorizo otro ciclo de envío.
          </label>
        )}
        <Button type="submit" size="sm" loading={busy}>
          Registrar resolución auditada
        </Button>
      </fieldset>
    </form>
  );
}

function Reencolar({ aviso, onHecho, onCancelar }: { aviso: NotificacionLog; onHecho: () => void; onCancelar: () => void }) {
  const identidad = esAvisoIdentidad(aviso);
  const [contacto, setContacto] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enviar(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await reenviarNotificacion(aviso.id, identidad ? undefined : contacto.trim());
      onHecho();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No pudimos reencolar el correo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={enviar} className="mt-3 space-y-3 rounded-lg border border-line bg-canvas p-3">
      {error && <Alert tone="danger">{error}</Alert>}
      {identidad ? (
        <p className="text-sm text-muted">Se volverá a comprobar el aviso y se enviará al mismo destinatario.</p>
      ) : (
        <Field label="Correo corregido" required hint="Debe coincidir con el correo actualizado de este usuario en el padrón.">
          <Input type="email" value={contacto} onChange={(e) => setContacto(e.target.value)} />
        </Field>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" loading={busy}>
          Reencolar correo
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={onCancelar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

const FILTROS: { id: "todos" | EstadoEnvio; label: string }[] = [
  { id: "todos", label: "Todos los estados" },
  ...ORDEN_ESTADOS.map((estado) => ({ id: estado, label: ESTADOS_ENVIO[estado].label })),
];

export function HistorialCorreos({
  notificaciones,
  loading,
  isAuditor,
  onActualizada,
}: {
  notificaciones: NotificacionLog[];
  loading: boolean;
  isAuditor: boolean;
  onActualizada: () => void;
}) {
  const [filtro, setFiltro] = useState<"todos" | EstadoEnvio>("todos");
  const [abierto, setAbierto] = useState<string | null>(null);
  const visibles = filtro === "todos" ? notificaciones : notificaciones.filter((n) => n.estado === filtro);

  function hecho() {
    setAbierto(null);
    onActualizada();
  }

  return (
    <Card>
      <CardHeader
        icon={<History className="h-5 w-5" />}
        title="Historial de correos"
        description="Cada correo enviado a cada persona, incluidos los avisos automáticos."
        actions={
          <Select
            aria-label="Filtrar por estado"
            value={filtro}
            onChange={(e) => setFiltro(e.target.value as typeof filtro)}
            className="sm:w-56"
          >
            {FILTROS.map((f) => (
              <option key={f.id} value={f.id}>
                {f.label}
              </option>
            ))}
          </Select>
        }
      />
      <CardBody>
        {loading && notificaciones.length === 0 ? (
          <SkeletonList rows={3} label="Cargando historial de correos" />
        ) : visibles.length === 0 ? (
          <EmptyState
            title={filtro === "todos" ? "Sin correos registrados" : "Ningún correo con este estado"}
            description={filtro === "todos" ? "Los correos aparecerán aquí después del primer envío." : undefined}
          />
        ) : (
          <ul className="panel-registros divide-y divide-line" aria-label="Historial de correos" tabIndex={0}>
            {visibles.map((aviso) => {
              const estado = ESTADOS_ENVIO[aviso.estado];
              const incierto = esAceptacionIncierta(aviso);
              const reintentable = aviso.estado === "FALLIDO_PERMANENTE" && !incierto;
              return (
                <li key={aviso.id} className="py-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="font-medium text-ink">{aviso.asunto || aviso.tipo_evento}</p>
                      <p className="mt-0.5 text-xs text-muted">
                        {aviso.destinatario} · {formatDate(aviso.fecha_creacion)}
                        {aviso.intentos > 1 && ` · ${aviso.intentos} intentos`}
                        {aviso.transporte === "SIMULADO" && " · envío simulado"}
                      </p>
                      {aviso.proximo_reintento && (
                        <p className="text-xs text-muted">Próximo intento: {formatDate(aviso.proximo_reintento)}</p>
                      )}
                      {aviso.error_mensaje && <p className="mt-1 text-sm text-danger-700">{aviso.error_mensaje}</p>}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={estado.tone}>{estado.label}</Badge>
                      {!isAuditor && (incierto || reintentable) && abierto !== aviso.id && (
                        <Button variant="secondary" size="sm" onClick={() => setAbierto(aviso.id)}>
                          {incierto ? "Resolver" : esAvisoIdentidad(aviso) ? "Reintentar" : "Corregir y reencolar"}
                        </Button>
                      )}
                    </div>
                  </div>
                  {!isAuditor && abierto === aviso.id && incierto && (
                    <ResolucionIncierta aviso={aviso} onActualizada={hecho} />
                  )}
                  {!isAuditor && abierto === aviso.id && reintentable && (
                    <Reencolar aviso={aviso} onHecho={hecho} onCancelar={() => setAbierto(null)} />
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Ajustes: recordatorios de cuotas y contactos suprimidos
// ---------------------------------------------------------------------------

export function RecordatoriosCuotas({ cid, isAuditor }: { cid: string; isAuditor: boolean }) {
  const cargar = useCallback(() => politicaCorreo(cid), [cid]);
  const recurso = useRecurso(cargar);
  const [borrador, setBorrador] = useState<(PoliticaCorreo & { texto: string }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const politica = borrador ?? (recurso.datos ? { ...recurso.datos, texto: recurso.datos.dias.join(", ") } : null);

  async function guardar(event: FormEvent) {
    event.preventDefault();
    if (!politica || busy) return;
    const valores = politica.texto.split(",").map((d) => d.trim());
    if (valores.some((d) => !/^(0|[1-9][0-9]?)$/.test(d))) {
      setError("Indica días enteros separados por comas.");
      return;
    }
    setBusy(true);
    setError(null);
    setOk(null);
    try {
      await politicaCorreo(cid, { dias: valores.map(Number), hora: politica.hora, habilitado: politica.habilitado });
      setBorrador(null);
      recurso.recargar();
      setOk("Recordatorios guardados.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader
        icon={<BellRing className="h-5 w-5" />}
        title="Recordatorios de cuotas"
        description="Correos automáticos antes del vencimiento (hora de Lima)."
      />
      <CardBody className="space-y-3">
        {recurso.cargando && !recurso.datos ? (
          <SkeletonList rows={1} label="Cargando recordatorios" />
        ) : recurso.error ? (
          <ErrorCarga mensaje={recurso.error} onReintentar={recurso.recargar} />
        ) : (
          politica && (
            <form onSubmit={guardar} className="space-y-3">
              {error && <Alert tone="danger">{error}</Alert>}
              {ok && <Alert tone="success">{ok}</Alert>}
              <fieldset disabled={isAuditor || busy} className="space-y-3">
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-brand-700"
                    checked={politica.habilitado}
                    onChange={(e) => setBorrador({ ...politica, habilitado: e.target.checked })}
                  />
                  Enviar recordatorios
                </label>
                <div className="grid gap-3 sm:grid-cols-[1fr_8rem]">
                  <Field label="Días antes del vencimiento" required hint="Ej.: 7, 3, 0 (0 = el mismo día).">
                    <Input value={politica.texto} onChange={(e) => setBorrador({ ...politica, texto: e.target.value })} />
                  </Field>
                  <Field label="Hora" required>
                    <Input
                      type="number"
                      min={0}
                      max={23}
                      value={politica.hora}
                      onChange={(e) => setBorrador({ ...politica, hora: Number(e.target.value) })}
                    />
                  </Field>
                </div>
                {!isAuditor && (
                  <Button type="submit" size="sm" loading={busy} disabled={busy || !borrador}>
                    Guardar política
                  </Button>
                )}
              </fieldset>
            </form>
          )
        )}
      </CardBody>
    </Card>
  );
}

export function ContactosSuprimidos({ cid, isAuditor }: { cid: string; isAuditor: boolean }) {
  const cargar = useCallback(() => contactosSuprimidos(cid), [cid]);
  const { datos, cargando, error, recargar } = useRecurso(cargar);
  const [email, setEmail] = useState<string | null>(null);
  const [motivo, setMotivo] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorAccion, setErrorAccion] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);

  async function reactivar(event: FormEvent) {
    event.preventDefault();
    if (!email || busy) return;
    setBusy(true);
    setErrorAccion(null);
    try {
      await reactivarContacto(cid, email, motivo);
      setOk(`${email} vuelve a recibir correos. Los avisos anteriores no se reenvían.`);
      setEmail(null);
      setMotivo("");
      recargar();
    } catch (e) {
      setErrorAccion(e instanceof Error ? e.message : "No se pudo reactivar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader
        icon={<MailX className="h-5 w-5" />}
        title="Contactos suprimidos"
        description="No reciben correos hasta corregir el padrón o reactivarlos."
      />
      <CardBody className="space-y-3">
        {ok && <Alert tone="success">{ok}</Alert>}
        {cargando && !datos ? (
          <SkeletonList rows={1} label="Cargando contactos suprimidos" />
        ) : error ? (
          <ErrorCarga mensaje={error} onReintentar={recargar} />
        ) : !datos || datos.length === 0 ? (
          <EmptyState title="Ningún contacto suprimido" className="py-6" />
        ) : (
          <ul className="lista-acotada divide-y divide-line" aria-label="Contactos bloqueados" tabIndex={0}>
            {datos.map((b) => (
              <li key={b.email} className="py-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">{b.email}</p>
                    <p className="text-xs text-muted">{b.motivo}</p>
                  </div>
                  {!isAuditor && email !== b.email && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setEmail(b.email);
                        setMotivo("");
                        setOk(null);
                      }}
                    >
                      Reactivar
                    </Button>
                  )}
                </div>
                {!isAuditor && email === b.email && (
                  <form onSubmit={reactivar} className="mt-3 space-y-3 rounded-lg border border-line bg-canvas p-3">
                    {errorAccion && <Alert tone="danger">{errorAccion}</Alert>}
                    <Field label="Motivo de reactivación" required>
                      <Textarea minLength={10} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
                    </Field>
                    <div className="flex flex-wrap gap-2">
                      <Button type="submit" size="sm" loading={busy}>
                        Reactivar con auditoría
                      </Button>
                      <Button variant="ghost" size="sm" disabled={busy} onClick={() => setEmail(null)}>
                        Cancelar
                      </Button>
                    </div>
                  </form>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Pestaña completa
// ---------------------------------------------------------------------------

export function EntregaCorreo({
  cid,
  isAuditor,
  notificaciones,
  loading,
  alertas,
  onActualizada,
}: {
  cid: string;
  isAuditor: boolean;
  notificaciones: NotificacionLog[];
  loading: boolean;
  alertas: Recurso<AlertaNotificacion[]>;
  onActualizada: () => void;
}) {
  return (
    <div className="space-y-6">
      <SupervisionCorreo cid={cid} />
      <AlertasEntrega alertas={alertas} isAuditor={isAuditor} />
      <HistorialCorreos
        notificaciones={notificaciones}
        loading={loading}
        isAuditor={isAuditor}
        onActualizada={() => {
          alertas.recargar();
          onActualizada();
        }}
      />
      <div className="grid gap-6 xl:grid-cols-2">
        <RecordatoriosCuotas cid={cid} isAuditor={isAuditor} />
        <ContactosSuprimidos cid={cid} isAuditor={isAuditor} />
      </div>
    </div>
  );
}
