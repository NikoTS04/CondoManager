import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, Check, Send } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardFooter, CardHeader } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Feedback";
import { Field, Input, Textarea } from "@/components/ui/Field";
import { cn } from "@/lib/cn";
import {
  audienciaCorreo,
  confirmarComunicado,
  previsualizarComunicado,
  type BorradorComunicado,
} from "@/lib/api";
import { horaLimite, plural } from "@/features/junta/comunicadosEstados";
import {
  personasAlcanzadas,
  SelectorDestinatarios,
  TIPOS_AUDIENCIA,
  type TipoAudiencia,
} from "@/features/junta/SelectorDestinatarios";
import { useRecurso } from "@/features/junta/useRecurso";

const MAX_MENSAJE = 20000;

function Pasos({ actual }: { actual: 1 | 2 }) {
  const pasos = ["Redactar", "Revisar y enviar"];
  return (
    <ol className="flex items-center gap-3 text-sm font-medium" aria-label="Pasos del comunicado">
      {pasos.map((nombre, i) => {
        const numero = i + 1;
        const hecho = numero < actual;
        const activo = numero === actual;
        return (
          <li key={nombre} className="flex items-center gap-3" aria-current={activo ? "step" : undefined}>
            {i > 0 && <span className="h-px w-6 bg-line" aria-hidden />}
            <span className={cn("flex items-center gap-2", activo ? "text-brand-800" : "text-muted")}>
              <span
                className={cn(
                  "grid h-6 w-6 place-items-center rounded-full text-xs",
                  activo ? "bg-brand-700 text-white" : "bg-slate-200 text-slate-600",
                )}
                aria-hidden
              >
                {hecho ? <Check className="h-3.5 w-3.5" /> : numero}
              </span>
              {nombre}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function ComunicadoEditor({
  cid,
  onCancelar,
  onEnviado,
}: {
  cid: string;
  onCancelar?: () => void;
  onEnviado: (lote: BorradorComunicado) => void;
}) {
  const cargarAudiencia = useCallback(() => audienciaCorreo(cid), [cid]);
  const audiencia = useRecurso(cargarAudiencia);
  const destinos = audiencia.datos ?? [];

  const [titulo, setTitulo] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [tipo, setTipo] = useState<TipoAudiencia>("todo");
  const [ids, setIds] = useState<string[]>([]);
  const [vista, setVista] = useState<BorradorComunicado | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const montado = useRef(true);
  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
    };
  }, []);

  const alcance = personasAlcanzadas(destinos, tipo, ids);
  const faltaSeleccion = tipo !== "todo" && ids.length === 0;

  async function previsualizar(event: FormEvent) {
    event.preventDefault();
    if (busy || faltaSeleccion) return;
    setBusy(true);
    setError(null);
    try {
      const datos = await previsualizarComunicado({
        condominio_id: cid,
        titulo,
        mensaje,
        ...(tipo === "todo" ? {} : { [tipo]: ids }),
      });
      if (montado.current) setVista(datos);
    } catch (e) {
      if (montado.current) setError(e instanceof Error ? e.message : "No se pudo preparar el envío.");
    } finally {
      if (montado.current) setBusy(false);
    }
  }

  async function confirmar() {
    if (!vista || busy) return;
    setBusy(true);
    setError(null);
    try {
      const datos = await confirmarComunicado(vista.id);
      if (montado.current) onEnviado(datos);
    } catch (e) {
      if (montado.current) setError(e instanceof Error ? e.message : "No sabemos si el envío se registró.");
    } finally {
      if (montado.current) setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader title="Nuevo comunicado" actions={<Pasos actual={vista ? 2 : 1} />} />

      {vista ? (
        <>
          <CardBody className="space-y-4">
            {error && (
              <Alert tone="danger" title="No se confirmó el envío">
                {error} Si no estás seguro de que se registró, vuelve a pulsar «Confirmar»: el mismo comunicado
                no se envía dos veces.
              </Alert>
            )}
            <div>
              <p className="text-base font-semibold text-ink">
                Se enviará por correo a {plural(vista.cantidad, "persona", "personas")}
              </p>
              <p className="mt-0.5 text-sm text-muted">Confirma antes de las {horaLimite(vista.creado_en)} (15 minutos).</p>
            </div>
            <div className="rounded-lg border border-line bg-canvas p-4">
              <p className="font-semibold text-ink">{vista.contenido.titulo}</p>
              <p className="mt-1 whitespace-pre-wrap text-sm text-ink">{vista.contenido.mensaje}</p>
            </div>
            {vista.cantidad > 0 && (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium text-brand-700">
                  Ver los {vista.cantidad} destinatarios
                </summary>
                <ul className="mt-2 max-h-60 divide-y divide-line overflow-y-auto rounded-lg border border-line">
                  {vista.destinatarios.map((d) => (
                    <li key={d.usuario_id} className="flex flex-wrap justify-between gap-x-3 px-3 py-2">
                      <span>{d.nombre}</span>
                      <span className="text-muted">
                        Dpto. {d.departamento} · {d.email}
                      </span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {vista.cantidad === 0 && (
              <Alert tone="warning">Nadie de esta selección puede recibir correos. Vuelve atrás y cambia la audiencia.</Alert>
            )}
          </CardBody>
          <CardFooter className="justify-between">
            <Button variant="secondary" icon={<ArrowLeft className="h-4 w-4" />} disabled={busy} onClick={() => setVista(null)}>
              Editar
            </Button>
            <Button
              icon={<Send className="h-4 w-4" />}
              loading={busy}
              disabled={busy || vista.cantidad === 0}
              onClick={() => void confirmar()}
            >
              Confirmar envío a {plural(vista.cantidad, "persona", "personas")}
            </Button>
          </CardFooter>
        </>
      ) : (
        <form onSubmit={previsualizar}>
          <CardBody className="space-y-5">
            {error && <Alert tone="danger">{error}</Alert>}
            <fieldset disabled={busy} className="space-y-5">
              <Field label="Título" required hint="Entre 5 y 150 caracteres.">
                <Input value={titulo} minLength={5} maxLength={150} onChange={(e) => setTitulo(e.target.value)} />
              </Field>
              <Field label="Mensaje" required hint={`${mensaje.length.toLocaleString("es-PE")} / 20 000 caracteres`}>
                <Textarea
                  value={mensaje}
                  minLength={10}
                  maxLength={MAX_MENSAJE}
                  rows={6}
                  onChange={(e) => setMensaje(e.target.value)}
                />
              </Field>

              <fieldset className="space-y-3">
                <legend className="text-sm font-medium text-ink">¿A quién se envía?</legend>
                <div className="flex flex-wrap gap-2">
                  {TIPOS_AUDIENCIA.map((t) => (
                    <label
                      key={t.id}
                      className={cn(
                        "cursor-pointer rounded-lg border px-3 py-2 text-sm font-medium transition-colors",
                        "has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-brand-600",
                        tipo === t.id
                          ? "border-brand-600 bg-brand-50 text-brand-800"
                          : "border-slate-300 bg-surface text-muted hover:text-ink",
                      )}
                    >
                      <input
                        type="radio"
                        name="audiencia"
                        className="sr-only"
                        checked={tipo === t.id}
                        onChange={() => {
                          setTipo(t.id);
                          setIds([]);
                        }}
                      />
                      {t.label}
                    </label>
                  ))}
                </div>
                {audiencia.cargando ? (
                  <Spinner label="Cargando residentes…" />
                ) : audiencia.error ? (
                  <Alert
                    tone="danger"
                    action={
                      <Button variant="secondary" size="sm" onClick={audiencia.recargar}>
                        Reintentar
                      </Button>
                    }
                  >
                    No pudimos cargar los residentes: {audiencia.error}
                  </Alert>
                ) : (
                  tipo !== "todo" && (
                    <SelectorDestinatarios destinos={destinos} tipo={tipo} seleccion={ids} onChange={setIds} />
                  )
                )}
              </fieldset>
            </fieldset>
          </CardBody>
          <CardFooter className="justify-between">
            <p className="text-sm text-muted">
              {audiencia.datos
                ? `Llegará a ${plural(alcance, "persona", "personas")} por correo.`
                : "Se envía un correo por persona."}
            </p>
            <div className="flex flex-wrap gap-2">
              {onCancelar && (
                <Button variant="secondary" disabled={busy} onClick={onCancelar}>
                  Cancelar
                </Button>
              )}
              <Button type="submit" loading={busy} disabled={busy || faltaSeleccion}>
                Previsualizar audiencia
              </Button>
            </div>
          </CardFooter>
        </form>
      )}
    </Card>
  );
}
